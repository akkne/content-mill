"""Pin the avatar's office photograph before rendering the reel preview."""

from uuid import UUID

from app.application.knowledge.seed_documents import create_entry
from app.application.videos.output_names import video_output_name
from app.domain.knowledge import GENERATED_PHOTOS, ExampleEntry, NodeNotFound
from app.domain.project import RevisionConflict

LOOK_PROMPT = "Образ персонажа и одежда.md"


def office_folder(nodes, avatar_id):
    return next(
        (
            n
            for n in nodes
            if n.parent_id == avatar_id
            and n.kind == "folder"
            and n.name.casefold() == GENERATED_PHOTOS.casefold()
        ),
        None,
    )


def prepare_photo(work, video):
    """Resolve identity, project instructions and any reusable office plate."""
    project = video.project_id
    settings = video.settings
    original = work.agent.asset(project, UUID(settings["presenter_photo_id"]))
    if not original:
        raise NodeNotFound
    nodes = {n.id: n for n in work.knowledge.list(project)}
    node = nodes.get(original[2].node_id)
    parent = nodes.get(node.parent_id) if node else None
    avatar = parent
    while avatar and avatar.folder_role != "avatar":
        if avatar.folder_role == "consent":
            return {}
        avatar = nodes.get(avatar.parent_id)
    if not avatar:
        cast = settings.get("characters", [])
        if len(cast) != 1:
            return {}
        avatar = nodes.get(UUID(cast[0]["character_id"]))
        if not avatar or avatar.folder_role != "avatar":
            return {}
    folder = office_folder(nodes.values(), avatar.id)
    if folder and parent and parent.id == folder.id:
        return {"photo": str(original[2].id)}

    # Only trust the version pinned from the project's avatar prompt folder.
    prompt = None
    for source in settings.get("sources", []):
        if source["name"] != LOOK_PROMPT or not source.get("node_id"):
            continue
        document = nodes.get(UUID(source["node_id"]))
        stage = nodes.get(document.parent_id) if document else None
        root = nodes.get(stage.parent_id) if stage else None
        if stage and (
            (stage.folder_role or "").startswith("style:")
            or (
                stage.name == "Промпты"
                and root
                and (root.folder_role or "").startswith("style:")
            )
        ):
            prompt = source
            break
        if (
            stage
            and stage.name == "Аватар"
            and root
            and root.name == "Промпты"
            and root.parent_id is None
        ):
            prompt = source
            break
    if "montage_prompts" in settings:
        prompt = next(
            (s for s in settings["montage_prompts"] if s["name"] == LOOK_PROMPT), None
        )
    if not prompt:
        return {}
    key = f"{original[2].sha256}:{prompt['id']}"
    result = {"avatar": str(avatar.id), "key": key, "prompt": prompt["id"]}
    candidates = sorted(
        (
            n
            for n in nodes.values()
            if folder and n.parent_id == folder.id and n.kind == "image"
        ),
        key=lambda n: n.created_at,
        reverse=True,
    )
    for n in candidates:
        metadata = (n.description or "").split()
        if len(metadata) != 3 or metadata[0] not in {
            "office-approved",
            "office-candidate",
        }:
            continue
        status, saved_key, version = metadata
        if not any(str(v.id) == version for v in work.knowledge.versions(n.id)):
            continue
        if saved_key == key and ("photo" not in result or status == "office-approved"):
            result["photo"] = version
            if status == "office-approved":
                break
        if status == "office-approved":
            result.setdefault("room", version)
    return result


def save_photo(work, store, cleanup, video, avatar_id, key, data):
    project = video.project_id
    scope = work.agent.scope(project)
    if not scope or not work.knowledge.owns_project(project, scope.owner_id):
        raise NodeNotFound
    avatar = work.knowledge.get(project, avatar_id)
    if not avatar or avatar.folder_role != "avatar":
        raise NodeNotFound
    nodes = work.knowledge.list(project)
    folder = office_folder(nodes, avatar_id)
    if not folder:
        folder = work.knowledge.create(
            project, avatar_id, "folder", GENERATED_PHOTOS, "photos"
        )
    name = video_output_name(
        f"Кабинет – {video.title}",
        video.created_at,
        (n.name for n in nodes if n.parent_id == folder.id),
        ".png",
    )
    photo = create_entry(
        project,
        folder.id,
        ExampleEntry(name, None, name, "image", data, "image/png"),
        work.knowledge,
        store,
        cleanup,
    )
    version = work.knowledge.versions(photo.id)[0]
    if not work.knowledge.change(
        project,
        photo.id,
        photo.revision,
        description=f"office-candidate {key} {version.id}",
    ):
        raise RevisionConflict
    return version


def approve_photo(work, project, version):
    asset = work.agent.asset(project, UUID(version))
    if not asset:
        raise NodeNotFound
    node = work.knowledge.get(project, asset[2].node_id)
    if not node:
        raise NodeNotFound
    metadata = (node.description or "").split()
    key = (
        metadata[1]
        if len(metadata) == 3 and metadata[0].startswith("office-")
        else "manual"
    )
    description = f"office-approved {key} {version}"
    if node.description != description and not work.knowledge.change(
        project, node.id, node.revision, description=description
    ):
        raise RevisionConflict
