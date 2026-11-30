"""Publish the motion preset sources and their rendered previews."""

import json
from pathlib import Path

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "8f402b1d6ce7"
down_revision = "7ab3129cf055"
branch_labels = None
depends_on = None

catalog = sa.table(
    "editing_catalog",
    *(sa.column(key, sa.String) for key in ("kind", "slug", "name", "english")),
    sa.column("source", JSONB),
    sa.column("preview", sa.LargeBinary),
)


def publish(version):
    folder = (
        Path(__file__).resolve().parents[2] / "app/infrastructure/editing/transitions"
    )
    if version == 2:
        folder = folder / "v2"
    for entry in json.loads((folder / "catalog.json").read_text()):
        slug = entry["slug"]
        source = {
            key: entry[key] for key in ("frames", "description", "english_description")
        }
        source.update(version=version, code=(folder / f"{slug}.py").read_text())
        if version == 2:
            source["material_code"] = (folder / "material.py").read_text()
        op.get_bind().execute(
            catalog.update()
            .where(catalog.c.kind == "transition", catalog.c.slug == slug)
            .values(
                name=entry["name"],
                english=entry["english"],
                source=source,
                preview=(folder / f"{slug}.mp4").read_bytes(),
            )
        )


def upgrade():
    publish(2)


def downgrade():
    publish(1)
