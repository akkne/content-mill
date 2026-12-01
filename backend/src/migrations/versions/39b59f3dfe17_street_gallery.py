"""Publish the street-footage presets in the transitions and effects libraries."""

import json
from pathlib import Path

import sqlalchemy as sa
from alembic import op
from alembic.script import ScriptDirectory
from sqlalchemy.dialects.postgresql import JSONB

revision = "39b59f3dfe17"
down_revision = "372ac285d0fb"
branch_labels = None
depends_on = None

root = Path(__file__).resolve().parents[2] / "app/infrastructure"
folder = root / "editing/street_v2"
catalog = sa.table(
    "editing_catalog",
    *(sa.column(k, sa.String) for k in ("kind", "slug")),
    sa.column("source", JSONB),
    sa.column("preview", sa.LargeBinary),
)


def entries():
    return json.loads((folder / "catalog.json").read_text())


def upgrade():
    db = op.get_bind()
    db.execute(
        catalog.delete().where(
            catalog.c.kind == "transition",
            catalog.c.slug.in_(("caption_accent", "year_counter")),
        )
    )
    code = (folder / "preview.py").read_text()
    motion_code = (root / "video/detail_motion.py").read_text()
    for entry in entries():
        slug = entry["slug"]
        motion = entry["motion"]
        visual = {
            "kind": "photo",
            "asset": "street-map"
            if motion["kind"] == "trace"
            else entry["clip"] + "-frame",
            "intent": motion["kind"],
            "motion": motion,
            "photo_window": False,
        }
        source = {
            "version": 2,
            "frames": entry["frames"],
            "description": entry["description"],
            "english_description": entry["english_description"],
            "storyboard_call": {
                "start_word": 0,
                "result_word": 1,
                "direction": entry["description"],
                "source": "Tears of Steel · Blender Foundation · CC BY 3.0",
                "visual": visual,
            },
            "poster": f"/{entry['kind']}s/{slug}-v2.webp",
            "code": code,
            "motion_code": motion_code,
        }
        db.execute(
            catalog.update()
            .where(catalog.c.kind == "transition", catalog.c.slug == slug)
            .values(
                kind=entry["kind"],
                source=source,
                preview=(folder / (slug + ".mp4")).read_bytes(),
            )
        )


def downgrade():
    db = op.get_bind()
    for entry in entries():
        db.execute(
            catalog.delete().where(
                catalog.c.kind == entry["kind"], catalog.c.slug == entry["slug"]
            )
        )
    # Republish the ten original rows with their exact v1 source, names and media.
    scripts = ScriptDirectory.from_config(op.get_context().config)
    scripts.get_revision("1bd4e705ca39").module.upgrade()
