"""Publish the editorial artwork and matching previews for the twelve built-in animations."""

import json
from pathlib import Path

from app.infrastructure.database.legacy_editing_catalog import replay

revision = "f0c15eb76664"
down_revision = "91d93abfc215"
branch_labels = None
depends_on = None


def changes():
    return json.loads(Path(__file__).with_name("f0c15eb76664_objects.json").read_text())


def upgrade():
    replay(changes()["up"])


def downgrade():
    replay(changes()["down"], downgrade=True)
