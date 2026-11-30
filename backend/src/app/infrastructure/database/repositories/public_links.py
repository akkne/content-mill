from uuid import UUID

from sqlalchemy import or_, select

from app.domain.public_links import PREFIX, ObjectKind, public_id
from app.infrastructure.database.models import (
    KnowledgeNodeModel,
    ProjectModel,
    UserModel,
    VideoModel,
)
from app.infrastructure.database.session import session_factory

MODELS = {
    "project": ProjectModel,
    "video": VideoModel,
    "node": KnowledgeNodeModel,
    "owner": UserModel,
}


def resolve_links(groups: dict[ObjectKind, list[str]], owner: UUID | None) -> dict:
    result = {}
    with session_factory()() as session:
        for kind, values in groups.items():
            model = MODELS[kind]
            ids, numbers = [], []
            for value in values:
                prefix, _, digits = value.lower().partition("-")
                if (
                    prefix == PREFIX[kind]
                    and digits.isascii()
                    and digits.isdecimal()
                    and 6 <= len(digits) <= 10
                ):
                    numbers.append(int(digits))
                else:
                    try:
                        ids.append(UUID(value))
                    except ValueError:
                        continue
            columns = [model.id, model.public_number]
            if kind == "node":
                columns.append(KnowledgeNodeModel.project_id)
            stmt = select(*columns).where(
                or_(model.id.in_(ids), model.public_number.in_(numbers))
            )
            if kind == "node":
                stmt = stmt.where(KnowledgeNodeModel.archived_at.is_(None))
            if owner is not None:
                if kind == "owner":
                    stmt = stmt.where(UserModel.id == owner)
                else:
                    if kind != "project":
                        stmt = stmt.join(
                            ProjectModel, ProjectModel.id == model.project_id
                        )
                    stmt = stmt.where(ProjectModel.owner_id == owner)
            result[kind] = [
                {
                    "id": row.id,
                    "code": public_id(kind, row.public_number),
                    **({"project": row.project_id} if kind == "node" else {}),
                }
                for row in session.execute(stmt)
            ]
    return result
