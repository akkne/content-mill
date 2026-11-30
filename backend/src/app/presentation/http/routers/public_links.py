from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import Field, StringConstraints

from app.application.projects.ports import PublicLinkReader
from app.container import public_link_reader
from app.domain.public_links import ObjectKind
from app.presentation.http.dependencies import CurrentUser, is_admin

router = APIRouter(prefix="/api/v1")
Identifier = Annotated[str, StringConstraints(min_length=1, max_length=36)]
Identifiers = Annotated[list[Identifier], Field(max_length=1000)]


@router.post("/public-links")
def public_links(
    groups: dict[ObjectKind, Identifiers],
    user: CurrentUser,
    resolve: Annotated[PublicLinkReader, Depends(public_link_reader)],
) -> dict:
    return resolve(groups, None if is_admin(user) else user.id)
