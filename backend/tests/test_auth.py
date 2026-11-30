import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from app.container import auth_service
from app.infrastructure.database.models import (
    AccessTokenModel,
    LoginAttemptModel,
    RefreshSessionModel,
    UserModel,
)
from app.infrastructure.database.session import session_factory
from app.main import app
from fastapi.testclient import TestClient
from sqlalchemy import delete, select


@pytest.fixture(scope="session")
def database_ready():
    if not os.getenv("DATABASE_URL"):
        pytest.skip("DATABASE_URL is required for auth integration tests")
    config = Config(str(Path(__file__).parents[1] / "src" / "alembic.ini"))
    command.upgrade(config, "head")


@pytest.fixture
def unused_email(database_ready):
    email = f"test-{uuid4()}@example.com"
    yield email
    with session_factory()() as session:
        model = session.scalar(select(UserModel).where(UserModel.email == email))
        if model:
            session.execute(
                delete(AccessTokenModel).where(
                    AccessTokenModel.session_id.in_(
                        select(RefreshSessionModel.id).where(
                            RefreshSessionModel.user_id == model.id
                        )
                    )
                )
            )
            session.execute(
                delete(RefreshSessionModel).where(
                    RefreshSessionModel.user_id == model.id
                )
            )
            session.delete(model)
        session.commit()


@pytest.fixture
def account(unused_email):
    user = auth_service().create_or_reset_user(
        unused_email, "Тестовый пользователь", "correct-password-123"
    )
    return unused_email, user.id


def test_concurrent_registration_and_session(unused_email):
    source = str(uuid4())
    with TestClient(app, client=(source, 5000)) as client:

        def register(name):
            return client.post(
                "/api/v1/auth/register",
                json={
                    "email": f" {unused_email.upper()} ",
                    "display_name": f" {name} ",
                    "password": f"unique-password-{name}",
                },
            )

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(register, ["Alice", "Bob"]))
        assert sorted(result.status_code for result in results) == [201, 409]
        winner = next(
            i for i, result in enumerate(results) if result.status_code == 201
        )
        name = ["Alice", "Bob"][winner]
        response = results[winner]
        assert response.headers["cache-control"] == "no-store"
        tokens = response.json()
        me = client.get(
            "/api/v1/me", headers={"Authorization": f"Bearer {tokens['access_token']}"}
        )
        assert me.json()["display_name"] == name
        assert (
            client.post(
                "/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
            ).status_code
            == 200
        )
        assert (
            client.post(
                "/api/v1/auth/login",
                json={"email": unused_email, "password": f"unique-password-{name}"},
            ).status_code
            == 200
        )


@pytest.mark.parametrize(
    "field,value",
    [("email", "invalid"), ("display_name", "   "), ("password", "1234567")],
)
def test_registration_validation(field, value):
    data = {
        "email": "person@example.com",
        "display_name": "Имя",
        "password": "long-enough-password",
    }
    data[field] = value
    with TestClient(app) as client:
        assert client.post("/api/v1/auth/register", json=data).status_code == 422


def test_registration_limit(unused_email):
    source = str(uuid4())
    key = auth_service().tokens.hash(f"register:{source}")
    with session_factory()() as session:
        session.add_all(LoginAttemptModel(attempt_key=key) for _ in range(30))
        session.commit()
    with TestClient(app, client=(source, 5000)) as client:
        response = client.post(
            "/api/v1/auth/register",
            json={
                "email": unused_email,
                "display_name": "Имя",
                "password": "long-enough-password",
            },
        )
        assert response.status_code == 429


