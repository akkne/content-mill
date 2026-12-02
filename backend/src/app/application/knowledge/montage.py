"""Project-owned editing templates and their completed reel index."""

from dataclasses import replace
from hashlib import sha256
from uuid import UUID

from app.application.knowledge.seed_documents import append_version, create_entry
from app.application.knowledge.style_library import copy_animation, install_library
from app.application.knowledge.subtitles import install_subtitles
from app.application.videos.output_names import video_output_name
from app.domain.knowledge import ExampleEntry, NodeConflict
from app.domain.project import RevisionConflict

OUTPUT_ROLE = "montage_outputs"
WORKS_ROLE = "montage_works"
WORKS = ExampleEntry(
    "works",
    None,
    "Готовые работы.md",
    "document",
    "# Готовые работы\n".encode(),
    "markdown",
)


def style_folders(nodes):
    return [
        n
        for n in nodes
        if n.kind == "folder" and (n.folder_role or "").startswith("style:")
    ]


def prompt_folder(nodes, style_id):
    return next(
        (
            n
            for n in nodes
            if n.parent_id == style_id
            and n.kind == "folder"
            and (n.folder_role == "montage_prompts" or n.name.casefold() == "промпты")
        ),
        None,
    )


def prompt_documents(nodes, style_id):
    parents = {style_id}
    if folder := prompt_folder(nodes, style_id):
        parents.add(folder.id)
    return [
        n
        for n in nodes
        if n.parent_id in parents
        and n.kind == "document"
        and n.folder_role != WORKS_ROLE
    ]


def loose_style_files(nodes, style_id):
    return [
        n
        for n in nodes
        if n.parent_id == style_id
        and n.kind != "folder"
        and n.folder_role != WORKS_ROLE
        and not (n.kind == "video" and n.name == "Пример.mp4")
    ]


def organize_style(style, nodes, template, repo):
    project = style.project_id
    prompts = prompt_folder(nodes, style.id) or repo.create(
        project,
        style.id,
        "folder",
        "Промпты",
        "montage_prompts",
        english_name="Prompts",
    )
    loose = loose_style_files(nodes, style.id)
    samples = (
        {e.name: sha256(e.content).hexdigest() for e in template.sample_entries()}
        if any(n.kind == "video" for n in loose)
        else {}
    )
    materials = next(
        (
            n
            for n in nodes
            if n.parent_id == style.id
            and n.kind == "folder"
            and n.name.casefold() == "материалы"
        ),
        None,
    )
    for node in loose:
        if node.kind == "video" and node.name in samples:
            versions = repo.versions(node.id)
            if versions and versions[0].sha256 == samples[node.name]:
                if not repo.archive(project, [], node.id, node.revision):
                    raise RevisionConflict
                continue
        target = prompts
        if node.kind != "document":
            if not materials:
                materials = repo.create(
                    project, style.id, "folder", "Материалы", english_name="Materials"
                )
            target = materials
        if any(
            n.parent_id == target.id and n.name.casefold() == node.name.casefold()
            for n in nodes
        ):
            raise NodeConflict
        if not repo.change(project, node.id, node.revision, parent_id=target.id):
            raise RevisionConflict
    return prompts


MATERIALS = "montage_materials"


def install_style_materials(style, nodes, template, repo, store, cleanup):
    by_name = {(n.parent_id, n.name): n for n in nodes}
    root = next(
        (n for n in nodes if n.parent_id == style.id and n.folder_role == MATERIALS),
        None,
    )
    if not root:
        root = repo.create(
            style.project_id,
            style.id,
            "folder",
            "Схемы и материалы",
            MATERIALS,
            english_name="Specifications and materials",
        )
    for path in template.material_paths():
        parent = root
        *directories, name = path.removeprefix("materials/").split("/")
        for part in directories:
            key = parent.id, part
            if key not in by_name:
                by_name[key] = repo.create(style.project_id, parent.id, "folder", part)
            parent = by_name[key]
            if parent.kind != "folder":
                raise NodeConflict
        if (parent.id, name) not in by_name:
            create_entry(
                style.project_id,
                parent.id,
                template.material_entry(path),
                repo,
                store,
                cleanup,
            )


def install_materials(folder, nodes, template, repo, store, cleanup):
    install_style_materials(folder, nodes, template, repo, store, cleanup)
    install_subtitles(folder, nodes, template.font_entries, repo, store, cleanup)
    install_library(folder, nodes, repo, store, cleanup, template)
    nodes = repo.list(folder.project_id)
    for animation in nodes:
        if animation.folder_role == "animation_template":
            copy_animation(folder, animation, nodes, repo, store, cleanup)


