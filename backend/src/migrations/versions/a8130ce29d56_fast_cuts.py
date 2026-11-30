"""Replace decorative transitions with short, footage-led cuts in the catalog."""

import json
from pathlib import Path

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "a8130ce29d56"
down_revision = "8f402b1d6ce7"
branch_labels = None
depends_on = None

catalog = sa.table(
    "editing_catalog",
    *(sa.column(k, sa.String) for k in ("kind", "slug", "name", "english")),
    sa.column("source", JSONB),
    sa.column("preview", sa.LargeBinary),
)


def publish(version):
    root = (
        Path(__file__).resolve().parents[2]
        / "app/infrastructure/editing/transitions"
        / f"v{version}"
    )
    for entry in json.loads((root / "catalog.json").read_text()):
        slug = entry["slug"]
        source = {k: entry[k] for k in ("frames", "description", "english_description")}
        source.update(version=version, code=(root / f"{slug}.py").read_text())
        if version == 2:
            source["material_code"] = (root / "material.py").read_text()
        elif slug in {"zoom_in", "zoom_out"}:
            source["optics_code"] = (root / "optics.py").read_text()
        op.get_bind().execute(
            catalog.update()
            .where(catalog.c.kind == "transition", catalog.c.slug == slug)
            .values(
                name=entry["name"],
                english=entry["english"],
                source=source,
                preview=(root / f"{slug}.mp4").read_bytes(),
            )
        )


def upgrade():
    publish(3)


def downgrade():
    publish(2)