def test_login_refresh_replay_and_logout(account):
    email, user_id = account
    with TestClient(app) as client:
        wrong = client.post(
            "/api/v1/auth/login", json={"email": email, "password": "wrong-password"}
        )
        assert wrong.status_code == 401
        assert wrong.json()["error"]["code"] == "unauthorized"
        assert client.get("/api/v1/me").status_code == 401

        login = client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": "correct-password-123"},
        )
        assert login.status_code == 200
        first = login.json()
        with session_factory()() as session:
            stored = session.scalar(
                select(RefreshSessionModel).where(
                    RefreshSessionModel.refresh_hash
                    == auth_service().tokens.hash(first["refresh_token"])
                )
            )
            assert stored is not None
            assert stored.refresh_hash != first["refresh_token"]
            assert len(stored.refresh_hash) == 64
        me = client.get(
            "/api/v1/me", headers={"Authorization": f"Bearer {first['access_token']}"}
        )
        assert me.status_code == 200
        assert me.json() == {
            "id": str(user_id),
            "display_name": "Тестовый пользователь",
            "projects": [],
        }

        refresh = client.post(
            "/api/v1/auth/refresh", json={"refresh_token": first["refresh_token"]}
        )
        assert refresh.status_code == 200
        second = refresh.json()
        assert second["refresh_token"] != first["refresh_token"]
        assert (
            client.get(
                "/api/v1/me",
                headers={"Authorization": f"Bearer {first['access_token']}"},
            ).status_code
            == 401
        )

        replay = client.post(
            "/api/v1/auth/refresh", json={"refresh_token": first["refresh_token"]}
        )
        assert replay.status_code == 401
        assert (
            client.get(
                "/api/v1/me",
                headers={"Authorization": f"Bearer {second['access_token']}"},
            ).status_code
            == 401
        )

        new_login = client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": "correct-password-123"},
        ).json()
        logout = client.post(
            "/api/v1/auth/logout",
            json={"refresh_token": new_login["refresh_token"]},
        )
        assert logout.status_code == 204
        assert (
            client.get(
                "/api/v1/me",
                headers={"Authorization": f"Bearer {new_login['access_token']}"},
            ).status_code
            == 401
        )


def test_login_is_rate_limited(account):
    email, _ = account
    with TestClient(app) as client:
        for _ in range(10):
            assert (
                client.post(
                    "/api/v1/auth/login", json={"email": email, "password": "wrong"}
                ).status_code
                == 401
            )
        limited = client.post(
            "/api/v1/auth/login", json={"email": email, "password": "wrong"}
        )
        assert limited.status_code == 429
        assert limited.json()["error"]["code"] == "rate_limited"


def test_owner_setup_preserves_identity_and_can_only_be_used_once(account, monkeypatch):
    email, owner = account
    monkeypatch.setenv("MILL_ADMIN_USER_ID", str(owner))
    service = auth_service()
    first = service.issue_owner_setup(owner)
    token = service.issue_owner_setup(owner)
    old_session = service.login(email, "correct-password-123", "setup-test")
    new_email = f"new-{uuid4()}@example.com"
    with TestClient(app) as client:

        def claim(code):
            return client.post(
                "/api/v1/auth/owner-setup",
                json={
                    "email": new_email,
                    "password": "owner-08",
                    "token": code,
                },
            )

        assert claim(first).status_code == 403
        try:
            with ThreadPoolExecutor(max_workers=2) as pool:
                results = list(pool.map(claim, [token, token]))
            assert sorted(r.status_code for r in results) == [200, 403]
            success = next(r for r in results if r.is_success)
            me = client.get(
                "/api/v1/me",
                headers={"Authorization": "Bearer " + success.json()["access_token"]},
            ).json()
            assert me["id"] == str(owner) and not me.get("is_admin")
            assert (
                client.get(
                    "/api/v1/me",
                    headers={"Authorization": "Bearer " + old_session.access_token},
                ).status_code
                == 401
            )
            assert service.login(new_email, "owner-08", "setup-test")
        finally:
            with session_factory()() as session:
                model = session.get(UserModel, owner)
                model.email = email
                session.commit()


