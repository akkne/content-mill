"""Version and verify the packaged editing prompts in one existing project."""

import argparse
import json
import sys
from uuid import UUID

from app.container import knowledge_service
from app.infrastructure.database.models import ProjectModel
from app.infrastructure.database.session import session_factory
from app.infrastructure.starter_prompts import starter_prompts


def sync(project, owner, service, entries, history, apply):
    nodes = {(n.parent_id, n.name): n for n in service.list_nodes(project, owner)}
    pending = []
    for entry in entries:
        parent = None
        for component in entry.parent.split("/"):
            folder = nodes.get((parent, component))
            if folder is None and apply:
                folder = service.create_node(
                    project, owner, parent, "folder", component
                )
                nodes[parent, component] = folder
            if folder is None:
                break
            parent = folder.id
        node = nodes.get((parent, entry.name)) if folder else None
        target = entry.content.decode()
        if node:
            node, version, current = service.document_content(project, owner, node.id)
            if current == target:
                continue
            if version and version.sha256 not in history.get(entry.id, []):
                raise ValueError(
                    f"Проектный текст изменён редактором: {entry.parent}/{entry.name}. Сверьте изменения перед обновлением."
                )
        if apply:
            if not node:
                node = service.create_node(
                    project, owner, parent, "document", entry.name
                )
            _, saved = service.save_document(
                project, owner, node.id, node.revision, target, "markdown"
            )
            _, _, actual = service.document_content(
                project, owner, node.id, saved.version
            )
            if actual != target:
                raise RuntimeError(f"Не прошла проверка S3: {entry.name}")
        pending.append(f"{entry.parent}/{entry.name}")
    return pending


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=UUID)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    history = json.load(sys.stdin)
    with session_factory()() as session:
        project = session.get(ProjectModel, args.project)
        if not project:
            parser.error("Не найден проект")
        owner = project.owner_id
    inputs = (args.project, owner, knowledge_service(), starter_prompts(), history)
    pending = sync(*inputs, apply=False)
    if args.apply:
        sync(*inputs, apply=True)
        if sync(*inputs, apply=False):
            raise RuntimeError("Остались отличия")
    print(
        json.dumps(
            {
                "project": str(args.project),
                "changed" if args.apply else "pending": pending,
            },
            ensure_ascii=False,
        )
    )
    return int(bool(pending) and not args.apply)


if __name__ == "__main__":
    sys.exit(main())
