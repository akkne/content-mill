"""Publish version one of the five photographic transitions."""

import json
from pathlib import Path

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "7ab3129cf055"
down_revision = "e9b138c523f2"
branch_labels = None
depends_on = None

catalog = sa.table(
    "editing_catalog",
    *(sa.column(key, sa.String) for key in ("kind", "slug", "name", "english")),
    sa.column("source", JSONB),
    sa.column("preview", sa.LargeBinary),
)


def upgrade():
    folder = (
        Path(__file__).resolve().parents[2] / "app/infrastructure/editing/transitions"
    )
    for entry in json.loads((folder / "catalog.json").read_text()):
        slug = entry["slug"]
        op.get_bind().execute(
            catalog.insert().values(
                kind="transition",
                slug=slug,
                name=entry["name"],
                english=entry["english"],
                source={
                    "version": 1,
                    "frames": entry["frames"],
                    "description": entry["description"],
                    "english_description": entry["english_description"],
                    "code": (folder / (slug + ".py")).read_text(),
                },
                preview=(folder / (slug + ".mp4")).read_bytes(),
            )
        )


def downgrade():
    names = ["swipe", "zoom_in", "zoom_out", "wipe", "dissolve"]
    op.get_bind().execute(
        catalog.delete().where(
            catalog.c.kind == "transition", catalog.c.slug.in_(names)
        )
    )
