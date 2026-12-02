import base64
import hashlib
import hmac
import secrets
from uuid import UUID


class SecureTokens:
    def create_access(self) -> str:
        return f"cm_at_{secrets.token_urlsafe(32)}"

    def create_refresh(self) -> str:
        return f"cm_rt_{secrets.token_urlsafe(32)}"

    def rotation_tokens(self, previous: str, session_id: UUID) -> tuple[str, str]:
        # The random session ID stays server-side. The previous token stays client-side.
        def derive(prefix: str) -> str:
            digest = hmac.digest(
                previous.encode(), prefix.encode() + session_id.bytes, "sha256"
            )
            return prefix + base64.urlsafe_b64encode(digest).rstrip(b"=").decode()

        return derive("cm_at_"), derive("cm_rt_")

    def hash(self, token: str) -> str:
        return hashlib.sha256(token.encode("utf-8")).hexdigest()
