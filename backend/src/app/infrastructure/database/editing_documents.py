"""Find versioned project materials whose text lives exclusively in object storage."""

from sqlalchemy import or_, select

from app.infrastructure.database.models import KnowledgeNodeModel as Node


def editing_documents(project_id=None):
    roots = select(Node.id).where(
        Node.kind == "folder",
        or_(
            Node.folder_role.in_(("montage", "motion_library")),
            Node.folder_role.like("style:%"),
            Node.name.in_(
                ("Монтаж", "Промпты", "Ролики", "Референсы", "Формулы роликов")
            ),
        ),
    )
    if project_id is not None:
        roots = roots.where(Node.project_id == project_id)
    tree = roots.cte("editing_nodes", recursive=True)
    tree = tree.union(select(Node.id).join(tree, Node.parent_id == tree.c.id))
    return (
        select(Node.id).join(tree, Node.id == tree.c.id).where(Node.kind == "document")
    )
