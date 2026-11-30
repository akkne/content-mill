"""allocate permanent public link numbers

Revision ID: 2f2a78b6cb6b
Revises: 97691cf41bbb
Create Date: 2026-11-30 16:17:55.592973

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "2f2a78b6cb6b"
down_revision: str | Sequence[str] | None = "97691cf41bbb"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


tables = ("knowledge_nodes", "projects", "users", "videos")


def upgrade() -> None:
    for table in tables:
        op.add_column(
            table,
            sa.Column(
                "public_number",
                sa.BigInteger(),
                sa.Identity(always=True, maxvalue=9_999_999_999),
                nullable=False,
            ),
        )
        op.create_unique_constraint(
            f"{table}_public_number_key", table, ["public_number"]
        )


def downgrade() -> None:
    for table in reversed(tables):
        op.drop_column(table, "public_number")
