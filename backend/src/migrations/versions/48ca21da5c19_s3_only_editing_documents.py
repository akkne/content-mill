"""Keep project editing text only in verified S3 objects."""

from hashlib import sha256

import sqlalchemy as sa
from alembic import op

from app.infrastructure.database.editing_documents import editing_documents
from app.infrastructure.database.models import DocumentVersionModel as Version
from app.infrastructure.storage.s3_documents import S3DocumentStore

revision = "48ca21da5c19"
down_revision = "07fd22bcec32"
branch_labels = None
depends_on = None


def migrate(*, restore_index):
    db = op.get_bind()
    store = S3DocumentStore()
    rows = db.execute(
        sa.select(
            Version.id,
            Version.sha256,
            Version.storage_key,
            Version.search_text,
            Version.format,
        ).where(
            Version.node_id.in_(editing_documents()),
            Version.search_text.is_(None)
            if restore_index
            else Version.search_text.is_not(None),
        )
    )
    for row in rows:
        body = store.get_optional(row.storage_key)
        if body is None and row.search_text is not None:
            recovered = row.search_text.encode()
            if sha256(recovered).hexdigest() == row.sha256:
                mime = "text/markdown" if row.format == "markdown" else "text/plain"
                store.put(row.storage_key, recovered, mime)
                body = store.get(row.storage_key)
        if body is None or sha256(body).hexdigest() != row.sha256:
            raise ValueError(f"S3 checksum mismatch for document version {row.id}")
        db.execute(
            sa.update(Version)
            .where(Version.id == row.id)
            .values(search_text=body.decode() if restore_index else None)
        )


def upgrade():
    migrate(restore_index=False)


def downgrade():
    migrate(restore_index=True)
