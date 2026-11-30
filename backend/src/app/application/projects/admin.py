from typing import Literal
from uuid import UUID

from app.application.knowledge.montage import OUTPUT_ROLE
from app.application.projects.ports import ProjectUnitOfWorkFactory
from app.domain.project import ProjectNotFound, RevisionConflict
from app.domain.video import EDITING_DIRECTIONS, REEL_EDIT_STYLE, VIDEO_DURATIONS

SalesMode = Literal["unassigned", "saas", "implementation"]


def generated_reels(nodes, videos) -> list[dict]:
    by_id = {str(node.id): node for node in nodes}
    reels = {
        str(video["id"]): {"node_id": video["node_id"], "title": video["title"]}
        for video in videos
        if video["node_id"] in by_id
    }
    indexed_outputs = {
        video.get("output_node") for video in videos if video["node_id"] in by_id
    }
    for node in nodes:
        if str(node.id) in indexed_outputs:
            continue
        parent = by_id.get(str(node.parent_id))
        if node.kind != "video" or not parent:
            continue
        if parent.folder_role == OUTPUT_ROLE:
            label = node.name.removesuffix(".mp4")
        elif node.name == "final.mp4":
            label = parent.name
        else:
            continue
        title, _, suffix = label.rpartition(" · ")
        try:
            key = str(UUID(suffix))
        except ValueError:
            if parent.folder_role != OUTPUT_ROLE:
                continue
            key, title = str(node.id), label
        reels.setdefault(key, {"node_id": str(node.id), "title": title})
    return list(reels.values())


class ClientAdministration:
    def __init__(self, work: ProjectUnitOfWorkFactory):
        self.work = work

    def list(self, query: str, mode: SalesMode | None, offset: int, limit: int):
        with self.work() as work:
            result = work.repository.list_clients(query, mode, offset, limit)
            return {
                **result,
                "durations": VIDEO_DURATIONS,
                "styles": [REEL_EDIT_STYLE],
            }

    def users(self, query: str, offset: int, limit: int):
        with self.work() as work:
            rows = work.repository.admin_users(query, offset, limit + 1)
            return {"items": rows[:limit], "has_more": len(rows) > limit}

    def user_projects(
        self, owner: UUID, offset: int, limit: int, query: str, mode: SalesMode | None
    ):
        with self.work() as work:
            user = work.repository.admin_user(owner)
            if not user:
                raise ProjectNotFound
            projects = work.repository.list_clients(query, mode, offset, limit, owner)
            return {
                **projects,
                "user": user,
                "durations": VIDEO_DURATIONS,
                "styles": [REEL_EDIT_STYLE],
            }

    def project_library(self, owner: UUID, project: UUID):
        with self.work() as work:
            record = work.repository.get_owned(project, owner)
            if not record:
                raise ProjectNotFound
            nodes = work.knowledge.list(project)
            return {
                "name": record.name,
                "nodes": [
                    {
                        "id": n.id,
                        "public_id": n.public_id,
                        "parent_id": n.parent_id,
                        "kind": n.kind,
                        "name": n.name,
                        "folder_role": n.folder_role,
                    }
                    for n in nodes
                ],
                "videos": generated_reels(
                    nodes, work.repository.finished_videos(project)
                ),
            }

    def save(self, project_id: UUID, revision: int, settings: dict):
        if (
            settings["video_duration"] not in VIDEO_DURATIONS
            or settings["video_style"] not in EDITING_DIRECTIONS
        ):
            raise ValueError("Недопустимые настройки ролика")
        with self.work() as work:
            if not work.repository.update_client(
                project_id, revision, {**settings, "video_style": REEL_EDIT_STYLE}
            ):
                raise RevisionConflict
            work.commit()
