"""Which ledger rows a recurring plan added (7.4.1): plan id and due date per row id."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from investment_dashboard.models import FxConversion, Transaction

#: ``{row id: (plan id or None when the plan was deleted, due date)}``
Origins = dict[int, tuple[int | None, date | None]]


def transaction_origins(session: Session, ids: Iterable[int]) -> Origins:
    wanted = list(ids)
    if not wanted:
        return {}
    stmt = select(
        Transaction.id, Transaction.estimate_plan_id, Transaction.estimate_due_date
    ).where(
        Transaction.id.in_(wanted),
        or_(Transaction.estimate_plan_id.is_not(None), Transaction.estimate_due_date.is_not(None)),
    )
    return {r[0]: (r[1], r[2]) for r in session.execute(stmt)}


def conversion_origins(session: Session) -> Origins:
    stmt = select(
        FxConversion.id, FxConversion.estimate_plan_id, FxConversion.estimate_due_date
    ).where(
        or_(
            FxConversion.estimate_plan_id.is_not(None),
            FxConversion.estimate_due_date.is_not(None),
        )
    )
    return {r[0]: (r[1], r[2]) for r in session.execute(stmt)}
