"""Publish version one of the five photographic transitions."""

import json
from pathlib import Path

from app.infrastructure.database.legacy_editing_catalog import replay

revision = "7ab3129cf055"
down_revision = "e9b138c523f2"
branch_labels = None
depends_on = None


def changes():
    return json.loads(Path(__file__).with_name("7ab3129cf055_objects.json").read_text())


def upgrade():
    replay(changes()["up"])


def downgrade():
    replay(changes()["down"], downgrade=True)
