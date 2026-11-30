import os
from uuid import UUID

# Immutable for the lifetime of the server process.
ADMIN_EMAILS = frozenset(
    email.strip().lower()
    for email in os.environ.get("MILL_ADMIN_EMAILS", "").split(",")
    if email.strip()
)


def configured_owner() -> UUID | None:
    try:
        return UUID(os.getenv("MILL_ADMIN_USER_ID", "").strip())
    except ValueError:
        return None
