from copy import deepcopy
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.domain.public_links import public_id
from app.domain.video import Video, VideoSource
from app.domain.voice import VoiceDelivery
from app.infrastructure.database.models import (
    AvatarWorkspaceModel,
    DocumentVersionModel,
    KnowledgeNodeModel,
    LibraryVoiceModel,
    PresenterJobModel,
    ProjectModel,
    VideoModel,
)


def as_video(row: VideoModel) -> Video:
    return Video(
        row.id,
        row.project_id,
        row.title,
        row.status,
        deepcopy(row.settings),
        row.script,
        row.caption,
        row.journal,
        row.created_at,
        row.ready_at,
        row.generation_started_at,
        row.generation_finished_at,
        public_id("video", row.public_number),
    )


def video_values(video: Video) -> dict:
    return {key: value for key, value in vars(video).items() if key != "public_id"}


class VideoRepository:
    def __init__(self, session: Session):
        self.session = session

    def reserve_presenter(self, project, key, video_id, receipt, retry):
        model = PresenterJobModel
        inserted = self.session.scalar(
            insert(model)
            .values(
                project_id=project,
                cache_key=key,
                owner_video=video_id,
                status="submitting",
                receipt=receipt,
            )
            .on_conflict_do_nothing(index_elements=[model.project_id, model.cache_key])
            .returning(model.cache_key)
        )
        row = self.session.get(model, (project, key), with_for_update=True)
        if (
            not inserted
            and retry
            and (
                row.status == "failed"
                or (
                    row.status == "submitting"
                    and datetime.now(UTC)
                    - datetime.fromisoformat(row.receipt["submitted_at"])
                    >= timedelta(minutes=3)
                )
            )
            and row.receipt.get("retry") != retry
        ):
            row.receipt = {
                **receipt,
                "retry": retry,
                "previous_attempts": [
                    *row.receipt.get("previous_attempts", []),
                    {k: v for k, v in row.receipt.items() if k != "previous_attempts"},
                ],
            }
            row.status = "submitting"
            row.owner_video = video_id
            inserted = True
        return bool(inserted), row.status, dict(row.receipt), row.owner_video

    def update_presenter(self, project, key, attempt, status, details):
        row = self.session.get(PresenterJobModel, (project, key), with_for_update=True)
        if row.receipt["attempt"] != attempt or row.status == "ready":
            return
        row.status = status
        row.receipt = {**row.receipt, **details}

    def avatar_library(self, project: UUID) -> UUID | None:
        return self.session.scalar(
            select(AvatarWorkspaceModel.project_id)
            .join(ProjectModel, ProjectModel.owner_id == AvatarWorkspaceModel.owner_id)
            .where(ProjectModel.id == project)
        )

    def voice_deliveries(self, project: UUID) -> dict[UUID, VoiceDelivery]:
        node, card = KnowledgeNodeModel, LibraryVoiceModel
        rows = self.session.execute(
            select(node.id, card.voice_speed, card.voice_style)
            .join(card, card.id == node.library_voice_id)
            .where(node.project_id == project, node.archived_at.is_(None))
        )
        return {node_id: VoiceDelivery(speed, style) for node_id, speed, style in rows}

    def voices(self, project: UUID) -> dict[str, str]:
        rows = self.session.execute(
            select(KnowledgeNodeModel.library_voice_id, KnowledgeNodeModel.name)
            .where(
                KnowledgeNodeModel.project_id == project,
                KnowledgeNodeModel.archived_at.is_(None),
                KnowledgeNodeModel.library_voice_id.is_not(None),
                KnowledgeNodeModel.elevenlabs_voice_id.is_not(None),
            )
            .order_by(KnowledgeNodeModel.name)
        )
        return {str(key): name for key, name in rows}

    def finish_due(self, project: UUID) -> None:
        self.session.execute(
            update(VideoModel)
            .where(
                VideoModel.project_id == project,
                VideoModel.status == "generating",
                VideoModel.ready_at <= datetime.now(UTC),
                ~VideoModel.settings.has_key("production"),
            )
            .values(status="ready", ready_at=None)
        )

    def active_claim(self, video: UUID, claim: str) -> bool:
        return (
            self.session.scalar(
                select(VideoModel.settings["production"]["claim"].astext).where(
                    VideoModel.id == video
                )
            )
            == claim
        )

    def next_production(self, now: datetime) -> Video | None:
        row = self.session.scalar(
            select(VideoModel)
            .where(
                VideoModel.status == "generating",
                VideoModel.settings.has_key("production"),
                VideoModel.ready_at <= now,
            )
            .order_by(VideoModel.ready_at, VideoModel.id)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        return as_video(row) if row else None

    def list_videos(self, project: UUID, status: str, query: str) -> list[Video]:
        stmt = select(VideoModel).where(VideoModel.project_id == project)
        if status != "all":
            stmt = stmt.where(VideoModel.status == status)
        if query:
            stmt = stmt.where(
                func.lower(VideoModel.title).contains(query.lower(), autoescape=True)
            )
        return [
            as_video(row)
            for row in self.session.scalars(
                stmt.order_by(VideoModel.created_at.desc(), VideoModel.id)
            )
        ]

    def get(self, project: UUID, video: UUID, lock: bool) -> Video | None:
        stmt = select(VideoModel).where(
            VideoModel.project_id == project, VideoModel.id == video
        )
        row = self.session.scalar(stmt.with_for_update() if lock else stmt)
        return as_video(row) if row else None

    def insert(self, video: Video) -> bool:
        number = self.session.scalar(
            insert(VideoModel)
            .values(**video_values(video))
            .on_conflict_do_nothing(index_elements=[VideoModel.id])
            .returning(VideoModel.public_number)
        )
        if number is None:
            return False
        video.public_id = public_id("video", number)
        return True

    def save(self, video: Video) -> None:
        row = self.session.merge(VideoModel(**video_values(video)))
        self.session.flush()
        video.public_id = public_id("video", row.public_number)

    def delete(self, video: Video) -> None:
        self.session.delete(self.session.get(VideoModel, video.id))

    def sources(
        self, project: UUID, ids: list[UUID] | None = None
    ) -> list[VideoSource]:
        node, version = KnowledgeNodeModel, DocumentVersionModel
        columns = [version.id, node.name, version.version, node.id, version.format]
        stmt = (
            select(*columns)
            .join_from(version, node, version.node_id == node.id)
            .where(node.project_id == project, node.archived_at.is_(None))
        )
        if ids is not None:
            stmt = stmt.where(version.id.in_(ids))
        return [
            VideoSource(*row)
            for row in self.session.execute(
                stmt.order_by(node.name, node.id, version.version.desc())
            )
        ]
