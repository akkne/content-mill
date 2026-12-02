"""Publish the In Focus black window in the effects catalog."""

import json
from pathlib import Path

from app.infrastructure.database.legacy_editing_catalog import replay

revision = "372ac285d0fb"
down_revision = "1bd4e705ca39"
branch_labels = None
depends_on = None


def changes():
    return json.loads(Path(__file__).with_name("372ac285d0fb_objects.json").read_text())


def upgrade():
    replay(changes()["up"])


def downgrade():
    replay(changes()["down"], downgrade=True)
