"""Published templates are read from PostgreSQL. Project copies have independent versions."""

from sqlalchemy import select

from app.infrastructure.database.models import EditingCatalogModel as Entry
from app.infrastructure.database.session import session_factory


def catalog_entries(kind: str) -> list[dict]:
    with session_factory()() as session:
        rows = session.scalars(
            select(Entry).where(Entry.kind == kind).order_by(Entry.slug)
        )
        return [
            {
                "slug": row.slug,
                "name": row.name,
                "english": row.english,
                **(row.source or {}),
            }
            for row in rows
        ]


def animation_entry(slug: str) -> dict:
    with session_factory()() as session:
        row = session.get(Entry, ("animation", slug))
        if row is None:
            raise KeyError(slug)
        return {"name": row.name, "english": row.english, **row.source}


def catalog_preview(kind: str, slug: str) -> bytes | None:
    with session_factory()() as session:
        return session.scalar(
            select(Entry.preview).where(Entry.kind == kind, Entry.slug == slug)
        )
