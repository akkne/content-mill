"""Publish the opt-in Focus template alongside Michelin."""

import sqlalchemy as sa
from alembic import op

revision = "e9b138c523f2"
down_revision = "2f2a78b6cb6b"
branch_labels = None
depends_on = None

catalog = sa.table(
    "editing_catalog",
    *(sa.column(key, sa.String) for key in ("kind", "slug", "name", "english")),
)


def upgrade():
    op.get_bind().execute(
        catalog.insert().values(
            kind="montage", slug="focus", name="В фокусе", english="In Focus"
        )
    )


def downgrade():
    op.get_bind().execute(
        catalog.delete().where(catalog.c.kind == "montage", catalog.c.slug == "focus")
    )
