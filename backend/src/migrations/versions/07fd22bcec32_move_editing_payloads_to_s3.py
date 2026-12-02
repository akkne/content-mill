"""Keep only immutable S3 identifiers in the retired database gallery."""

import json
from hashlib import sha256

import sqlalchemy as sa
from alembic import op

from app.infrastructure.database.legacy_editing_catalog import (
    BLOBS,
    legacy_payload,
    stored_body,
    table,
)
from app.infrastructure.storage.s3_documents import S3DocumentStore

revision = "07fd22bcec32"
down_revision = "f0c15eb76664"
branch_labels = None
depends_on = None


def archive(store, body):
    if body is None:
        return None
    digest = sha256(body).hexdigest()
    store.put(BLOBS + digest, body, "application/octet-stream")
    stored_body(store, digest)
    return digest


def upgrade():
    db = op.get_bind()
    store = S3DocumentStore()
    for row in db.execute(sa.select(table)).mappings().all():
        if row.source is None and row.preview is None:
            continue
        if isinstance(row.source, dict) and "s3_objects" in row.source:
            continue
        source = (
            json.dumps(row.source, ensure_ascii=False).encode() if row.source else None
        )
        refs = {
            "source": archive(store, source),
            "preview": archive(store, row.preview),
        }
        db.execute(
            table.update()
            .where(table.c.kind == row.kind, table.c.slug == row.slug)
            .values(source={"s3_objects": refs}, preview=None)
        )


def downgrade():
    db = op.get_bind()
    store = S3DocumentStore()
    for row in db.execute(sa.select(table)).mappings().all():
        if row.source and "s3_objects" in row.source:
            db.execute(
                table.update()
                .where(table.c.kind == row.kind, table.c.slug == row.slug)
                .values(**legacy_payload(store, row.source["s3_objects"]))
            )
