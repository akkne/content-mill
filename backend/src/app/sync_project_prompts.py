"""Version and verify the published S3 editing prompts in one existing project."""

import argparse
import json
import sys
from contextlib import ExitStack
from dataclasses import replace
from hashlib import sha256
from uuid import UUID

from app.application.knowledge.montage import loose_style_files, prompt_folder
from app.application.knowledge.seed_documents import append_version, create_entry
from app.application.knowledge.style_library import SECTIONS, section
from app.application.knowledge.subtitles import library_folder
from app.container import knowledge_service
from app.domain.project import RevisionConflict
from app.editing_catalog import validate_content
from app.infrastructure.database.models import ProjectModel
from app.infrastructure.database.session import session_factory
from app.infrastructure.starter_prompts.templates import load_catalog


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


def sync_style_files(project, owner, service, style, template, apply, overrides):
    catalog = template.catalog
    paths = {("Пример.mp4",): template.style["preview"]}
    for path in template.material_paths():
        paths[("Схемы и материалы", *path.removeprefix("materials/").split("/"))] = path
    for kind, (name, _) in SECTIONS.items():
        for path in catalog.preset_paths(kind):
            stem = path.removesuffix(".json")
            for key in (path, stem + ".mp4"):
                if key in catalog.files:
                    paths[(name, key.rsplit("/", 1)[1])] = key
        for path in catalog.definition["references"][kind]:
            paths[(name, "Исходники", path.rsplit("/", 1)[1])] = path

    pending = []
    with service.unit_of_work() as work, ExitStack() as cleanup:
        repo = work.repository
        service._owned(work, project, owner)
        nodes = {(n.parent_id, n.name): n for n in repo.list(project)}
        # Retire only former stock paths with a known published checksum.
        # A project may have kept a different file under the same name.
        empty_candidates = {}
        for relative, digests in template.style.get("retired", {}).items():
            parent = style
            for part in relative.split("/"):
                node = nodes.get((parent.id, part))
                if not node:
                    break
                if parent.folder_role is None and parent.kind == "folder":
                    empty_candidates[parent.id] = parent
                parent = node
            else:
                versions = repo.versions(node.id)
                display = f"{style.name}/{relative}"
                pending.append(display)
                if not versions or versions[0].sha256 not in digests:
                    # Keep editor-owned versions visible outside the active inputs.
                    overrides.add(display)
                    if apply:
                        archive = style
                        for part in ["Архив шаблона", *relative.split("/")[:-1]]:
                            key = (archive.id, part)
                            if key not in nodes:
                                nodes[key] = repo.create(
                                    project, archive.id, "folder", part
                                )
                            archive = nodes[key]
                            if archive.kind != "folder":
                                raise ValueError(f"Путь архива занят: {part}")
                        if (archive.id, node.name) in nodes:
                            raise ValueError(f"В архиве уже есть файл: {display}")
                        if not repo.change(
                            project, node.id, node.revision, parent_id=archive.id
                        ):
                            raise RevisionConflict
                elif apply and not repo.archive(project, [], node.id, node.revision):
                    raise RevisionConflict
        if apply and empty_candidates:
            remaining = repo.list(project)
            for folder in reversed(list(empty_candidates.values())):
                if not any(n.parent_id == folder.id for n in remaining):
                    if not repo.archive(project, [], folder.id, folder.revision):
                        raise RevisionConflict
                    remaining = [n for n in remaining if n.id != folder.id]
        for parts, path in paths.items():
            parent = style
            for name in parts[:-1]:
                parent = nodes.get((parent.id, name)) if parent else None
            node = nodes.get((parent.id, parts[-1])) if parent else None
            display = "/".join([style.name, *parts])
            if not node:
                pending.append(display)
                if apply and parent:
                    create_entry(
                        project,
                        parent.id,
                        replace(catalog.entry(path), name=parts[-1]),
                        repo,
                        service.store,
                        cleanup,
                    )
                continue
            versions = repo.versions(node.id)
            if versions:
                current = versions[0]
                body = service.store.get(current.storage_key)
                if sha256(body).hexdigest() != current.sha256:
                    raise ValueError(f"Не совпала контрольная сумма: {display}")
                if current.sha256 == catalog.files[path]:
                    continue
                if current.sha256 not in catalog.definition["history"].get(path, []):
                    validate_content(display, body)
                    overrides.add(display)
                    continue
            pending.append(display)
            if apply:
                append_version(
                    node,
                    catalog.entry(path),
                    versions[0].version + 1 if versions else 1,
                    repo,
                    service.store,
                    cleanup,
                )
        if apply:
            work.commit()
            cleanup.pop_all()
    return pending


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=UUID)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    catalog = load_catalog()
    history = catalog.definition["history"]
    with session_factory()() as session:
        project = session.get(ProjectModel, args.project)
        if not project:
            parser.error("Не найден проект")
        owner = project.owner_id
    service = knowledge_service()
    nodes = service.list_nodes(args.project, owner)
    entries = list(catalog.starter_prompts())
    by_id = {n.id: n for n in nodes}
    missing_libraries = []
    overrides = set()
    for slug in catalog.definition["styles"]:
        template = catalog.template(slug)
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
            missing_libraries.extend(
                sync_style_files(
                    args.project, owner, service, folder, template, False, overrides
                )
            )
            if args.apply:
                service.add_montage(args.project, owner, template)
                sync_style_files(
                    args.project, owner, service, folder, template, True, overrides
                )
                if sync_style_files(
                    args.project, owner, service, folder, template, False, overrides
                ):
                    raise RuntimeError("Остались отличия в материалах стиля")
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
                "project_variants": sorted(overrides),
                "changed" if args.apply else "pending": pending,
            },
            ensure_ascii=False,
        )
    )
    return int(bool(pending) and not args.apply)


if __name__ == "__main__":
    sys.exit(main())
