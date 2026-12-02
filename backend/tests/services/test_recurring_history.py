# ruff: noqa: PT018
"""Plan history, next-run estimate, buy time (manual / learned) and time-priced estimates."""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

import pandas as pd
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from investment_dashboard.domain.market_hours import exchange_today, is_trading_day
from investment_dashboard.models import Account, Instrument, Transaction
from investment_dashboard.services import prices_service
from investment_dashboard.services import recurring_history_service as hist
from investment_dashboard.services import recurring_service as svc

D = Decimal
ET = ZoneInfo("America/New_York")


def _trading_days(count: int, *, skip: int = 2) -> list[date]:
    """The latest ``count`` trading days, ending ``skip`` days before today, oldest first."""
    day = exchange_today() - timedelta(days=skip)
    out: list[date] = []
    while len(out) < count:
        if is_trading_day(day):
            out.append(day)
        day -= timedelta(days=1)
    return sorted(out)


def _downloader(bars: dict[date, dict[str, str]]) -> Any:
    """A ``yfinance.download`` stand-in: one-minute bars per ET day, ``{"HH:MM": price}``."""

    def download(**kwargs: Any) -> pd.DataFrame:
        day = date.fromisoformat(kwargs["start"])
        symbol = kwargs["tickers"][0]
        day_bars = bars.get(day)
        if not day_bars:
            return pd.DataFrame()
        stamps = [
            datetime.combine(day, time.fromisoformat(hhmm), tzinfo=ET).astimezone(UTC)
            for hhmm in day_bars
        ]
        idx = pd.to_datetime(stamps, utc=True)
        cols = pd.MultiIndex.from_tuples([(symbol, "Close")])
        return pd.DataFrame([[float(p)] for p in day_bars.values()], index=idx, columns=cols)

    return download


def _world(session: Session) -> tuple[Account, Instrument]:
    acct = Account(broker="fidelity", account_label="Main", native_currency="USD")
    inst = Instrument(symbol="VOO", name="Test fund", asset_class="etf", native_currency="USD")
    session.add_all([acct, inst])
    session.flush()
    return acct, inst


def _plan(session: Session, acct: Account, inst: Instrument, start: date, **kw: Any) -> int:
    data = svc.PlanInput(
        kind="buy",
        unit="days",
        every=1000,  # one due date: the start date
        start_date=start,
        account_id=acct.id,
        legs=(svc.LegInput(inst.id, D(20), None),),
        **kw,
    )
    return svc.create_plan(session, data).id


def test_estimate_is_priced_at_the_plans_time_and_says_so(session: Session) -> None:
    acct, inst = _world(session)
    (day,) = _trading_days(1)
    prices_service.store_closes(session, inst.id, {day: D("100")}, source="test")
    _plan(session, acct, inst, day, buy_time="10:30")
    bars = {day: {"10:29": "99", "10:30": "101", "10:31": "102", "15:59": "100"}}
    report = svc.generate_due_estimates(
        session,
        today=day + timedelta(days=1),
        settled=day + timedelta(days=1),
        downloader=_downloader(bars),
    )
    assert report.created == 1
    (row,) = session.scalars(select(Transaction).where(Transaction.is_estimate.is_(True)))
    assert row.price_native == D("101") and row.estimate_price_time == "10:30"
    assert row.quantity == (D(20) / D(101)).quantize(D("0.00000001"))


def test_estimate_falls_back_to_the_close_without_bars(session: Session) -> None:
    acct, inst = _world(session)
    (day,) = _trading_days(1)
    prices_service.store_closes(session, inst.id, {day: D("100")}, source="test")
    _plan(session, acct, inst, day, buy_time="10:30")
    svc.generate_due_estimates(
        session,
        today=day + timedelta(days=1),
        settled=day + timedelta(days=1),
        downloader=_downloader({}),
    )
    (row,) = session.scalars(select(Transaction).where(Transaction.is_estimate.is_(True)))
    assert row.price_native == D("100") and row.estimate_price_time is None


def test_time_must_be_inside_the_session_and_only_buy_plans_have_one(session: Session) -> None:
    acct, inst = _world(session)
    with pytest.raises(svc.RecurringError, match="inside the session"):
        _plan(session, acct, inst, date(2026, 1, 1), buy_time="20:00")
    with pytest.raises(svc.RecurringError, match="HH:MM"):
        _plan(session, acct, inst, date(2026, 1, 1), buy_time="noon")
    with pytest.raises(svc.RecurringError, match="only a buy plan"):
        svc.create_plan(
            session,
            svc.PlanInput(
                kind="deposit",
                unit="months",
                every=1,
                start_date=date(2026, 1, 1),
                account_id=acct.id,
                amount=D(10),
                buy_time="10:00",
            ),
        )


def _confirmed_fill(
    session: Session, acct: Account, inst: Instrument, plan_id: int, day: date, price: str
) -> None:
    session.add(
        Transaction(
            account_id=acct.id,
            instrument_id=inst.id,
            date=day,
            kind="buy",
            quantity=D(1),
            price_native=D(price),
            gross_native=D(price),
            net_native=-D(price),
            source="manual",
            estimate_plan_id=plan_id,
            estimate_due_date=day,
            is_estimate=False,
        )
    )
    session.flush()


