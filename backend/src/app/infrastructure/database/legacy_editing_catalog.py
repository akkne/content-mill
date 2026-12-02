"""Reproduce the pre-S3 catalog for Alembic upgrades and downgrades."""

import json
from hashlib import sha256

import sqlalchemy as sa
from alembic import context, op
from alembic.script import ScriptDirectory
from sqlalchemy.dialects.postgresql import JSONB, insert

from app.infrastructure.storage.s3_documents import S3DocumentStore

table = sa.table(
    "editing_catalog",
    *(sa.column(name, sa.String) for name in ("kind", "slug", "name", "english")),
    sa.column("source", JSONB),
    sa.column("preview", sa.LargeBinary),
)
BLOBS = "editing/objects/"


def stored_body(store, digest):
    data = store.get(BLOBS + digest)
    if sha256(data).hexdigest() != digest:
        raise ValueError(f"Повреждён объект {digest}")
    return data


def legacy_payload(store, refs):
    source, preview = refs.get("source"), refs.get("preview")
    return {
        "source": json.loads(stored_body(store, source)) if source else None,
        "preview": stored_body(store, preview) if preview else None,
    }


def replay(rows, *, downgrade=False):
    # Direct upgrades to head only need the identifiers of the retired seed files.
    scripts = ScriptDirectory.from_config(context.config)
    legacy_revisions = {
        r.revision for r in scripts.iterate_revisions("f0c15eb76664", "base")
    }
    materialize = downgrade or context.get_revision_argument() in legacy_revisions
    store = S3DocumentStore()
    db = op.get_bind()
    for row in rows:
        identity = (table.c.kind == row["kind"]) & (table.c.slug == row["slug"])
        if row.get("remove"):
            db.execute(table.delete().where(identity))
            continue
        refs = {k: row[k] for k in ("source", "preview")}
        values = {k: row[k] for k in ("slug", "kind", "name", "english")}
        if materialize:
            values.update(legacy_payload(store, refs))
        else:
            values.update(source={"s3_objects": refs}, preview=None)
        query = insert(table).values(**values)
        db.execute(
            query.on_conflict_do_update(
                index_elements=["kind", "slug"],
                set_={
                    k: query.excluded[k]
                    for k in ("name", "english", "source", "preview")
                },
            )
        )
