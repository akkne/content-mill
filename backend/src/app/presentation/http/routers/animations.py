import base64
from pathlib import Path
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, field_validator

from app.application.knowledge.animations import AnimationLibrary
from app.application.videos.animation_types import AnimationSource
from app.container import animation_library
from app.infrastructure.animations.presets import SPECS, preset_source
from app.presentation.http.dependencies import CurrentUser
from app.presentation.http.schemas.knowledge import NodeInput

router = APIRouter(prefix="/api/v1")
Service = Annotated[AnimationLibrary, Depends(animation_library)]


class GenerateInput(BaseModel):
    prompt: str = Field(min_length=3, max_length=3000)
    reference: UUID | None = None


class SaveInput(AnimationSource):
    name: str = Field(min_length=1, max_length=120)
    identifier: UUID | None = None
    versions: dict[str, str] = Field(default_factory=dict, max_length=2)

    @field_validator("name")
    @classmethod
    def clean(cls, value):
        return NodeInput.clean_name(value)


class Assignment(BaseModel):
    style: UUID
    enabled: bool


def data_url(video):
    return "data:video/mp4;base64," + base64.b64encode(video).decode()


@router.get("/animations")
def presets(user: CurrentUser):
    return [
        {"slug": k, "name": s[0], "english": s[1], **preset_source(k).model_dump()}
        for k, s in SPECS.items()
    ]


@router.get("/animations/{slug}/preview")
def preset_preview(slug: str, user: CurrentUser):
    if slug not in SPECS:
        raise HTTPException(404)
    from app.infrastructure.animations import presets

    return FileResponse(
        Path(presets.__file__).with_name("samples") / (slug + ".mp4"),
        media_type="video/mp4",
    )


@router.get("/projects/{project}/animations")
def catalog(project: UUID, user: CurrentUser, service: Service):
    return service.catalog(project, user.id)


@router.post("/projects/{project}/animations/generate")
def generate(project: UUID, data: GenerateInput, user: CurrentUser, service: Service):
    source, video = service.generate(project, user.id, data.prompt, data.reference)
    return {**source.model_dump(), "preview": data_url(video)}


@router.post("/projects/{project}/animations/preview")
def preview(project: UUID, data: AnimationSource, user: CurrentUser, service: Service):
    return {"preview": data_url(service.preview(project, user.id, data))}


@router.post("/projects/{project}/animations")
def save(project: UUID, data: SaveInput, user: CurrentUser, service: Service):
    return {
        "id": service.save(
            project, user.id, data.name, data, data.identifier, data.versions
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
