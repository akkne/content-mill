"""Versioned font files and active subtitle style in one montage folder."""

from pydantic import ValidationError

from app.application.knowledge.seed_documents import append_version, create_entry
from app.domain.knowledge import ExampleEntry, InvalidNodeOperation, NodeConflict
from app.domain.project import RevisionConflict
from app.domain.subtitles import PRESETS, REFERENCE_ITALIC, SubtitleStyle

ROLE = "subtitle_library"
CONFIG = "style.json"


def library_folder(nodes, style_id):
    return next(
        (n for n in nodes if n.parent_id == style_id and n.folder_role == ROLE), None
    )


def config_entry(style):
    return ExampleEntry(
        "config",
        None,
        CONFIG,
        "document",
        style.model_dump_json(indent=2).encode(),
        "plain",
    )


def sync_fonts(repo, store, nodes, folder, style, font_entries, cleanup):
    required = {*style.font_names(), "licenses.txt"}
    packaged_fonts = {p["font"] for p in PRESETS.values()} | {REFERENCE_ITALIC}
    present = set()
    for node in nodes:
        if node.parent_id != folder.id or node.kind != "file":
            continue
        present.add(node.name)
        if node.name in packaged_fonts - required and not repo.archive(
            folder.project_id, [], node.id, node.revision
        ):
            raise RevisionConflict
    for entry in font_entries(required - present):
        create_entry(folder.project_id, folder.id, entry, repo, store, cleanup)


def install_subtitles(style, nodes, font_entries, repo, store, cleanup):
    folder = library_folder(nodes, style.id)
    if folder:
        _, _, selected = current_config(repo, store, nodes, folder)
        sync_fonts(repo, store, nodes, folder, selected, font_entries, cleanup)
        return folder
    if any(n.parent_id == style.id and n.name.casefold() == "субтитры" for n in nodes):
        raise NodeConflict
    project = style.project_id
    folder = repo.create(
        project, style.id, "folder", "Субтитры", ROLE, english_name="Subtitles"
    )
    sync_fonts(repo, store, nodes, folder, SubtitleStyle(), font_entries, cleanup)
    create_entry(
        project, folder.id, config_entry(SubtitleStyle()), repo, store, cleanup
    )
    return folder


def current_config(repo, store, nodes, folder):
    config = next(
        (
            n
            for n in nodes
            if n.parent_id == folder.id and n.name == CONFIG and n.kind == "document"
        ),
        None,
    )
    if not config or not (versions := repo.versions(config.id)):
        raise InvalidNodeOperation("В папке субтитров нужен файл style.json.")
    try:
        style = SubtitleStyle.model_validate_json(store.get(versions[0].storage_key))
    except ValidationError as exc:
        raise InvalidNodeOperation(
            "Проверьте параметры субтитров в style.json."
        ) from exc
    return config, versions[0], style


def selected_files(repo, nodes, folder, style):
    by_name = {
        n.name: n for n in nodes if n.parent_id == folder.id and n.kind == "file"
    }
    result = {}
    for name in (*style.font_names(), "licenses.txt"):
        node = by_name.get(name)
        versions = repo.versions(node.id) if node else []
        if not versions or versions[0].format != (
            "text/plain" if name == "licenses.txt" else "font/ttf"
        ):
            raise InvalidNodeOperation(f"В папке субтитров нужен файл {name}.")
        result[name] = versions[0]
    return result


def subtitle_snapshot(repo, store, nodes, style_id):
    folder = library_folder(nodes, style_id)
    if not folder:
        return None
    _, version, style = current_config(repo, store, nodes, folder)
    return {
        "style": style.model_dump(),
        "version": str(version.id),
        "files": {
            n: str(v.id) for n, v in selected_files(repo, nodes, folder, style).items()
        },
    }


def save_style(repo, store, nodes, folder, style, expected, font_entries, cleanup):
    node, version, current = current_config(repo, store, nodes, folder)
    if version.version != expected:
        raise RevisionConflict
    sync_fonts(repo, store, nodes, folder, style, font_entries, cleanup)
    if current != style:
        append_version(
            node, config_entry(style), version.version + 1, repo, store, cleanup
        )
        return version.version + 1
    return version.version
