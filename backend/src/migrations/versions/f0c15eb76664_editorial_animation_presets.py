"""Publish the editorial artwork and matching previews for the twelve built-in animations."""

import json
from pathlib import Path

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

from app.infrastructure.animations.editorial_v2 import ARTWORK, preset_source

revision = "f0c15eb76664"
down_revision = "91d93abfc215"
branch_labels = None
depends_on = None

animations = Path(__file__).resolve().parents[2] / "app/infrastructure/animations"
catalog = sa.table(
    "editing_catalog",
    sa.column("kind", sa.String),
    sa.column("slug", sa.String),
    sa.column("source", JSONB),
    sa.column("preview", sa.LargeBinary),
)


def publish(slug, source, folder):
    op.get_bind().execute(
        catalog.update()
        .where(catalog.c.kind == "animation", catalog.c.slug == slug)
        .values(source=source, preview=(folder / f"{slug}.mp4").read_bytes())
    )


def upgrade():
    for slug in ARTWORK:
        publish(
            slug, preset_source(slug).model_dump(), animations / "editorial_v2/samples"
        )


def downgrade():
    original = Path(__file__).with_name("97691cf41bbb_catalog.json")
    for row in json.loads(original.read_text()):
        if row["kind"] == "animation" and row["slug"] in ARTWORK:
            publish(row["slug"], row["source"], animations / "samples")
