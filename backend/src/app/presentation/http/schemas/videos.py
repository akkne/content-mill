from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.domain.music import DEFAULT_MUSIC_VOLUME
from app.domain.video import DEFAULT_EDITING_STYLE


class CastRow(BaseModel):
    character_id: UUID
    voice_id: UUID | None = None


class MusicSelection(BaseModel):
    track_id: UUID
    version_id: UUID
    start_ms: int | None = Field(default=None, ge=0)
    volume: float = Field(default=DEFAULT_MUSIC_VOLUME, ge=0, le=1, allow_inf_nan=False)


class VideoInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    title: str = Field(min_length=1, max_length=180)
    brief: str = Field(default="", max_length=2000)
    product_ids: list[UUID] = Field(default_factory=list, max_length=100)
    product: str = Field(default="", max_length=200)
    platform: str = "Instagram Reels"
    method: str = "Проблема → решение"
    reel_format: str | None = Field(default=None, max_length=80)
    montage_folder_id: UUID | None = None
    edit_profile: Literal["edit", "numbers", "story"] | None = None
    presenter_photo_id: UUID | None = None
    outro_template: str | None = Field(default=None, max_length=80)
    motion_template: str | None = Field(default=None, max_length=80)
    motion_layout: Literal["panel", "split", "intro"] = "panel"
    editing_style: str = DEFAULT_EDITING_STYLE
    duration: int = 30
    voice: str = Field(default="Без озвучки", max_length=160)
    language: str = "Русский"
    characters: list[CastRow] = Field(default_factory=list, max_length=32)
    sources: list[UUID] = Field(default_factory=list, max_length=100)
    speaker_source_id: UUID | None = None
    product_photo_id: UUID | None = None
    music: MusicSelection | None = None
    narrator_id: UUID | None = None
    heygen_lipsync: bool = False
    assemble: bool = False
    creation_id: UUID | None = None


class VideoAction(BaseModel):
    action: Literal[
        "assemble",
        "stop",
        "duplicate",
        "delete",
        "script",
        "caption",
        "publish",
        "schedule",
        "replace_photo",
    ]
    value: str = Field(default="", max_length=6000)
