import os
from functools import lru_cache

from authlib.integrations.starlette_client import OAuth


@lru_cache(maxsize=1)
def provider():
    issuer = os.getenv("MILL_ADMIN_OIDC_ISSUER", "").rstrip("/")
    client = os.getenv("MILL_ADMIN_OIDC_CLIENT_ID")
    secret = os.getenv("MILL_ADMIN_OIDC_CLIENT_SECRET")
    if not issuer.startswith("https://") or not client or not secret:
        return None
    return OAuth().register(
        name="admin",
        client_id=client,
        client_secret=secret,
        server_metadata_url=issuer + "/.well-known/openid-configuration",
        client_kwargs={"scope": "openid email", "code_challenge_method": "S256"},
    )


CALLBACK = "https://admin.mill-content.ru/login/callback"
