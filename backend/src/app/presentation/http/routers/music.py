from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.application.knowledge.music import MusicLibrary
from app.container import music_library
from app.presentation.http.dependencies import CurrentUser

router = APIRouter(prefix="/api/v1/music")
Library = Annotated[MusicLibrary, Depends(music_library)]


class TrackStart(BaseModel):
    start_ms: int = Field(ge=0)
    revision: int = Field(ge=1)


@router.post("/workspace")
def workspace(user: CurrentUser, library: Library):
    return library.workspace(user.id)


@router.put("/{track}/start", status_code=204)
def set_start(track: UUID, payload: TrackStart, user: CurrentUser, library: Library):
    library.set_start(user.id, track, payload.start_ms, payload.revision)
