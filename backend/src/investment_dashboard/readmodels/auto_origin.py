"""Auto-added rows (7.4.1): flag, plan id and a readable plan label per ledger row."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from sqlalchemy.orm import Session

from investment_dashboard.repositories import auto_origin_repo, recurring_repo


def plan_label(kind: str, unit: str, every: int) -> str:
    """Plans carry no name column: describe one as e.g. ``Deposit plan, every 2 weeks``."""
    cadence = f"every {unit[:-1]}" if every == 1 else f"every {every} {unit}"
    return f"{kind.capitalize()} plan, {cadence}"


def _fields(session: Session, origins: auto_origin_repo.Origins) -> dict[int, dict[str, Any]]:
    names: dict[int, str] = {}
    for pid in {p for p, _ in origins.values() if p is not None}:
        plan = recurring_repo.get_plan(session, pid)
        if plan is not None:
            names[pid] = plan_label(plan.kind, plan.unit, plan.every)
    return {
        rid: {
            "is_auto": True,
            "plan_id": pid,
            "plan_name": names.get(pid) if pid is not None else None,
            "plan_due_date": due.isoformat() if due is not None else None,
        }
        for rid, (pid, due) in origins.items()
    }


NOT_AUTO: dict[str, Any] = {
    "is_auto": False,
    "plan_id": None,
    "plan_name": None,
    "plan_due_date": None,
}


def for_transactions(session: Session, ids: Iterable[int | None]) -> dict[int, dict[str, Any]]:
    return _fields(session, auto_origin_repo.transaction_origins(session, [i for i in ids if i]))


def open_runs(session: Session, ids: Iterable[int | None]) -> set[int]:
    return auto_origin_repo.open_run_ids(session, [i for i in ids if i])


def for_conversions(session: Session) -> dict[int, dict[str, Any]]:
    return _fields(session, auto_origin_repo.conversion_origins(session))
