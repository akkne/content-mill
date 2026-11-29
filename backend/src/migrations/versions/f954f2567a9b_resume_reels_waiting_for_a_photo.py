"""Resume reels paused by the retired manual photo replacement step."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, array

revision = "f954f2567a9b"
down_revision = "2350674e933e"
branch_labels = None
depends_on = None


def upgrade() -> None:
    videos = sa.table(
        "videos",
        sa.column("status", sa.String),
        sa.column("settings", JSONB),
        sa.column("ready_at", sa.DateTime(timezone=True)),
    )
    op.execute(
        videos.update()
        .where(
            videos.c.status == "draft",
            videos.c.settings["production"]["stage"].astext
            == "reference_photo_replace",
        )
        .values(
            status="generating",
            ready_at=sa.func.now(),
            settings=sa.func.jsonb_set(
                videos.c.settings,
                array(["production", "stage"]),
                sa.func.to_jsonb(sa.cast("reference_photo_search", sa.Text)),
            ),
        )
    )


def downgrade() -> None:
    # Resumed work may already have reached preview or final rendering.
    pass
