"""A recurring plan's page (7.5.0): every run it made, the next run, and its usual buy time.

* :func:`plan_history`: the rows the plan wrote (estimated and settled) plus a summary.
* :func:`next_run`: the next due date with today's approximation, computed here; the
  client only multiplies a share count by the live price it already holds.
* :func:`learn_buy_times`: replays confirmed fills against one-minute bars to learn the
  time of day a buy plan usually executes (>= 3 fills), stored on the plan.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, time
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy.orm import Session

from investment_dashboard.activity_log import activity
from investment_dashboard.domain import buy_time, recurrence
from investment_dashboard.domain.market_hours import exchange_today
from investment_dashboard.repositories import accounts_repo, instruments_repo
from investment_dashboard.repositories import recurring_repo as repo
from investment_dashboard.services import (
    fx_conversion_service,
    fx_cost_service,
    prices_service,
    recurring_service,
)

if TYPE_CHECKING:
    from investment_dashboard.models import RecurringPlan


@dataclass(frozen=True)
class HistoryRow:
    row_type: str  # "transaction" | "fx_conversion"
    id: int
    due_date: date | None
    date: date
    kind: str  # "buy" | "deposit" | "conversion"
    is_estimate: bool
    label: str
    symbol: str | None = None
    currency: str | None = None
    quantity: Decimal | None = None
    price: Decimal | None = None
    total: Decimal | None = None
    fees: Decimal | None = None
    sent: Decimal | None = None
    received: Decimal | None = None
    #: An estimate's price basis: "HH:MM" ET it was priced at, ``None`` = the close.
    price_time: str | None = None


@dataclass(frozen=True)
class HistorySummary:
    runs: int
    confirmed: int
    estimates: int
    skipped: int
    currency: str | None
    total: Decimal | None
    received_total: Decimal | None


@dataclass(frozen=True)
class PlanHistory:
    plan: RecurringPlan
    rows: list[HistoryRow]
    summary: HistorySummary
    buy_time: str | None
    buy_time_source: str | None
    skipped: list[date]


@dataclass(frozen=True)
class NextLeg:
    instrument_id: int
    symbol: str
    amount: Decimal | None
    shares: Decimal | None
    price: Decimal | None
    est_shares: Decimal | None
    est_cost: Decimal | None


@dataclass(frozen=True)
class NextRun:
    due_date: date
    kind: str
    currency: str | None
    #: Buy plans: "HH:MM" ET the run is expected at, and where that came from.
    buy_time: str | None = None
    buy_time_source: str | None = None
    legs: list[NextLeg] = field(default_factory=list)
    amount: Decimal | None = None
    #: Conversion plans: the dollars arriving (est.) and the rate behind them.
    est_received: Decimal | None = None
    est_rate: Decimal | None = None


def _history_rows(session: Session, plan: RecurringPlan) -> list[HistoryRow]:
    account = accounts_repo.get_account(session, plan.account_id) if plan.account_id else None
    label = recurring_service.account_name(account) if account else ""
    rows: list[HistoryRow] = []
    for t in repo.list_plan_transactions(session, plan.id):
        instrument = instruments_repo.get_instrument(session, t.instrument_id or 0)
        deposit = t.kind == "deposit"
        rows.append(
            HistoryRow(
                row_type="transaction",
                id=t.id,
                due_date=t.estimate_due_date,
                date=t.date,
                kind="deposit" if deposit else "buy",
                is_estimate=t.is_estimate,
                label=label,
                symbol=None if deposit or instrument is None else instrument.symbol,
                currency=account.native_currency if account else None,
                quantity=None if deposit or t.quantity is None else abs(t.quantity),
                price=None if deposit else t.price_native,
                total=abs(t.net_native) if deposit and t.net_native is not None else t.gross_native,
                fees=t.fees_native,
                price_time=t.estimate_price_time if t.is_estimate and not deposit else None,
            )
        )
    for c in repo.list_plan_conversions(session, plan.id):
        rows.append(
            HistoryRow(
                row_type="fx_conversion",
                id=c.id,
                due_date=c.estimate_due_date,
                date=c.date,
                kind="conversion",
                is_estimate=c.is_estimate,
                label=c.provider or "",
                currency="EUR",
                fees=c.fees_eur,
                sent=c.eur_sent,
                received=c.usd_received,
            )
        )
    return sorted(rows, key=lambda r: (r.date, r.id), reverse=True)


def plan_history(session: Session, plan_id: int) -> PlanHistory:
    plan = recurring_service.get_plan(session, plan_id)
    rows = _history_rows(session, plan)
    skipped = list(repo.list_skips(session, plan.id))
    runs = {r.due_date or r.date for r in rows}
    # A run (one due date, however many holdings) is an estimate while any of its rows is.
    estimate_runs = {r.due_date or r.date for r in rows if r.is_estimate}
    if plan.kind == "conversion":
        currency: str | None = "EUR"
        total: Decimal | None = sum((r.sent or Decimal(0) for r in rows), Decimal(0))
        received: Decimal | None = sum((r.received or Decimal(0) for r in rows), Decimal(0))
    else:
        currency = rows[0].currency if rows else None
        total = sum((r.total or Decimal(0) for r in rows), Decimal(0))
        received = None
    when, source = recurring_service.effective_buy_time(plan)
    return PlanHistory(
        plan=plan,
        rows=rows,
        summary=HistorySummary(
            runs=len(runs),
            confirmed=len(runs) - len(estimate_runs),
            estimates=len(estimate_runs),
            skipped=len(skipped),
            currency=currency,
            total=total,
            received_total=received,
        ),
        buy_time=when,
        buy_time_source=source,
        skipped=skipped,
    )


def next_run(session: Session, plan_id: int, *, today: date | None = None) -> NextRun | None:
    """The next scheduled run with today's approximation; ``None`` when none is scheduled."""
    plan = recurring_service.get_plan(session, plan_id)
    day = today or exchange_today()
    due = recurring_service.next_due(plan, today=day)
    if due is None:
        return None
    if plan.kind == "buy":
        account = accounts_repo.get_account(session, plan.account_id) if plan.account_id else None
        when, source = recurring_service.effective_buy_time(plan)
        legs: list[NextLeg] = []
        for leg in repo.list_legs(session, plan.id):
            instrument = instruments_repo.get_instrument(session, leg.instrument_id)
            price = prices_service.latest_close(session, leg.instrument_id)
            qty: Decimal | None = None
            cost: Decimal | None = None
            if price is not None and price > 0:
                qty, cost = recurrence.buy_figures(
                    close=price, amount=leg.amount, shares=leg.shares
                )
            legs.append(
                NextLeg(
                    instrument_id=leg.instrument_id,
                    symbol=instrument.symbol if instrument else "",
                    amount=leg.amount,
                    shares=leg.shares,
                    price=price,
                    est_shares=qty,
                    est_cost=cost,
                )
            )
        return NextRun(
            due_date=due,
            kind="buy",
            currency=account.native_currency if account else None,
            buy_time=when,
            buy_time_source=source,
            legs=legs,
        )
    if plan.kind == "deposit":
        return NextRun(due_date=due, kind="deposit", currency="USD", amount=plan.amount)
    fixing = fx_conversion_service.ecb_fixing_for(session, day)
    est_received: Decimal | None = None
    est_rate: Decimal | None = None
    if fixing is not None and plan.amount is not None:
        avg = fx_cost_service.provider_avg_off_pct(session, plan.provider)
        if (plan.currency or "EUR") == "USD":
            est_rate = fixing[0] * (1 + (avg or Decimal(0)))
            est_received = plan.amount
        else:
            est_rate, est_received = recurrence.estimated_conversion(
                eur_sent=plan.amount, ecb_rate=fixing[0], avg_off_pct=avg
            )
    return NextRun(
        due_date=due,
        kind="conversion",
        currency=plan.currency or "EUR",
        amount=plan.amount,
        est_received=est_received,
        est_rate=est_rate,
    )


