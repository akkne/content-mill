import re
from collections import defaultdict
from pathlib import PurePosixPath
from unicodedata import normalize
from uuid import UUID

from zipstream import ZipStream

from app.application.knowledge.ports import DocumentStore, KnowledgeRepository
from app.domain.knowledge import DocumentStorageError, KnowledgeNode, NodeNotFound


def safe_name(name: str) -> str:
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f\x7f]', "_", normalize("NFC", name)).rstrip(
        ". "
    )
    if re.match(r"^(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(\.|$)", name, re.IGNORECASE):
        return "_" + name
    return name or "_"


def folder_zip(
    repo: KnowledgeRepository,
    store: DocumentStore,
    project_id: UUID,
    project_name: str,
    folder_id: UUID | None,
) -> tuple[str, ZipStream]:
    nodes = repo.list(project_id)
    name = project_name
    if folder_id is not None:
        folder = next(
            (n for n in nodes if n.id == folder_id and n.kind == "folder"), None
        )
        if folder is None:
            raise NodeNotFound
        name = folder.name

    children: dict[UUID | None, list[KnowledgeNode]] = defaultdict(list)
    for node in nodes:
        children[node.parent_id].append(node)

    archive = ZipStream(sized=True)
    root = safe_name(name)
    pending = [(folder_id, root)]
    files = []
    while pending:
        parent, path = pending.pop()
        archive.mkdir(path)
        used = set()
        for node in children[parent]:
            base = safe_name(node.name)
            filename = base
            suffix = PurePosixPath(base).suffix
            counter = 1
            while filename.casefold() in used:
                counter += 1
                filename = f"{base.removesuffix(suffix)} ({counter}){suffix}"
            used.add(filename.casefold())
            entry = f"{path}/{filename}"
            if node.kind == "folder":
                pending.append((node.id, entry))
            else:
                files.append((node, entry))

    objects = repo.latest_file_objects([node.id for node, _ in files])
    for node, path in files:
        if node.id in objects:
            key, size = objects[node.id]
            archive.add(store.iter_bytes(key), path, size=size)
        elif node.kind == "document":
            archive.add(b"", path)
        else:
            raise DocumentStorageError("У файла нет сохранённой версии")
    return root + ".zip", archive
