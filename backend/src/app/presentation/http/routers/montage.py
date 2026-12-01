from io import BytesIO
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Response
from fastapi.responses import FileResponse
from PIL import Image
from pydantic import BaseModel, Field

from app.application.knowledge.montage import style_folders
from app.domain.knowledge import DocumentStorageError, NodeConflict
from app.domain.project import RevisionConflict
from app.domain.subtitles import PRESETS, SubtitleStyle
from app.infrastructure.database.repositories.editing_catalog import catalog_entries
from app.infrastructure.editing.subtitle_fonts import font_entries
from app.infrastructure.starter_prompts.templates import TEMPLATES
from app.infrastructure.video.subtitle_layer import styled_layer
from app.presentation.http.dependencies import CurrentUser, KnowledgeServiceDependency
from app.presentation.http.errors import translate

router = APIRouter(prefix="/api/v1")


def get_template(slug):
    if slug not in TEMPLATES:
        raise HTTPException(404, "Шаблон монтажа не найден")
    return TEMPLATES[slug]


@router.get("/montage")
def catalog(user: CurrentUser):
    return [
        {
            "slug": t.slug,
            "title": row["name"],
            "english_title": row["english"],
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
        for row in catalog_entries("montage")
        for t in [get_template(row["slug"])]
    ]


@router.get("/montage/{slug}/preview")
def preview(slug: str, user: CurrentUser, sample: str | None = None):
    template = get_template(slug)
    path = Path(str(template.preview_path()))
    if sample is not None:
        filename = next(
            (name for _, _, name in template.samples if Path(name).stem == sample), None
        )
        if filename is None:
            raise HTTPException(404, "Пример монтажа не найден")
        path = path.parent / (template.slug + "-samples") / filename
    return FileResponse(path, media_type="video/mp4")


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
        for p in PRESETS.values()
    ]


class SubtitlePreview(SubtitleStyle):
    language: Literal["ru", "en"] = "ru"


@router.get("/subtitles/preview")
def subtitle_preview(user: CurrentUser, style: Annotated[SubtitlePreview, Query()]):
    words = (
        (
            "А водителям бесплатно раздавали"
            if style.language == "ru"
            else "Drivers got it for free"
        )
        .upper()
        .split()
    )
    parts = [
        (word, i == (2 if style.language == "ru" else 4), True)
        for i, word in enumerate(words)
    ]
    layer = styled_layer(parts, style)
    image = Image.new("RGB", (1080, 260), "#101012")
    image.paste(layer, (0, (260 - layer.height) // 2), layer)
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
            font_entries,
        )
    except (NodeConflict, DocumentStorageError, RevisionConflict) as exc:
        raise translate(exc) from exc
    return {"version": version}
