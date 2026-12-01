from datetime import datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    LargeBinary,
    Numeric,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class PublicObject:
    public_number: Mapped[int] = mapped_column(
        BigInteger, Identity(always=True, maxvalue=9_999_999_999), unique=True
    )


class UserModel(PublicObject, Base):
    __tablename__ = "users"

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid4
    )
    email: Mapped[str] = mapped_column(String(254), unique=True)
    display_name: Mapped[str] = mapped_column(Text)
    password_hash: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class OwnerSetupModel(Base):
    __tablename__ = "owner_setup_links"

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    token_hash: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class RefreshSessionModel(Base):
    __tablename__ = "auth_sessions"
    __table_args__ = (Index("auth_sessions_family_idx", "family_id"),)

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid4
    )
    user_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("users.id"))
    family_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True))
    verified_email: Mapped[str | None] = mapped_column(String(254))
    refresh_hash: Mapped[str] = mapped_column(Text, unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rotated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class AccessTokenModel(Base):
    __tablename__ = "access_tokens"

    token_hash: Mapped[str] = mapped_column(Text, primary_key=True)
    session_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("auth_sessions.id")
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class LoginAttemptModel(Base):
    __tablename__ = "login_attempts"
    __table_args__ = (Index("login_attempts_key_idx", "attempt_key", "attempted_at"),)

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid4
    )
    attempt_key: Mapped[str] = mapped_column(Text)
    attempted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class ProjectModel(PublicObject, Base):
    __tablename__ = "projects"
    __table_args__ = (
        Index("projects_owner_created_idx", "owner_id", "created_at", "id"),
    )

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid4
    )
    owner_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id")
    )
    name: Mapped[str] = mapped_column(String(160))
    revision: Mapped[int] = mapped_column(default=1)
    sales_mode: Mapped[str] = mapped_column(String(20), server_default="unassigned")
    package_name: Mapped[str] = mapped_column(String(160), server_default="")
    delivery_notes: Mapped[str] = mapped_column(Text, server_default="")
    video_duration: Mapped[int] = mapped_column(server_default="30")
    video_style: Mapped[str] = mapped_column(String(64), server_default="По сценарию")
    admin_revision: Mapped[int] = mapped_column(server_default="1")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class ProjectContextModel(Base):
    __tablename__ = "project_contexts"

    project_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("projects.id"), primary_key=True
    )
    revision: Mapped[int] = mapped_column(default=1)
    description: Mapped[str] = mapped_column(Text, default="")
    audiences: Mapped[list] = mapped_column(JSONB, default=list)
    products: Mapped[list] = mapped_column(JSONB, default=list)
    facts: Mapped[list] = mapped_column(JSONB, default=list)
    tone_of_voice: Mapped[str] = mapped_column(Text, default="")
    forbidden_terms: Mapped[list] = mapped_column(JSONB, default=list)
    source_version_ids: Mapped[list] = mapped_column(JSONB, default=list)


class LibraryVoiceModel(Base):
    __tablename__ = "library_voices"

    voice_speed: Mapped[float] = mapped_column(server_default="1.1")
    voice_style: Mapped[float] = mapped_column(server_default="0.4")
    lumean_template_id: Mapped[UUID | None] = mapped_column()

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    owner_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(160))
    description: Mapped[str | None] = mapped_column(Text)
    elevenlabs_voice_id: Mapped[str | None] = mapped_column(String(160))
    voice_gender: Mapped[str | None] = mapped_column(String(16))
    catalog_languages: Mapped[list[str] | None] = mapped_column(JSONB)
    voice_language: Mapped[str | None] = mapped_column(String(80))
    voice_model: Mapped[str | None] = mapped_column(String(160))
    voice_preview_url: Mapped[str | None] = mapped_column(Text)


class EditingCatalogModel(Base):
    __tablename__ = "editing_catalog"

    kind: Mapped[str] = mapped_column(String(16), primary_key=True)
    slug: Mapped[str] = mapped_column(String(80), primary_key=True)
    name: Mapped[str] = mapped_column(String(160))
    english: Mapped[str] = mapped_column(String(160))
    source: Mapped[dict | None] = mapped_column(JSONB)
    preview: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)


