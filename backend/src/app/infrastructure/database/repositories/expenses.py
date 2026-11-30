from collections.abc import Callable
from datetime import UTC, date, datetime, time, timedelta
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5
from zoneinfo import ZoneInfo

from sqlalchemy import Date, Numeric, case, cast, func, literal, select, update
from sqlalchemy.dialects.postgresql import JSONB, insert

from app.application.expenses.scope import ExpenseScope, current_expense
from app.infrastructure.database.models import ExpenseModel as Expense
from app.infrastructure.database.models import ProjectModel, UserModel, VideoModel
from app.infrastructure.database.session import session_factory

REPORT_ZONE = ZoneInfo("Europe/Moscow")


def scope_owner(session, scope: ExpenseScope):
    return (
        scope.owner
        or session.execute(
            select(ProjectModel.owner_id).where(ProjectModel.id == scope.project)
        ).scalar_one()
    )


def begin_expense(provider, model, *, usage=None, request=None):
    scope = current_expense.get()
    if scope is None:
        return None
    with session_factory().begin() as session:
        owner = scope_owner(session, scope)
        key = (
            uuid5(NAMESPACE_URL, f"{owner}/{provider}/{model}/{request}")
            if request
            else uuid4()
        )
        session.execute(
            insert(Expense)
            .values(
                id=key,
                owner_id=owner,
                project_id=scope.project,
                video_id=scope.video,
                activity=scope.activity,
                provider=provider,
                model=model,
                usage=usage or {},
                basis="unknown",
            )
            .on_conflict_do_nothing(index_elements=[Expense.id])
        )
        return key


def finish_expense(
    key, *, price=None, reported=False, usage=None, order=None, reconcile=False
):
    if key is None:
        return
    values = {}
    if usage is not None:
        values["usage"] = usage
    if order is not None:
        values["order_id"] = str(order)
    if reconcile:
        values["receipt_due_at"] = datetime.now(UTC) + timedelta(minutes=2)
    if price is not None:
        values.update(
            amount=price.amount,
            currency=price.currency,
            basis="reported" if reported else "estimated",
        )
    if values:
        with session_factory().begin() as session:
            stmt = update(Expense).where(Expense.id == key)
            if price is not None and not reported:
                stmt = stmt.where(Expense.basis != "reported")
            session.execute(stmt.values(**values))