def install_template(project, template, repo, store, cleanup):
    nodes = repo.list(project)
    role = "style:" + template.slug
    existing = next((n for n in style_folders(nodes) if n.folder_role == role), None)
    if existing:
        organize_style(existing, nodes, template, repo)
        install_materials(existing, nodes, template, repo, store, cleanup)
        return existing
    children = {(n.parent_id, n.name.casefold()): n for n in nodes}
    root = next((n for n in nodes if n.folder_role == "montage"), None) or children.get(
        (None, "монтаж")
    )
    if root and root.kind != "folder":
        raise NodeConflict
    if not root:
        root = repo.create(project, None, "folder", "Монтаж", "montage")
    title, english = template.title, template.english_title
    if (root.id, title.casefold()) in children:
        raise NodeConflict
    folder = repo.create(
        project,
        root.id,
        "folder",
        title,
        role,
        english_name=english,
    )
    prompts = organize_style(folder, nodes, template, repo)
    legacy = children.get((None, "промпты"))
    moved = set()
    old_stages = {}
    for entry in template.documents():
        stage = (
            children.get((legacy.id, entry.parent.casefold()))
            if legacy and template.slug == "michelin"
            else None
        )
        old = children.get((stage.id, entry.name.casefold())) if stage else None
        if old and old.kind == "document":
            if not repo.change(project, old.id, old.revision, parent_id=prompts.id):
                raise RevisionConflict
            moved.add(old.id)
            old_stages[stage.id] = stage
        else:
            original = template.original(entry)
            node = create_entry(
                project,
                prompts.id,
                replace(entry, content=original or entry.content),
                repo,
                store,
                cleanup,
            )
            if original and original != entry.content:
                append_version(node, entry, 2, repo, store, cleanup)
    for stage in old_stages.values():
        if all(
            n.id in moved for n in nodes if n.parent_id == stage.id
        ) and not repo.archive(project, [], stage.id, stage.revision):
            raise RevisionConflict
    preview = ExampleEntry(
        "preview",
        None,
        "Пример.mp4",
        "video",
        template.preview(),
        "video/mp4",
    )
    create_entry(project, folder.id, preview, repo, store, cleanup)
    repo.create(project, folder.id, "folder", "Готовые работы", OUTPUT_ROLE)
    create_entry(project, folder.id, WORKS, repo, store, cleanup, WORKS_ROLE)
    install_materials(folder, nodes, template, repo, store, cleanup)
    return folder


def record_finished_work(work, video, film, store, cleanup):
    folder_id = video.settings.get("montage_folder_id")
    if not folder_id:
        return
    project = video.project_id
    repo = work.knowledge
    scope = work.agent.scope(project)
    if not scope or not repo.owns_project(project, scope.owner_id):
        raise RevisionConflict
    folder = repo.get(project, UUID(folder_id))
    if not folder:
        return  # The owner archived the style while the reel was rendering.
    nodes = repo.list(project)
    children = [n for n in nodes if n.parent_id == folder.id]
    output = next((n for n in children if n.folder_role == OUTPUT_ROLE), None)
    if not output:
        output = repo.create(
            project, folder.id, "folder", "Готовые работы", OUTPUT_ROLE
        )
    name = video_output_name(
        video.title,
        video.created_at,
        (n.name for n in nodes if n.parent_id == output.id),
        ".mp4",
    )
    media = create_entry(
        project,
        output.id,
        ExampleEntry("final", None, name, "video", film, "video/mp4"),
        repo,
        store,
        cleanup,
    )
    node = next((n for n in children if n.folder_role == WORKS_ROLE), None)
    if not node:
        node = create_entry(project, folder.id, WORKS, repo, store, cleanup, WORKS_ROLE)
    latest = repo.versions(node.id)[0]
    body = store.get(latest.storage_key)
    if sha256(body).hexdigest() != latest.sha256:
        raise ValueError("Повреждён указатель готовых работ")
    video.settings["production"]["montage_output_node"] = str(media.id)
    url = f"/files/{media.public_id}/1"
    title = (
        video.title.replace("\\", "\\\\")
        .replace("[", "\\[")
        .replace("]", "\\]")
        .replace("\n", " ")
    )
    entry = replace(WORKS, content=body.rstrip() + f"\n\n- [{title}]({url})\n".encode())
    append_version(node, entry, latest.version + 1, repo, store, cleanup)
