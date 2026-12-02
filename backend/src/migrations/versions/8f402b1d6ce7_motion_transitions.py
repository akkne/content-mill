"""Publish the motion preset sources and their rendered previews."""

import json
from pathlib import Path

from app.infrastructure.database.legacy_editing_catalog import replay

revision = "8f402b1d6ce7"
down_revision = "7ab3129cf055"
branch_labels = None
depends_on = None


def changes():
    return json.loads(Path(__file__).with_name("8f402b1d6ce7_objects.json").read_text())


def upgrade():
    replay(changes()["up"])


def downgrade():
    replay(changes()["down"], downgrade=True)
