"""Publish the word-timed camera, highlight and graphic presets under Transitions."""

import json
from pathlib import Path
from pprint import pformat

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "1bd4e705ca39"
down_revision = "a8130ce29d56"
branch_labels = None
depends_on = None

folder = (
    Path(__file__).resolve().parents[2] / "app/infrastructure/editing/transitions/focus"
)
catalog = sa.table(
    "editing_catalog",
    *(sa.column(key, sa.String) for key in ("kind", "slug", "name", "english")),
    sa.column("source", JSONB),
    sa.column("preview", sa.LargeBinary),
)


def source_code(entry):
    if entry["slug"] == "caption_accent":
        return (folder / "caption_accent.py").read_text()
    if entry["slug"] == "year_counter":
        return (
            (folder / "year_counter.py").read_text()
            + """

if __name__ == "__main__":
    import json
    import sys
    from pathlib import Path

    folder = Path(sys.argv[1])  # Unpacked focus-michelin.zip
    manifest = json.loads((folder / "assets.json").read_text())
    target = "calendar-years.mov"
    with Image.open(folder / manifest["images"]["page-106"]) as reference:
        write_calendar(folder / target, reference.convert("RGB"))
    manifest["images"]["animation-layer-8"] = target  # Scene 9, zero-based
    (folder / "assets.json").write_text(json.dumps(manifest, indent=2))
"""
        )
    visual = pformat(entry["storyboard_call"]["visual"], sort_dicts=False)
    return (
        (folder / "photo_frame.py").read_text()
        + f"""

if __name__ == "__main__":
    import sys

    folder = Path(sys.argv[1])  # Unpacked focus-michelin.zip
    visual = {visual}
    draw_frame = prepare_frame(folder, visual)
    draw_frame(0.5).save("midpoint.png")
"""
    )


def entries():
    return json.loads((folder / "catalog.json").read_text())


def upgrade():
    for entry in entries():
        slug = entry["slug"]
        source = {
            key: entry[key]
            for key in (
                "description",
                "english_description",
                "frames",
                "storyboard_call",
                "poster",
            )
        }
        if slug not in {"year_counter", "caption_accent"}:
            source["motion_code"] = (
                folder.parents[2] / "video/detail_motion.py"
            ).read_text()
        op.get_bind().execute(
            catalog.insert().values(
                kind="transition",
                slug=slug,
                name=entry["name"],
                english=entry["english"],
                source={**source, "version": 1, "code": source_code(entry)},
                preview=(folder / f"{slug}.mp4").read_bytes(),
            )
        )


def downgrade():
    op.get_bind().execute(
        catalog.delete().where(
            catalog.c.kind == "transition",
            catalog.c.slug.in_([entry["slug"] for entry in entries()]),
        )
    )
