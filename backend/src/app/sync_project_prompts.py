"""Version and verify the packaged editing prompts in one existing project."""

import argparse
import json
import sys
from dataclasses import replace
from uuid import UUID

from app.application.knowledge.montage import loose_style_files, prompt_folder
from app.application.knowledge.style_library import SECTIONS, section
from app.application.knowledge.subtitles import library_folder
from app.container import knowledge_service
from app.infrastructure.database.models import ProjectModel
from app.infrastructure.database.session import session_factory
from app.infrastructure.starter_prompts import starter_prompts
from app.infrastructure.starter_prompts.templates import TEMPLATES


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
    service = knowledge_service()
    nodes = service.list_nodes(args.project, owner)
    entries = list(starter_prompts())
    by_id = {n.id: n for n in nodes}
    missing_libraries = []
    for template in TEMPLATES.values():
        folder = next(
            (n for n in nodes if n.folder_role == "style:" + template.slug), None
        )
        if folder is None and template.slug == "michelin":
            legacy = next(
                (n for n in nodes if n.name == "Промпты" and n.parent_id is None), None
            )
            stages = {n.id for n in nodes if legacy and n.parent_id == legacy.id}
            names = {e.name for e in template.documents()}
            if any(n.parent_id in stages and n.name in names for n in nodes):
                if not args.apply:
                    print(
                        json.dumps(
                            {"pending": ["Монтаж/" + template.title]},
                            ensure_ascii=False,
                        )
                    )
                    return 1
                folder = service.add_montage(args.project, owner, template)
                by_id = {n.id: n for n in service.list_nodes(args.project, owner)}
        if folder:
            parts = [folder.name]
            parent = folder.parent_id
            while parent:
                parts.insert(0, by_id[parent].name)
                parent = by_id[parent].parent_id
            if not library_folder(list(by_id.values()), folder.id):
                missing_libraries.append("/".join([*parts, "Субтитры"]))
            for kind, (name, _) in SECTIONS.items():
                if not section(list(by_id.values()), folder, kind):
                    missing_libraries.append("/".join([*parts, name]))
            current_nodes = list(by_id.values())
            prompts = prompt_folder(current_nodes, folder.id)
            missing_libraries.extend(
                "/".join([*parts, n.name])
                for n in loose_style_files(current_nodes, folder.id)
            )
            parts.append(prompts.name if prompts else "Промпты")
            if args.apply:
                service.add_montage(args.project, owner, template)
            entries.extend(
                replace(e, parent="/".join(parts)) for e in template.documents()
            )
    inputs = (args.project, owner, service, entries, history)
    pending = missing_libraries + sync(*inputs, apply=False)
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