def test_verified_admin_requires_existing_account_and_startup_allowlist(
    unused_email, monkeypatch
):
    from unittest.mock import AsyncMock

    from app import owner
    from app.presentation.http.routers import admin_login

    monkeypatch.setattr(owner, "ADMIN_EMAILS", frozenset({unused_email}))
    monkeypatch.setenv("MILL_ADMIN_EMAILS", "someone-else@example.com")
    provider = AsyncMock()
    monkeypatch.setattr(
        admin_login, "configured_provider", AsyncMock(return_value=provider)
    )
    claims = {"email": unused_email.upper(), "email_verified": True}
    provider.parse_id_token.return_value = claims
    payload = {"code": "sample", "nonce": "n" * 20, "code_verifier": "v" * 48}
    with TestClient(app, client=(str(uuid4()), 5000)) as client:

        def exchange():
            return client.post("/api/v1/auth/admin-sso/complete", json=payload)

        def headers(tokens):
            return {"Authorization": "Bearer " + tokens["access_token"]}

        assert exchange().status_code == 403
        password_session = client.post(
            "/api/v1/auth/register",
            json={
                "email": unused_email,
                "display_name": "Registered",
                "password": "password-1234",
            },
        )
        assert password_session.status_code == 201
        directory = "/api/v1/admin/users"
        assert (
            client.get(directory, headers=headers(password_session.json())).status_code
            == 403
        )
        for verified in [False, "true", None]:
            provider.parse_id_token.return_value = {
                **claims,
                "email_verified": verified,
            }
            assert exchange().status_code == 403
        provider.parse_id_token.return_value = claims
        admin_session = exchange()
        assert admin_session.status_code == 200
        tokens = admin_session.json()
        assert client.get(directory, headers=headers(tokens)).status_code == 200
        tokens = client.post(
            "/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
        ).json()
        assert client.get(directory, headers=headers(tokens)).status_code == 200
        monkeypatch.setattr(owner, "ADMIN_EMAILS", frozenset())
        assert client.get(directory, headers=headers(tokens)).status_code == 403
        assert exchange().status_code == 403


def test_admin_oidc_binds_signed_identity_to_client_and_challenge(account, monkeypatch):
    from time import time
    from unittest.mock import AsyncMock
    from urllib.parse import parse_qs, urlsplit

    from app import owner
    from app.infrastructure.security.admin_sso import CALLBACK
    from app.presentation.http.routers import admin_login
    from authlib.integrations.starlette_client import OAuth
    from joserfc import jwt
    from joserfc.jwk import RSAKey

    email, _ = account
    issuer = "https://id.example.test"
    provider = OAuth().register(
        name="crm",
        client_id="mill-crm",
        client_secret="test-secret",
        authorize_url=issuer + "/authorize",
        issuer=issuer,
        client_kwargs={"scope": "openid email", "code_challenge_method": "S256"},
    )
    monkeypatch.setattr(admin_login, "provider", lambda: provider)
    monkeypatch.setenv("MILL_ADMIN_OIDC_ISSUER", issuer)
    monkeypatch.setattr(owner, "ADMIN_EMAILS", frozenset({email}))
    key = RSAKey.generate_key(2048, parameters={"kid": "test"})
    provider.server_metadata["jwks"] = {"keys": [key.as_dict(private=False)]}
    with TestClient(app) as client:
        base = "/api/v1/auth/admin-sso/"
        challenge = client.post(base + "start").json()
        authorize = parse_qs(urlsplit(challenge["url"]).query)
        assert authorize["redirect_uri"] == [CALLBACK]
        assert authorize["code_challenge_method"] == ["S256"]
        exchange = {
            "code": "one-time",
            "code_verifier": challenge["code_verifier"],
            "nonce": challenge["nonce"],
        }
        now = int(time())
        identity = {
            "sub": "test",
            "aud": "mill-crm",
            "iss": issuer,
            "email_verified": True,
            "email": email,
            "exp": now + 60,
            "iat": now,
            "nonce": challenge["nonce"],
        }
        for change, expected in [
            ({}, 200),
            ({"nonce": "different"}, 403),
            ({"aud": "other-client"}, 403),
            ({"iss": "https://other.example.test"}, 403),
        ]:
            signed = jwt.encode(
                {"alg": "RS256", "kid": "test"}, {**identity, **change}, key
            )
            token_exchange = AsyncMock(
                return_value={"access_token": "opaque", "id_token": signed}
            )
            monkeypatch.setattr(provider, "fetch_access_token", token_exchange)
            result = client.post(base + "complete", json=exchange)
            assert result.status_code == expected, result.text
            token_exchange.assert_awaited_once_with(
                redirect_uri=CALLBACK,
                grant_type="authorization_code",
                code="one-time",
                code_verifier=challenge["code_verifier"],
            )
