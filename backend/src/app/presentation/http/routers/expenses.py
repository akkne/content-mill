from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query

from app.application.expenses.reports import ExpenseReader
from app.container import expense_reports
from app.presentation.http.dependencies import CurrentUser, require_admin

router = APIRouter(prefix="/api/v1")
Reports = Annotated[ExpenseReader, Depends(expense_reports)]


class Filters:
    def __init__(
        self,
        project: UUID | None = None,
        video: UUID | None = None,
        start: date | None = None,
        end: date | None = None,
        page: int = Query(1, ge=1, le=1_000_000),
    ):
        if end == date.max or (start and end and start > end):
            raise HTTPException(422, "Invalid date range")
        self.args = project, video, start, end, page


@router.get("/expenses")
def personal(
    user: CurrentUser, reports: Reports, filters: Annotated[Filters, Depends()]
):
    return reports.report(user.id, *filters.args)


@router.get("/admin/expenses", dependencies=[Depends(require_admin)])
def administration(
    reports: Reports, filters: Annotated[Filters, Depends()], owner: UUID | None = None
):
    return {**reports.report(owner, *filters.args), "owners": reports.owners()}
