from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True)
class ExpenseScope:
    activity: str
    owner: UUID | None
    project: UUID | None
    video: UUID | None


current_expense: ContextVar[ExpenseScope | None] = ContextVar("expense", default=None)


@contextmanager
def expense_scope(activity, *, owner=None, project=None, video=None):
    token = current_expense.set(ExpenseScope(activity, owner, project, video))
    try:
        yield
    finally:
        current_expense.reset(token)
