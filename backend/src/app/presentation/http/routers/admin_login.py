import os

import httpx
from authlib.integrations.base_client.errors import OAuthError
from authlib.oauth2 import OAuth2Error
from fastapi import APIRouter, HTTPException, Response
from joserfc.errors import JoseError
from pydantic import BaseModel, Field

from app import owner
from app.domain.auth import InvalidCredentials
from app.infrastructure.security.admin_sso import CALLBACK, provider
from app.presentation.http.dependencies import AuthServiceDependency
from app.presentation.http.routers.auth import token_response
from app.presentation.http.schemas.auth import TokenPairResponse

router = APIRouter(prefix="/api/v1/auth/admin-sso")


class CodeExchange(BaseModel):
    code: str = Field(min_length=1, max_length=8192)
    nonce: str = Field(min_length=16, max_length=256)
    code_verifier: str = Field(min_length=43, max_length=128)


async def configured_provider():
    client = provider()
    if not client:
        raise HTTPException(503, "Admin SSO is not configured")
    try:
        metadata = await client.load_server_metadata()
    except httpx.HTTPError as error:
        raise HTTPException(503, "Admin SSO is unavailable") from error
    if metadata.get("issuer") != os.environ["MILL_ADMIN_OIDC_ISSUER"].rstrip("/"):
        raise HTTPException(503, "Invalid SSO issuer")
    return client


@router.post("/start")
async def start(response: Response):
    client = await configured_provider()
    response.headers["Cache-Control"] = "no-store"
    return await client.create_authorization_url(CALLBACK)


@router.post("/complete", response_model=TokenPairResponse)
async def complete(
    data: CodeExchange, response: Response, service: AuthServiceDependency
):
    client = await configured_provider()
    try:
        tokens = await client.fetch_access_token(
            redirect_uri=CALLBACK,
            grant_type="authorization_code",
            code=data.code,
            code_verifier=data.code_verifier,
        )
        claims = await client.parse_id_token(
            tokens,
            nonce=data.nonce,
            claims_options={
                "iss": {"value": client.server_metadata["issuer"]},
                "aud": {"value": client.client_id},
            },
        )
        if (
            not claims
            or claims.get("email_verified") is not True
            or not isinstance(claims.get("email"), str)
        ):
            raise InvalidCredentials
        pair = service.login_verified_admin(claims["email"], owner.ADMIN_EMAILS)
    except (OAuthError, OAuth2Error, JoseError, InvalidCredentials) as error:
        raise HTTPException(403, "Admin sign-in denied") from error
    except httpx.HTTPError as error:
        raise HTTPException(503, "Admin SSO is unavailable") from error
    return token_response(pair, response)
