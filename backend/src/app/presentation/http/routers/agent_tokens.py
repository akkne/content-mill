from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response

from app.application.agents.files import AgentFiles
from app.container import agent_files
from app.presentation.http.dependencies import require_admin

router = APIRouter(
    prefix="/api/v1/projects/{project_id}/mcp-token",
    dependencies=[Depends(require_admin)],
)
Service = Annotated[AgentFiles, Depends(agent_files)]


@router.post("", status_code=201)
def issue(
    project_id: UUID,
    service: Service,
    response: Response,
    ttl_hours: Annotated[int, Query(ge=1, le=720)] = 1,
) -> dict:
    response.headers["Cache-Control"] = "no-store"
    return service.issue(project_id, ttl_hours)


@router.delete("", status_code=204)
def revoke(project_id: UUID, service: Service) -> None:
    service.revoke(project_id)