class KnowledgeNodeModel(PublicObject, Base):
    music_duration_ms: Mapped[int | None]
    music_start_ms: Mapped[int | None]
    english_name: Mapped[str | None] = mapped_column(String(160))

    __tablename__ = "knowledge_nodes"
    __table_args__ = (
        Index("knowledge_nodes_project_parent_idx", "project_id", "parent_id"),
    )

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid4
    )
    project_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("projects.id")
    )
    parent_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("knowledge_nodes.id")
    )
    kind: Mapped[str] = mapped_column(String(16))
    name: Mapped[str] = mapped_column(String(160))
    revision: Mapped[int] = mapped_column(default=1)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    library_avatar_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("knowledge_nodes.id", name="knowledge_library_avatar_fk"), index=True
    )
    library_voice_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("library_voices.id", name="knowledge_library_voice_fk"), index=True
    )
    folder_role: Mapped[str | None] = mapped_column(String(32))
    description: Mapped[str | None] = mapped_column(Text)
    elevenlabs_voice_id: Mapped[str | None] = mapped_column(String(160))
    linked_voice_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("knowledge_nodes.id", name="knowledge_nodes_linked_voice_fk")
    )
    voice_gender: Mapped[str | None] = mapped_column(String(16))
    catalog_languages: Mapped[list[str] | None] = mapped_column(JSONB)
    voice_preview_url: Mapped[str | None] = mapped_column(Text)
    voice_language: Mapped[str | None] = mapped_column(String(80))
    voice_model: Mapped[str | None] = mapped_column(String(160))


class DocumentVersionModel(Base):
    __tablename__ = "document_versions"
    __table_args__ = (
        Index("document_versions_node_version_idx", "node_id", "version", unique=True),
    )

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid4
    )
    node_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("knowledge_nodes.id")
    )
    version: Mapped[int] = mapped_column()
    format: Mapped[str] = mapped_column(String(16))
    size_bytes: Mapped[int] = mapped_column()
    sha256: Mapped[str] = mapped_column(String(64))
    storage_key: Mapped[str] = mapped_column(Text, unique=True)
    search_text: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class MediaUploadModel(Base):
    __tablename__ = "media_uploads"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE")
    )
    parent_id: Mapped[UUID | None]
    node_id: Mapped[UUID | None]
    revision: Mapped[int | None]
    name: Mapped[str] = mapped_column(String(160))
    mime_type: Mapped[str] = mapped_column(String(64))
    size_bytes: Mapped[int]
    sha256: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    completed_version: Mapped[int | None]


class VideoModel(PublicObject, Base):
    __tablename__ = "videos"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String(180))
    status: Mapped[str] = mapped_column(String(16))
    settings: Mapped[dict] = mapped_column(JSONB)
    script: Mapped[str] = mapped_column(Text)
    caption: Mapped[str] = mapped_column(Text)
    journal: Mapped[list[str]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    ready_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    generation_started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    generation_finished_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )


class ExpenseModel(Base):
    __tablename__ = "expenses"
    __table_args__ = (
        Index("expenses_owner_date_idx", "owner_id", "occurred_at"),
        Index("expenses_project_date_idx", "project_id", "occurred_at"),
        Index("expenses_video_idx", "video_id"),
        Index("expenses_order_idx", "owner_id", "provider", "order_id", unique=True),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    owner_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # Preserve attribution after removing a project or a video; a draft may be
    # billed before the enclosing creation transaction commits.
    project_id: Mapped[UUID | None]
    video_id: Mapped[UUID | None]
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    activity: Mapped[str] = mapped_column(String(64))
    provider: Mapped[str] = mapped_column(String(32))
    model: Mapped[str] = mapped_column(String(160))
    receipt_due_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), index=True
    )
    order_id: Mapped[str | None] = mapped_column(String(255))
    usage: Mapped[dict] = mapped_column(JSONB)
    basis: Mapped[str] = mapped_column(String(16))
    amount: Mapped[Decimal | None] = mapped_column(Numeric(28, 12))
    currency: Mapped[str | None] = mapped_column(String(3))


class ProjectAgentTokenModel(Base):
    __tablename__ = "project_agent_tokens"

    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True
    )
    owner_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class SpeechJobModel(Base):
    __tablename__ = "speech_jobs"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    voice_id: Mapped[UUID] = mapped_column(
        ForeignKey("library_voices.id", ondelete="CASCADE"), index=True
    )
    text_hash: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(16))
    order_id: Mapped[UUID | None] = mapped_column(unique=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class ScriptJobModel(Base):
    __tablename__ = "script_jobs"
    __table_args__ = (
        Index("script_jobs_due_idx", "status", "run_at"),
        Index("script_jobs_project_idx", "project_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE")
    )
    owner_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    brief: Mapped[str] = mapped_column(Text)
    model: Mapped[str] = mapped_column(String(80))
    status: Mapped[str] = mapped_column(String(16))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    run_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    result: Mapped[str | None] = mapped_column(Text)


class AvatarWorkspaceModel(Base):
    __tablename__ = "avatar_workspaces"

    owner_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), primary_key=True)
    project_id: Mapped[UUID] = mapped_column(ForeignKey("projects.id"), unique=True)


class PresenterJobModel(Base):
    __tablename__ = "presenter_jobs"
    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True
    )
    cache_key: Mapped[str] = mapped_column(String(64), primary_key=True)
    owner_video: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True))
    status: Mapped[str] = mapped_column(String(20))
    receipt: Mapped[dict] = mapped_column(JSONB)
