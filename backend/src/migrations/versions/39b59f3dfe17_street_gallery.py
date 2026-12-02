"""Publish the street-footage presets in the transitions and effects libraries."""

import json
from pathlib import Path

from app.infrastructure.database.legacy_editing_catalog import replay

revision = "39b59f3dfe17"
down_revision = "372ac285d0fb"
branch_labels = None
depends_on = None


def changes():
    return json.loads(Path(__file__).with_name("39b59f3dfe17_objects.json").read_text())


def upgrade():
    replay(changes()["up"])


def downgrade():
    replay(changes()["down"], downgrade=True)