def test_learns_the_usual_time_from_three_fills_and_a_manual_time_wins(session: Session) -> None:
    acct, inst = _world(session)
    days = _trading_days(3)
    plan_id = _plan(session, acct, inst, date(2025, 1, 1))
    bars: dict[date, dict[str, str]] = {}
    for i, day in enumerate(days):
        # The fill price 200+i occurs only at 11:05 on that day.
        bars[day] = {"10:00": "150", "11:05": str(200 + i), "13:00": "250"}
        _confirmed_fill(session, acct, inst, plan_id, day, str(200 + i))
    today = exchange_today()
    # Two fills are not enough; the third makes a pattern.
    assert hist.learn_buy_times(session, today=today, downloader=_downloader({})) == []
    plan = svc.get_plan(session, plan_id)
    assert plan.learned_buy_time is None and plan.learned_fills == 3
    assert (
        hist.learn_buy_times(session, today=today, downloader=_downloader(bars)) == []
    )  # no new fills
    plan.learned_fills = None
    assert hist.learn_buy_times(session, today=today, downloader=_downloader(bars)) == [plan_id]
    assert plan.learned_buy_time == "11:05"
    assert svc.effective_buy_time(plan) == ("11:05", "learned")
    plan.buy_time = "10:15"
    assert svc.effective_buy_time(plan) == ("10:15", "manual")


def test_two_fills_learn_nothing(session: Session) -> None:
    acct, inst = _world(session)
    plan_id = _plan(session, acct, inst, date(2025, 1, 1))
    days = _trading_days(2)
    bars = {d: {"11:05": "200"} for d in days}
    for d in days:
        _confirmed_fill(session, acct, inst, plan_id, d, "200")
    assert hist.learn_buy_times(session, downloader=_downloader(bars)) == []
    assert svc.get_plan(session, plan_id).learned_buy_time is None


def test_history_lists_every_run_and_the_next_run_uses_the_latest_price(session: Session) -> None:
    acct, inst = _world(session)
    prices_service.store_closes(session, inst.id, {exchange_today(): D("50")}, source="test")
    days = _trading_days(2)
    plan_id = _plan(session, acct, inst, date(2025, 1, 1))
    _confirmed_fill(session, acct, inst, plan_id, days[0], "40")
    est = Transaction(
        account_id=acct.id,
        instrument_id=inst.id,
        date=days[1],
        kind="buy",
        quantity=D("0.5"),
        price_native=D("40"),
        gross_native=D("20"),
        net_native=D("-20"),
        source="manual",
        estimate_plan_id=plan_id,
        estimate_due_date=days[1],
        is_estimate=True,
        estimate_price_time="10:30",
    )
    session.add(est)
    session.flush()
    h = hist.plan_history(session, plan_id)
    assert [(r.date, r.is_estimate, r.price_time) for r in h.rows] == [
        (days[1], True, "10:30"),
        (days[0], False, None),
    ]
    assert (h.summary.runs, h.summary.confirmed, h.summary.estimates) == (2, 1, 1)
    assert h.summary.total == D("60") and h.summary.currency == "USD"
    nxt = hist.next_run(session, plan_id, today=exchange_today())
    assert nxt is not None and nxt.kind == "buy"
    (leg,) = nxt.legs
    assert (leg.price, leg.est_shares, leg.est_cost) == (D("50"), D("0.4"), D("20"))


def test_deposit_and_conversion_next_runs(session: Session) -> None:
    acct, _inst = _world(session)
    dep = svc.create_plan(
        session,
        svc.PlanInput(
            kind="deposit",
            unit="months",
            every=1,
            start_date=date(2025, 1, 1),
            account_id=acct.id,
            amount=D(300),
        ),
    )
    nxt = hist.next_run(session, dep.id, today=date(2026, 3, 1))
    assert nxt is not None and nxt.amount == D(300) and nxt.legs == []
    conv = svc.create_plan(
        session,
        svc.PlanInput(
            kind="conversion", unit="months", every=1, start_date=date(2025, 1, 1), amount=D(250)
        ),
    )
    nxt = hist.next_run(session, conv.id, today=date(2026, 3, 1))
    assert nxt is not None and nxt.kind == "conversion" and nxt.est_received is None  # no ECB rate


def test_a_skipped_run_never_comes_back_and_undo_restores_it(session: Session) -> None:
    acct, inst = _world(session)
    (day,) = _trading_days(1)
    prices_service.store_closes(session, inst.id, {day: D("100")}, source="test")
    plan_id = _plan(session, acct, inst, day)
    later = day + timedelta(days=1)
    assert svc.generate_due_estimates(session, today=later, settled=later).created == 1

    removed = svc.skip_run(session, plan_id, day)
    assert removed == 1
    assert not list(session.scalars(select(Transaction)))  # the buy and its fund leg are gone
    # The next end-of-day job does not re-add it ...
    assert svc.generate_due_estimates(session, today=later, settled=later).created == 0
    # ... not even when the plan's progress marker is lost and everything is replayed.
    plan = svc.get_plan(session, plan_id)
    plan.generated_through = None
    session.flush()
    assert svc.generate_due_estimates(session, today=later, settled=later).created == 0
    assert not list(session.scalars(select(Transaction)))

    h = hist.plan_history(session, plan_id)
    assert h.skipped == [day] and h.summary.skipped == 1 and h.summary.runs == 0

    # Undo brings the run back as an estimate.
    assert svc.unskip_run(session, plan_id, day) is True
    (row,) = session.scalars(select(Transaction).where(Transaction.is_estimate.is_(True)))
    assert row.estimate_due_date == day


def test_only_an_estimated_run_can_be_skipped(session: Session) -> None:
    acct, inst = _world(session)
    (day,) = _trading_days(1)
    plan_id = _plan(session, acct, inst, day)
    with pytest.raises(svc.RecurringError, match="no estimated run"):
        svc.skip_run(session, plan_id, day)
    _confirmed_fill(session, acct, inst, plan_id, day, "100")
    with pytest.raises(svc.RecurringError, match="already confirmed"):
        svc.skip_run(session, plan_id, day)
    assert svc.unskip_run(session, plan_id, day) is False
