"""Replace decorative transitions with short, footage-led cuts in the catalog."""

import json
from pathlib import Path

from app.infrastructure.database.legacy_editing_catalog import replay

revision = "a8130ce29d56"
down_revision = "8f402b1d6ce7"
branch_labels = None
depends_on = None


def changes():
    return json.loads(Path(__file__).with_name("a8130ce29d56_objects.json").read_text())


def upgrade():
    replay(changes()["up"])


def downgrade():
    replay(changes()["down"], downgrade=True)
