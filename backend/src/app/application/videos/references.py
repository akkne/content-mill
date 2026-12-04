"""Visual evidence used to direct scenes and animated inserts after script approval."""

from typing import Annotated, Protocol

from pydantic import BaseModel, StringConstraints

from app.application.agents.ports import PreviewRenderer
from app.domain.video_references import visual_references


class ReferencePreview(PreviewRenderer, Protocol):
    def motion_strip(self, data: bytes) -> tuple[list[int], bytes]: ...

    def reference_frames(self, data: bytes, mime: str) -> list[tuple[int, bytes]]: ...


Note = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=600)
]


class ReferenceNotes(BaseModel):
    appearance: Note
    observed_motion: Note | None
    script_application: Note


def planning_stage(settings: dict) -> str:
    if settings.get("montage_slug") == "product-ugc":
        return "ugc_plan"
    if settings.get("edit_profile") == "edit":
        return "reference_plan"
    if visual_references(settings):
        return "reference_analysis"
    return after_references(settings)


def after_references(settings: dict) -> str:
    if settings.get("edit_profile"):
        return "reference_plan"
    return "reel_plan" if settings.get("speaker_source_id") else "storyboard"
