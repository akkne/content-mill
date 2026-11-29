from datetime import date
from typing import Protocol
from uuid import UUID


class ExpenseReader(Protocol):
    def report(
        self,
        owner: UUID | None,
        project: UUID | None,
        video: UUID | None,
        start: date | None,
        end: date | None,
        page: int,
    ) -> dict: ...

    def video_totals(self, owner: UUID, project: UUID, video: UUID) -> list[dict]: ...

    def owners(self) -> list[dict]: ...
