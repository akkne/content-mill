import base64
import re
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Response
from pydantic import BaseModel, Field, field_validator

from app.application.knowledge.animations import AnimationLibrary
from app.application.videos.animation_types import AnimationSource
from app.container import animation_library
from app.infrastructure.database.repositories.editing_catalog import (
    catalog_entries,
    catalog_preview,
)
from app.infrastructure.starter_prompts.templates import load_catalog
from app.presentation.http.dependencies import CurrentUser
from app.presentation.http.schemas.knowledge import NodeInput

router = APIRouter(prefix="/api/v1")
Service = Annotated[AnimationLibrary, Depends(animation_library)]


class GenerateInput(BaseModel):
    prompt: str = Field(min_length=3, max_length=3000)
    reference: UUID | None = None
    preset: str | None = Field(default=None, max_length=80)
    analysis: str | None = Field(default=None, max_length=4000)


class ReferenceInput(BaseModel):
    reference: UUID
    language: Literal["ru", "en"] = "ru"


class SaveInput(AnimationSource):
    english: str | None = Field(default=None, min_length=1, max_length=120)
    name: str = Field(min_length=1, max_length=120)
    identifier: UUID | None = None
    versions: dict[str, str] = Field(default_factory=dict, max_length=2)

    @field_validator("name", "english")
    @classmethod
    def clean(cls, value):
        return NodeInput.clean_name(value) if value is not None else None


class Assignment(BaseModel):
    style: UUID
    enabled: bool


def data_url(video):
    return "data:video/mp4;base64," + base64.b64encode(video).decode()


@router.get("/animations")
def presets(user: CurrentUser):
    return catalog_entries("animation")


@router.get("/effects")
def effects(user: CurrentUser):
    return catalog_entries("effect")


@router.get("/effects/{slug}/preview")
def effect_preview(
    slug: str,
    user: CurrentUser,
    range_: Annotated[str | None, Header(alias="Range")] = None,
):
    return preview_response("effect", slug, range_)


@router.get("/transitions")
def transitions(user: CurrentUser):
    return catalog_entries("transition")


@router.get("/editing/artwork/{section}/{filename}")
def gallery_artwork(
    section: Literal["transitions", "effects"], filename: str, user: CurrentUser
):
    catalog = load_catalog()
    key = f"gallery/{section}/{filename}"
    if key not in catalog.files:
        raise HTTPException(404)
    mime = "image/png" if filename.endswith(".png") else "image/webp"
    return Response(catalog.read(key), media_type=mime)


@router.get("/transitions/photos/{name}")
def transition_photo(name: Literal["rocket", "hubble"], user: CurrentUser):
    return Response(load_catalog().read(f"photos/{name}.jpg"), media_type="image/jpeg")


@router.get("/transitions/{slug}/preview")
def transition_preview(
    slug: str,
    user: CurrentUser,
    range_: Annotated[str | None, Header(alias="Range")] = None,
):
    return preview_response("transition", slug, range_)


@router.get("/animations/{slug}/preview")
def preset_preview(
    slug: str,
    user: CurrentUser,
    range_: Annotated[str | None, Header(alias="Range")] = None,
):
    return preview_response("animation", slug, range_)


def preview_response(kind, slug, range_):
    data = catalog_preview(kind, slug)
    if data is None:
        raise HTTPException(404)
    return video_response(data, range_)


def video_response(data, range_):
    size = len(data)
    headers = {"Accept-Ranges": "bytes"}
    match = re.fullmatch(r"bytes=(\d{0,18})-(\d{0,18})", range_ or "")
    if match and any(match.groups()):
        first, last = match.groups()
        start = int(first) if first else max(0, size - int(last))
        end = min(int(last), size - 1) if first and last else size - 1
        if start > end:
            return Response(
                status_code=416, headers={**headers, "Content-Range": f"bytes */{size}"}
            )
        headers["Content-Range"] = f"bytes {start}-{end}/{size}"
        return Response(
            data[start : end + 1],
            status_code=206,
            media_type="video/mp4",
            headers=headers,
        )
    return Response(data, media_type="video/mp4", headers=headers)


@router.get("/projects/{project}/animations")
def catalog(project: UUID, user: CurrentUser, service: Service):
    return service.catalog(project, user.id)


@router.post("/projects/{project}/animations/analyze")
def analyze(project: UUID, data: ReferenceInput, user: CurrentUser, service: Service):
    return {
        "description": service.analyze(project, user.id, data.reference, data.language)
    }


@router.post("/projects/{project}/animations/generate")
def generate(project: UUID, data: GenerateInput, user: CurrentUser, service: Service):
    source, video = service.generate(
        project, user.id, data.prompt, data.reference, data.preset, data.analysis
    )
    return {**source.model_dump(), "preview": data_url(video)}


@router.post("/projects/{project}/animations/preview")
def preview(project: UUID, data: AnimationSource, user: CurrentUser, service: Service):
    return {"preview": data_url(service.preview(project, user.id, data))}


@router.post("/projects/{project}/animations")
def save(project: UUID, data: SaveInput, user: CurrentUser, service: Service):
    return {
        "id": service.save(
            project,
            user.id,
            data.name,
            data.english,
            data,
            data.identifier,
            data.versions,
        )
    }


@router.get("/projects/{project}/animations/{identifier}")
def detail(project: UUID, identifier: UUID, user: CurrentUser, service: Service):
    return service.detail(project, user.id, identifier)


@router.put("/projects/{project}/animations/{identifier}/style")
def assign(
    project: UUID,
    identifier: UUID,
    data: Assignment,
    user: CurrentUser,
    service: Service,
):
    service.assign(project, user.id, identifier, data.style, data.enabled)
    return {"ok": True}
