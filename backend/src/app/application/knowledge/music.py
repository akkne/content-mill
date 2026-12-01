from uuid import UUID

from app.application.avatars.library import ensure_library_folder, personal_workspace
from app.application.projects.ports import ProjectUnitOfWorkFactory
from app.domain.knowledge import NodeNotFound
from app.domain.music import DEFAULT_MUSIC_VOLUME, check_start
from app.domain.project import RevisionConflict
from app.domain.video import InvalidVideo


def music_track(work, project, identifier):
    if project:
        node = work.knowledge.get(project, identifier)
        if node and node.music_duration_ms and node.parent_id:
            root = work.knowledge.get(project, node.parent_id)
            if root and root.folder_role == "music":
                return node
    raise NodeNotFound


class MusicLibrary:
    def __init__(self, work: ProjectUnitOfWorkFactory):
        self.work = work

    def workspace(self, owner: UUID) -> dict:
        with self.work() as work:
            project = personal_workspace(work, owner)
            nodes = work.knowledge.list(project)
            root = ensure_library_folder(
                work.knowledge, project, nodes, "Музыка", "music"
            )
            tracks = [
                {
                    "id": node.id,
                    "code": node.public_id,
                    "name": node.name,
                    "revision": node.revision,
                    "duration_ms": node.music_duration_ms,
                    "start_ms": node.music_start_ms or 0,
                    "version": version.version,
                    "version_id": version.id,
                }
                for node, version in work.knowledge.music_tracks(project, root.id)
            ]
            work.commit()
            return {
                "project": project,
                "folder": root.id,
                "tracks": tracks,
                "default_volume": DEFAULT_MUSIC_VOLUME,
            }

    def set_start(
        self, owner: UUID, identifier: UUID, start: int, revision: int
    ) -> None:
        with self.work() as work:
            project = personal_workspace(work, owner)
            node = music_track(work, project, identifier)
            check_start(start, node.music_duration_ms)
            if not work.knowledge.change(
                project, identifier, revision, music_start_ms=start
            ):
                raise RevisionConflict
            work.commit()


def pin_music(work, project, settings):
    selection = settings.pop("music", None)
    if not selection:
        return
    try:
        node = music_track(
            work, work.videos.avatar_library(project), selection["track_id"]
        )
    except NodeNotFound as error:
        raise InvalidVideo("Выберите трек из личной библиотеки.") from error
    version = work.knowledge.versions(node.id)[0]
    if version.id != selection["version_id"] or version.format != "audio/mpeg":
        raise InvalidVideo("Трек изменился. Выберите его снова.")
    start = (
        selection["start_ms"]
        if selection["start_ms"] is not None
        else node.music_start_ms or 0
    )
    check_start(start, node.music_duration_ms)
    settings["music"] = {
        "track_id": str(node.id),
        "version_id": str(version.id),
        "name": node.name,
        "storage_key": version.storage_key,
        "start_ms": start,
        "volume": selection["volume"],
    }
