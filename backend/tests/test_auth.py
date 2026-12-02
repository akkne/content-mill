import os
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Barrier
from uuid import uuid4

import httpx
import pytest
from alembic import command
from alembic.config import Config
from app.application.auth.service import REFRESH_RETRY_WINDOW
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

        # Model a stale replay after the overlap allowed for parallel requests.
        with session_factory()() as db:
            original = db.get(RefreshSessionModel, stored.id)
            original.rotated_at = (
                datetime.now(UTC) - REFRESH_RETRY_WINDOW - timedelta(seconds=1)
            )
            db.commit()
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


def test_parallel_refresh_returns_one_live_pair(account):
    email, _ = account
    with TestClient(app) as client:
        first = client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": "correct-password-123"},
        ).json()
        refresh = {"refresh_token": first["refresh_token"]}
        start = Barrier(4)

        def renew(_):
            start.wait(timeout=10)
            response = client.post("/api/v1/auth/refresh", json=refresh)
            assert response.status_code == 200
            return response.json()

        with ThreadPoolExecutor(max_workers=4) as pool:
            pairs = list(pool.map(renew, range(4)))
        pair = pairs[0]
        assert all(result == pair for result in pairs)
        assert (
            client.get(
                "/api/v1/me",
                headers={"Authorization": "Bearer " + pair["access_token"]},
            ).status_code
            == 200
        )
        assert (
            client.post(
                "/api/v1/auth/logout", json={"refresh_token": pair["refresh_token"]}
            ).status_code
            == 204
        )
        assert client.post("/api/v1/auth/refresh", json=refresh).status_code == 401


@pytest.mark.skipif(
    not os.getenv("TEST_FRONTEND_URL"), reason="requires running Next.js"
)
def test_page_refresh_after_access_cookie_expires(account):
    email, _ = account
    tokens = auth_service().login(email, "correct-password-123", "frontend-test")
    origin = os.environ["TEST_FRONTEND_URL"]

    def visit(path_and_language):
        path, language = path_and_language
        response = httpx.get(
            origin + path,
            cookies={"mill_refresh": tokens.refresh_token, "mill_language": language},
            timeout=30,
        )
        assert response.status_code == 200
        heading = "Шаблоны монтажа" if language == "ru" else "Editing templates"
        assert heading in response.text
        return response.cookies["mill_access"], response.cookies["mill_refresh"]

    with ThreadPoolExecutor(max_workers=2) as pool:
        pairs = list(pool.map(visit, [("/montage", "ru"), ("/editing/effects", "en")]))
    assert pairs[0] == pairs[1]
    assert auth_service().current_user(pairs[0][0]).email == email
    # A new section must inherit protection before a page handler is added.
    anonymous = httpx.get(origin + "/future-section")
    assert anonymous.status_code == 307
    assert anonymous.headers["location"].endswith("/login")
    assert httpx.get(origin + "/login").status_code == 200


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


def test_startup_admin_email_applies_on_registration_and_existing_sessions(
    unused_email, monkeypatch
):
    from importlib import reload

    from app import owner

    original = owner.ADMIN_EMAILS
    monkeypatch.setenv(
        "MILL_ADMIN_EMAILS", f" other@example.com, {unused_email.upper()} "
    )
    reload(owner)
    try:
        service = auth_service()
        with service.unit_of_work() as work:
            assert work.repository.user_by_email(unused_email) is None
        with TestClient(app, client=(str(uuid4()), 5000)) as client:
            payload = {
                "email": unused_email,
                "display_name": "Admin",
                "password": "password-12345",
            }
            created = client.post("/api/v1/auth/register", json=payload)
            assert created.status_code == 201

            def headers(pair):
                return {"Authorization": "Bearer " + pair["access_token"]}

            admin = headers(created.json())
            assert client.get("/api/v1/me", headers=admin).json()["is_admin"]
            signed_in = client.post("/api/v1/auth/login", json=payload).json()
            assert (
                client.get(
                    "/api/v1/admin/users", headers=headers(signed_in)
                ).status_code
                == 200
            )
            monkeypatch.setenv("MILL_ADMIN_EMAILS", "")
            assert client.get("/api/v1/admin/users", headers=admin).status_code == 200
            reload(owner)
            assert client.get("/api/v1/admin/users", headers=admin).status_code == 403
            assert (
                client.get(
                    "/api/v1/admin/users", headers=headers(signed_in)
                ).status_code
                == 403
            )
    finally:
        owner.ADMIN_EMAILS = original
