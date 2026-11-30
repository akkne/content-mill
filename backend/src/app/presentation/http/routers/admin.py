from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from app.application.projects.admin import ClientAdministration, SalesMode
from app.container import client_administration
from app.domain.knowledge import (
    DocumentStorageError,
    InvalidNodeOperation,
    NodeNotFound,
)
from app.domain.project import ProjectNotFound, RevisionConflict
from app.presentation.http.dependencies import KnowledgeServiceDependency, require_admin
from app.presentation.http.errors import translate

router = APIRouter(prefix="/api/v1/admin", dependencies=[Depends(require_admin)])
Service = Annotated[ClientAdministration, Depends(client_administration)]


class ClientSettings(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    revision: int = Field(ge=1)
    sales_mode: SalesMode
    package_name: str = Field(max_length=160)
    delivery_notes: str = Field(max_length=3000)
    video_style: str = Field(max_length=64)
    video_duration: int


@router.get("/clients")
def clients(
    service: Service,
    q: str = Query("", max_length=160),
    mode: SalesMode | None = None,
    offset: int = Query(0, ge=0, le=2147483647),
    limit: int = Query(20, ge=1, le=100),
):
    return service.list(q.strip(), mode, offset, limit)


@router.put("/clients/{project_id}", status_code=204)
def save(project_id: UUID, data: ClientSettings, service: Service):
    try:
        service.save(project_id, data.revision, data.model_dump(exclude={"revision"}))
    except ValueError as error:
        raise HTTPException(422, detail=str(error)) from error
    except RevisionConflict as error:
        raise HTTPException(
            409, detail="Обновите страницу перед сохранением"
        ) from error


@router.get("/users")
def users(
    service: Service,
    q: str = Query("", max_length=160),
    offset: int = Query(0, ge=0, le=2147483647),
    limit: int = Query(40, ge=1, le=100),
):
    return service.users(q.strip(), offset, limit)


@router.get("/users/{owner}")
def user_projects(
    owner: UUID,
    service: Service,
    q: str = Query("", max_length=160),
    mode: SalesMode | None = None,
    offset: int = Query(0, ge=0, le=2147483647),
    limit: int = Query(40, ge=1, le=100),
):
    return service.user_projects(owner, offset, limit, q.strip(), mode)


library = "/users/{owner}/projects/{project}"


@router.get(library)
def project_library(owner: UUID, project: UUID, service: Service):
    return service.project_library(owner, project)


@router.get(library + "/nodes/{node}")
def file_preview(
    owner: UUID,
    project: UUID,
    node: UUID,
    service: KnowledgeServiceDependency,
    version: int | None = Query(None, ge=1),
):
    try:
        item = service.get_node(project, owner, node)
        versions = service.document_versions(project, owner, node)
        history = [v.version for v in versions]
        if item.kind == "document":
            _, selected, content = service.document_content(
                project, owner, node, version
            )
            return {
                "versions": history,
                "selected": selected.version if selected else None,
                "content": content,
            }
        url, selected = service.download(project, owner, node, version)
        return {"versions": history, "selected": selected.version, "url": url}
    except (
        ProjectNotFound,
        NodeNotFound,
        DocumentStorageError,
        InvalidNodeOperation,
    ) as error:
        raise translate(error) from error
