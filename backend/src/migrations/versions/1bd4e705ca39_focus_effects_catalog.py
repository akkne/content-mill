"""Publish the word-timed camera, highlight and graphic presets under Transitions."""

import json
from pathlib import Path

from app.infrastructure.database.legacy_editing_catalog import replay

revision = "1bd4e705ca39"
down_revision = "a8130ce29d56"
branch_labels = None
depends_on = None


def changes():
    return json.loads(Path(__file__).with_name("1bd4e705ca39_objects.json").read_text())


def upgrade():
    replay(changes()["up"])


def downgrade():
    replay(changes()["down"], downgrade=True)
