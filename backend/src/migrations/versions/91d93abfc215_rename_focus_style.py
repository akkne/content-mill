"""Rename the published Focus edit and existing project folders."""

import sqlalchemy as sa
from alembic import op

revision = "91d93abfc215"
down_revision = "e8db2b977dd9"
branch_labels = None
depends_on = None

old = ("В фокусе", "In Focus")
new = ("Быстрый монтаж рилса с вставкой фото", "Fast reel edit with photo inserts")


def rename(before, after):
    catalog = sa.table(
        "editing_catalog", *(sa.column(k) for k in ("kind", "slug", "name", "english"))
    )
    nodes = sa.table(
        "knowledge_nodes",
        *(sa.column(k) for k in ("folder_role", "name", "english_name", "revision")),
    )
    db = op.get_bind()
    db.execute(
        catalog.update()
        .where(catalog.c.kind == "montage", catalog.c.slug == "focus")
        .values(name=after[0], english=after[1])
    )
    db.execute(
        nodes.update()
        .where(nodes.c.folder_role == "style:focus", nodes.c.name == before[0])
        .values(name=after[0], english_name=after[1], revision=nodes.c.revision + 1)
    )


def upgrade():
    rename(old, new)


def downgrade():
    rename(new, old)
