"""Publish the In Focus black window in the effects catalog."""

from pathlib import Path

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "372ac285d0fb"
down_revision = "1bd4e705ca39"
branch_labels = None
depends_on = None

folder = Path(__file__).resolve().parents[2] / "app/infrastructure/editing/effects"
catalog = sa.table(
    "editing_catalog",
    *(sa.column(key, sa.String) for key in ("kind", "slug", "name", "english")),
    sa.column("source", JSONB),
    sa.column("preview", sa.LargeBinary),
)


def upgrade():
    op.get_bind().execute(
        catalog.insert().values(
            kind="effect",
            slug="black_window",
            name="Видео в чёрной рамке",
            english="Black frame",
            source={
                "version": 1,
                "description": "Видео заполняет окно со скруглёнными углами. Внизу остаётся чёрное поле для титров.",
                "english_description": "The video fills a rounded window with black space below for captions.",
                "storyboard_call": {
                    "visual": {"photo_window": True, "framing": "detail"}
                },
                "poster": "/effects/black_window-v1.webp",
                "code": (folder / "black_window_v1.py").read_text(),
            },
            preview=(folder / "black_window_v1.mp4").read_bytes(),
        )
    )


def downgrade():
    op.get_bind().execute(
        catalog.delete().where(
            catalog.c.kind == "effect", catalog.c.slug == "black_window"
        )
    )