def claim_speech_receipt():
    now = datetime.now(UTC)
    with session_factory().begin() as session:
        row = session.scalar(
            select(Expense)
            .where(Expense.receipt_due_at <= now)
            .order_by(Expense.receipt_due_at)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        if row is None:
            return None
        row.receipt_due_at = now + timedelta(minutes=5)
        return row.owner_id, UUID(row.order_id)


def settle_order(
    provider,
    order,
    price=None,
    *,
    uncertain=False,
    terminal=False,
    usage=None,
    usage_defaults=None,
):
    scope = current_expense.get()
    if scope is None or (price is None and not uncertain and not terminal):
        return
    with session_factory().begin() as session:
        match = update(Expense).where(
            Expense.owner_id == scope_owner(session, scope),
            Expense.provider == provider,
            Expense.order_id == str(order),
        )
        if terminal:
            match = match.values(receipt_due_at=None)
        if usage or usage_defaults:
            metadata = literal(usage_defaults or {}, type_=JSONB).concat(Expense.usage)
            match = match.values(usage=metadata.concat(usage or {}))
        if price is not None:
            match = match.values(
                amount=price.amount, currency=price.currency, basis="reported"
            )
        elif uncertain:
            match = match.where(Expense.basis != "reported").values(
                amount=None, currency=None, basis="unknown"
            )
        session.execute(match)


def fill_lumcoin_rates(get_quote: Callable[[], dict[str, str]]) -> bool:
    pending = (
        Expense.provider == "lumean",
        Expense.currency == "LMC",
        Expense.amount.is_not(None),
        Expense.usage["usd_per_lumcoin"].astext.is_(None),
    )
    with session_factory()() as session:
        ids = list(session.scalars(select(Expense.id).where(*pending).limit(200)))
    if not ids:
        return False
    quote = get_quote()
    if not quote:
        return False
    with session_factory().begin() as session:
        session.execute(
            update(Expense)
            .where(Expense.id.in_(ids), *pending)
            .values(usage=Expense.usage.concat(quote))
        )
    return True


# Store the native receipt as received. Every report uses the same frozen quote.
_rate = cast(Expense.usage["usd_per_lumcoin"].astext, Numeric)
_in_usd = (
    (Expense.provider == "lumean") & (Expense.currency == "LMC") & _rate.is_not(None)
)
_currency = case((_in_usd, "USD"), else_=Expense.currency)
_amount = case((_in_usd, Expense.amount * _rate), else_=Expense.amount)
_basis = case((_in_usd, "estimated"), else_=Expense.basis)


def total_columns():
    return (
        _currency.label("currency"),
        func.sum(_amount).label("amount"),
        func.count().filter(_basis == "estimated").label("estimates"),
        func.count().label("count"),
    )


class ExpenseReports:
    def report(
        self,
        owner: UUID | None,
        project: UUID | None,
        video: UUID | None,
        start: date | None,
        end: date | None,
        page: int,
    ):
        filters = []
        if owner:
            filters.append(Expense.owner_id == owner)
        if project:
            filters.append(Expense.project_id == project)
        if video:
            filters.append(Expense.video_id == video)
        if start:
            filters.append(
                Expense.occurred_at >= datetime.combine(start, time.min, REPORT_ZONE)
            )
        if end:
            filters.append(
                Expense.occurred_at
                < datetime.combine(end + timedelta(days=1), time.min, REPORT_ZONE)
            )
        with session_factory()() as session:
            day = cast(func.timezone(REPORT_ZONE.key, Expense.occurred_at), Date)

            def groups(*dimensions):
                stmt = (
                    select(*dimensions, *total_columns())
                    .where(*filters)
                    .group_by(*dimensions, _currency)
                )
                return [
                    dict(row)
                    for row in session.execute(
                        stmt.order_by(*dimensions, _currency)
                    ).mappings()
                ]

            totals = groups()
            items = session.execute(
                select(
                    Expense,
                    ProjectModel.name,
                    VideoModel.title,
                    UserModel.email,
                    _amount,
                    _currency,
                    _basis,
                )
                .join(UserModel, UserModel.id == Expense.owner_id)
                .outerjoin(
                    ProjectModel,
                    (ProjectModel.id == Expense.project_id)
                    & (ProjectModel.owner_id == Expense.owner_id),
                )
                .outerjoin(
                    VideoModel,
                    (VideoModel.id == Expense.video_id)
                    & (VideoModel.project_id == ProjectModel.id),
                )
                .where(*filters)
                .order_by(Expense.occurred_at.desc(), Expense.id.desc())
                .offset((page - 1) * 40)
                .limit(40)
            )
            billed_projects = select(Expense.project_id)
            if owner:
                billed_projects = billed_projects.where(Expense.owner_id == owner)
            included = ProjectModel.id.in_(billed_projects)
            if project:
                included = included | (ProjectModel.id == project)
            project_query = select(ProjectModel.id, ProjectModel.name).where(included)
            if owner:
                project_query = project_query.where(ProjectModel.owner_id == owner)
            projects = session.execute(
                project_query.order_by(ProjectModel.name, ProjectModel.id)
            ).mappings()
            return {
                "totals": totals,
                "days": groups(day.label("day")),
                "activities": groups(Expense.activity),
                "by_project": groups(Expense.project_id),
                "projects": [dict(row) for row in projects],
                "items": [
                    {
                        "id": e.id,
                        "occurred_at": e.occurred_at,
                        "activity": e.activity,
                        "provider": e.provider,
                        "model": e.model,
                        "usage": e.usage,
                        "amount": amount,
                        "currency": currency,
                        "basis": basis,
                        "project_id": e.project_id,
                        "project": name,
                        "video_id": e.video_id,
                        "video": title,
                        "owner_id": e.owner_id,
                        "email": email,
                    }
                    for e, name, title, email, amount, currency, basis in items
                ],
            }

    def video_totals(self, owner, project, video):
        with session_factory()() as session:
            stmt = (
                select(*total_columns())
                .where(
                    Expense.owner_id == owner,
                    Expense.project_id == project,
                    Expense.video_id == video,
                )
                .group_by(_currency)
                .order_by(_currency)
            )
            return [dict(row) for row in session.execute(stmt).mappings()]

    def owners(self):
        with session_factory()() as session:
            return [
                dict(row)
                for row in session.execute(
                    select(UserModel.id, UserModel.email).order_by(UserModel.email)
                ).mappings()
            ]
