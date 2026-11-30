from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from app.application.knowledge.montage import style_folders
from app.domain.knowledge import DocumentStorageError, NodeConflict
from app.domain.project import RevisionConflict
from app.infrastructure.database.repositories.editing_catalog import catalog_entries
from app.infrastructure.starter_prompts.templates import TEMPLATES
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
