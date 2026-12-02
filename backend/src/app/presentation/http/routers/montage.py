import json
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Header, HTTPException, Query, Response
from PIL import Image
from pydantic import BaseModel, Field

from app.application.knowledge.montage import style_folders
from app.domain.knowledge import DocumentStorageError, NodeConflict
from app.domain.project import RevisionConflict
from app.domain.subtitles import SubtitleStyle
from app.infrastructure.starter_prompts.templates import load_catalog
from app.infrastructure.video.subtitle_layer import (
    caption_y,
    styled_layer,
    subtitle_masks,
)
from app.presentation.http.dependencies import CurrentUser, KnowledgeServiceDependency
from app.presentation.http.errors import translate
from app.presentation.http.routers.animations import video_response

router = APIRouter(prefix="/api/v1")


def get_template(slug):
    catalog = load_catalog()
    if slug not in catalog.definition["styles"]:
        raise HTTPException(404, "Шаблон монтажа не найден")
    return catalog.template(slug)


@router.get("/montage")
def catalog(user: CurrentUser):
    catalog = load_catalog()
    return [
        {
            "slug": t.slug,
            "title": t.title,
            "english_title": t.english_title,
            "description": t.description,
            "english_description": t.english_description,
            "samples": [
                {"slug": Path(filename).stem, "title": title, "english": english}
                for title, english, filename in t.samples
            ],
            "documents": [
                {"name": e.name, "text": e.content.decode()} for e in t.documents()
            ],
        }
        for slug in catalog.definition["styles"]
        for t in [catalog.template(slug)]
    ]


@router.get("/montage/{slug}/preview")
def preview(
    slug: str,
    user: CurrentUser,
    sample: str | None = None,
    range_: Annotated[str | None, Header(alias="Range")] = None,
):
    template = get_template(slug)
    filename = None
    if sample is not None:
        filename = next(
            (name for _, _, name in template.samples if Path(name).stem == sample), None
        )
        if filename is None:
            raise HTTPException(404, "Пример монтажа не найден")
    return video_response(template.preview(filename), range_)


@router.post("/projects/{project_id}/montage/{slug}")
def install(
    project_id: UUID, slug: str, user: CurrentUser, service: KnowledgeServiceDependency
):
    try:
        folder = service.add_montage(project_id, user.id, get_template(slug))
    except (NodeConflict, DocumentStorageError, RevisionConflict) as exc:
        raise translate(exc) from exc
    return {"id": folder.id, "name": folder.name}


@router.get("/projects/{project_id}/montage")
def installed(project_id: UUID, user: CurrentUser, service: KnowledgeServiceDependency):
    return [
        {
            "id": n.id,
            "public_id": n.public_id,
            "name": n.name,
            "english": n.english_name,
            "slug": n.folder_role.removeprefix("style:"),
        }
        for n in style_folders(service.list_nodes(project_id, user.id))
    ]


@router.get("/subtitles")
def subtitle_catalog(user: CurrentUser):
    return [
        {
            "family": p["family"],
            **SubtitleStyle(preset=p["slug"], accent=p["accent"]).model_dump(),
        }
        for p in json.loads(load_catalog().read("fonts/presets.json"))
    ]


class SubtitlePreview(SubtitleStyle):
    language: Literal["ru", "en"] = "ru"
    masks: bool = False
    panel: Literal["legacy", "sample", "frame"] = "legacy"


def preview_words(language):
    words = (
        "А водителям бесплатно раздавали"
        if language == "ru"
        else "Drivers got it for free"
    ).split()
    return [
        (word, i == (2 if language == "ru" else 4), True)
        for i, word in enumerate(words)
    ]


def preview_geometry(layer_height, panel, style):
    if panel == "frame":
        return (360, 640), round(caption_y(style, layer_height, 1320) / 3)
    height = 260 if panel == "legacy" else 520
    return (1080, height), (height - layer_height) // 2


@lru_cache(maxsize=96)
def preview_masks(style):
    masks = subtitle_masks(preview_words(style.language), style)
    if style.panel == "legacy":
        masks = (masks[1:3] if style.finish == "shadow" else masks[3:5]) + masks[5:]
    (width, height), y = preview_geometry(masks[0].height, style.panel, style)
    strip = Image.new("LA", (width, height * len(masks)), (255, 0))
    alpha = Image.new("L", strip.size)
    for i, mask in enumerate(masks):
        if width != mask.width:
            mask = mask.resize(
                (width, max(1, round(mask.height / 3))), Image.Resampling.LANCZOS
            )
        # Clip each mask within its own panel even at the largest effect sizes.
        tile = Image.new("L", (width, height))
        tile.paste(mask, (0, y))
        alpha.paste(tile, (0, height * i))
    strip.putalpha(alpha)
    output = BytesIO()
    strip.save(output, "PNG")
    return output.getvalue()


@router.get("/subtitles/preview")
def subtitle_preview(user: CurrentUser, style: Annotated[SubtitlePreview, Query()]):
    if style.masks:
        return Response(preview_masks(style), media_type="image/png")
    layer = styled_layer(preview_words(style.language), style)
    size, y = preview_geometry(layer.height, style.panel, style)
    if style.panel == "frame":
        layer = layer.resize(
            (size[0], max(1, round(layer.height / 3))), Image.Resampling.LANCZOS
        )
    image = Image.new("RGB", size, "#101012")
    image.paste(layer, (0, y), layer)
    output = BytesIO()
    image.save(output, "PNG")
    return Response(content=output.getvalue(), media_type="image/png")


@router.get("/projects/{project_id}/subtitles")
def project_subtitles(
    project_id: UUID, user: CurrentUser, service: KnowledgeServiceDependency
):
    return service.subtitle_styles(project_id, user.id)


class SubtitleSelection(BaseModel):
    style: SubtitleStyle
    version: int = Field(ge=1)


@router.put("/projects/{project_id}/montage/{folder}/subtitles")
def select_subtitles(
    project_id: UUID,
    folder: UUID,
    selection: SubtitleSelection,
    user: CurrentUser,
    service: KnowledgeServiceDependency,
):
    try:
        version = service.set_subtitles(
            project_id,
            user.id,
            folder,
            selection.style,
            selection.version,
            load_catalog().font_entries,
        )
    except (NodeConflict, DocumentStorageError, RevisionConflict) as exc:
        raise translate(exc) from exc
    return {"version": version}
