"""Portable editing presets inside the selected project style."""

import json
from collections import defaultdict
from hashlib import sha256

from app.application.knowledge.seed_documents import append_version, create_entry
from app.application.videos.animation_types import AnimationSource
from app.domain.knowledge import ExampleEntry, InvalidNodeOperation
from app.domain.project import RevisionConflict

SECTIONS = {
    "animation": ("Анимации", "Animations"),
    "transition": ("Склейки", "Transitions"),
    "effect": ("Эффекты", "Effects"),
}


def section(nodes, style, kind):
    return next(
        (
            n
            for n in nodes
            if n.parent_id == style.id and n.folder_role == "presets:" + kind
        ),
        None,
    )


def preset_files(slug, data, preview):
    yield ExampleEntry(
        slug,
        None,
        slug + ".json",
        "document",
        json.dumps(data, ensure_ascii=False, indent=2).encode(),
        "plain",
    )
    if preview:
        yield ExampleEntry(slug, None, slug + ".mp4", "video", preview, "video/mp4")


def install_library(style, nodes, repo, store, cleanup, template):
    for kind, (name, english) in SECTIONS.items():
        if section(nodes, style, kind):
            continue
        folder = repo.create(
            style.project_id,
            style.id,
            "folder",
            name,
            "presets:" + kind,
            english_name=english,
        )
        assets = template.reference_entries(kind)
        if assets:
            sources = repo.create(
                style.project_id,
                folder.id,
                "folder",
                "Исходники",
                english_name="Sources",
            )
            for entry in assets:
                create_entry(style.project_id, sources.id, entry, repo, store, cleanup)
        for slug, data, preview in template.editing_presets(kind):
            for entry in preset_files(slug, data, preview):
                create_entry(style.project_id, folder.id, entry, repo, store, cleanup)


def includes_animation(style, animation):
    return (
        style.folder_role == "style:focus"
        or str(style.id) in (animation.description or "").split()
    )


def copy_animation(style, animation, nodes, repo, store, cleanup):
    """Update a project animation's portable copy alongside the published samples."""
    folder = section(nodes, style, "animation")
    if not folder:
        return
    slug = str(animation.id)
    copies = {
        n.name: n
        for n in nodes
        if n.parent_id == folder.id and n.name in {slug + ".json", slug + ".mp4"}
    }
    if not includes_animation(style, animation):
        for n in copies.values():
            if not repo.archive(style.project_id, [], n.id, n.revision):
                raise RevisionConflict
        return
    files = {
        n.name: repo.versions(n.id)[0]
        for n in nodes
        if n.parent_id == animation.id
        and n.name in {"animation.py", "params.json", "preview.mp4"}
    }
    source = {
        "slug": slug,
        "name": animation.name,
        "english": animation.english_name,
        "code": store.get(files["animation.py"].storage_key).decode(),
        "config": json.loads(store.get(files["params.json"].storage_key)),
        "versions": {
            key: str(files[key].id) for key in ("animation.py", "params.json")
        },
    }
    preview = files["preview.mp4"]
    old_preview = copies.get(slug + ".mp4")
    changed = (
        not old_preview or repo.versions(old_preview.id)[0].sha256 != preview.sha256
    )
    for entry in preset_files(
        slug, source, store.get(preview.storage_key) if changed else None
    ):
        node = copies.get(entry.name)
        if node:
            latest = repo.versions(node.id)[0]
            if latest.sha256 != sha256(entry.content).hexdigest():
                append_version(node, entry, latest.version + 1, repo, store, cleanup)
        else:
            create_entry(style.project_id, folder.id, entry, repo, store, cleanup)


def library_snapshot(
    repo, store, nodes, style, *, include_animation_code=True, download_urls=False
):
    library = {}
    for kind in SECTIONS:
        folder = section(nodes, style, kind)
        if not folder:
            continue
        items = {}
        for node in nodes:
            if (
                node.parent_id == folder.id
                and node.kind == "document"
                and node.name.endswith(".json")
            ):
                versions = repo.versions(node.id)
                if not versions:
                    continue
                version = versions[0]
                try:
                    data = json.loads(store.get(version.storage_key))
                    if not isinstance(data, dict) or not data.get("name"):
                        raise ValueError("Missing preset name")
                    if kind == "animation":
                        AnimationSource.model_validate(data)
                except ValueError as exc:
                    raise InvalidNodeOperation(
                        f"Проверьте карточку {folder.name}/{node.name}."
                    ) from exc
                if kind != "animation" or not include_animation_code:
                    data = {
                        k: v
                        for k, v in data.items()
                        if k != "code" and not k.endswith("_code")
                    }
                items[node.name[:-5]] = {**data, "document_version": str(version.id)}
        library[kind] = items
    children = defaultdict(list)
    for node in nodes:
        children[node.parent_id].append(node)
    materials = {}
    pending = [(style.id, "")]
    while pending:
        parent, path = pending.pop()
        for node in children[parent]:
            if node.folder_role in {
                "montage_outputs",
                "montage_works",
                "montage_prompts",
                "subtitle_library",
            }:
                continue
            if (
                node.parent_id == style.id
                and node.kind == "folder"
                and node.name.casefold() == "промпты"
            ):
                continue
            name = path + node.name
            if node.kind == "folder":
                pending.append((node.id, name + "/"))
            elif (node.parent_id != style.id or node.kind != "document") and (
                versions := repo.versions(node.id)
            ):
                materials[name] = {
                    "version": str(versions[0].id),
                    "format": versions[0].format,
                }
                if download_urls:
                    materials[name].update(
                        sha256=versions[0].sha256,
                        url=store.download_url(versions[0].storage_key),
                    )
    library["files"] = materials
    return library