# ------------------------------------------------------------------------ learning


def learn_buy_times(
    session: Session, *, today: date | None = None, downloader: Any = None
) -> list[int]:
    """Learn the usual buy time of every buy plan with new confirmed fills; returns plan ids.

    A confirmed fill is a settled buy the plan wrote, so its price is what the broker
    really gave. It is matched to the minute bar of that day closest to it; the plan's time
    is the median over >= 3 fills (see :mod:`domain.buy_time`). Only fills inside the
    one-minute data window count. A plan is looked at again only when it has more
    confirmed fills than at the last look.
    """
    day = today or exchange_today()
    learned: list[int] = []
    for plan in repo.list_plans(session):
        if plan.kind != "buy":
            continue
        fills = [t for t in repo.list_plan_transactions(session, plan.id) if _is_fill(t)]
        if plan.learned_fills == len(fills):
            continue
        recent = [
            t for t in fills if 0 <= (day - t.date).days <= recurring_service.INTRADAY_WINDOW_DAYS
        ]
        times: list[time] = []
        for t in recent[: recurring_service.LEARN_MAX_FILLS]:
            instrument = instruments_repo.get_instrument(session, t.instrument_id or 0)
            if instrument is None or t.price_native is None:
                continue
            bars = recurring_service.minute_bars(
                session, instrument.symbol, t.date, downloader=downloader
            )
            at = buy_time.best_minute(bars, t.price_native)
            if at is not None:
                times.append(at)
        usual = buy_time.learn_time(times)
        repo.update_plan(
            session,
            plan,
            learned_fills=len(fills),
            **({"learned_buy_time": buy_time.format_hhmm(usual)} if usual is not None else {}),
        )
        if usual is not None:
            learned.append(plan.id)
            activity("market_data").info(
                "recurring plan %s: usual buy time learned from %s fill(s)", plan.id, len(times)
            )
    return learned


def _is_fill(row: Any) -> bool:
    return row.kind == "buy" and not row.is_estimate and row.price_native is not None
