"""7.4.1 "Market" lane: money-market funds never go to yfinance, NAV waiting is not an
error, and an off-session quote or a next-day bar never becomes a stored close."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

import pandas as pd
import pytest
from sqlalchemy.orm import Session

from investment_dashboard.adapters.yfinance_client import NAV_PENDING_MESSAGE, fetch_closes
from investment_dashboard.repositories import instruments_repo, price_cache_repo, prices_repo
from investment_dashboard.services import prices_service, provider_status

NY = ZoneInfo("America/New_York")
D = date(2026, 11, 24)  # Tuesday, an ordinary session (EST: 16:00 ET = 21:00Z)


def _naive_utc(local_et: datetime) -> datetime:
    return local_et.astimezone(UTC).replace(tzinfo=None)


class _Downloads:
    """Records every symbol list the fake downloader is asked for."""

    def __init__(self, answer: dict[str, dict[date, Decimal]]) -> None:
        self.answer = answer
        self.calls: list[list[str]] = []

    def fetch_closes(
        self, symbols: list[str], *_a: Any, **_k: Any
    ) -> dict[str, dict[date, Decimal]]:
        self.calls.append(list(symbols))
        return {s: dict(self.answer.get(s, {})) for s in symbols}


def _install(
    monkeypatch: pytest.MonkeyPatch, dl: _Downloads, market_times: dict[str, datetime]
) -> None:
    monkeypatch.setattr(prices_service, "fetch_closes", dl.fetch_closes)
    monkeypatch.setattr(
        prices_service, "fetch_market_times", lambda symbols, **_k: dict(market_times)
    )


# ---- money-market funds are never sent to yfinance ----------------------------------


def _funds(session: Session) -> tuple[Any, Any, Any]:
    etf = instruments_repo.get_or_create(session, symbol="VTI", asset_class="etf")
    mm = instruments_repo.get_or_create(session, symbol="VMFXX", asset_class="mutual_fund")
    named = instruments_repo.get_or_create(
        session, symbol="XYZ99", name="Acme Money Market Fund", asset_class="mutual_fund"
    )
    session.flush()
    return etf, mm, named


def test_money_market_funds_are_never_due(session: Session) -> None:
    _funds(session)
    due = prices_service.instruments_due_for_refresh(session)
    assert [i.symbol for i in due] == ["VTI"]


def test_scheduled_tick_asks_only_for_the_etf(
    session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    etf, _, _ = _funds(session)
    dl = _Downloads({"VTI": {D: Decimal("100")}})
    _install(monkeypatch, dl, {})
    now = _naive_utc(datetime(2026, 11, 24, 11, 0, tzinfo=NY))
    prices_service.refresh_due_prices(session, today=D, now=now)
    assert dl.calls == [["VTI"]]
    assert prices_repo.latest_price_dates(session, [etf.id]) == {etf.id: D}


def test_manual_refresh_and_repull_ask_only_for_the_etf(
    session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    _funds(session)
    dl = _Downloads({"VTI": {D: Decimal("100")}})
    _install(monkeypatch, dl, {})
    now = _naive_utc(datetime(2026, 11, 24, 16, 5, tzinfo=NY))
    prices_service.refresh_prices(session, earliest_needed=D - timedelta(days=5), today=D, now=now)
    assert dl.calls == [["VTI"]]


def test_splits_and_provider_symbols_skip_money_market(
    session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    _funds(session)
    asked: list[list[str]] = []

    def fake_splits(symbols: list[str], *_a: Any, **_k: Any) -> dict[str, list[Any]]:
        asked.append(list(symbols))
        return {}

    monkeypatch.setattr(prices_service, "fetch_splits", fake_splits)
    prices_service.refresh_splits(session, earliest_needed=D - timedelta(days=30), today=D)
    assert asked == [["VTI"]]
    mapping = prices_service.provider_symbols_for(session, ["VTI", "VMFXX", "XYZ99"])
    assert mapping == {"VTI": "VTI", "VMFXX": None, "XYZ99": None}


# ---- a NAV that is not out yet is not an error --------------------------------------


def test_nav_not_out_yet_says_so_and_is_not_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    provider_status.reset()
    fetch_closes(
        ["VFIAX"],
        date(2026, 11, 24),
        date(2026, 11, 25),
        downloader=lambda **_: pd.DataFrame(),
        expected_gaps={"VFIAX"},
    )
    event = provider_status.get_status("yfinance")
    assert event is not None
    assert event.status == "ok"
    assert (
        event.message
        == NAV_PENDING_MESSAGE
        == "Today's NAV isn't out yet; check back after 6 PM ET."
    )
    provider_status.reset()


def test_manual_refresh_five_minutes_after_the_close_waits_for_the_nav(
    session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The refresh button right after the bell: the NAV fund is an expected gap."""
    instruments_repo.get_or_create(session, symbol="VFIAX", asset_class="mutual_fund")
    session.flush()
    provider_status.reset()
    seen: dict[str, Any] = {}

    def fake_fetch(symbols: list[str], *_a: Any, **kwargs: Any) -> dict[str, dict[date, Decimal]]:
        seen.update(kwargs)
        return {s: {} for s in symbols}

    monkeypatch.setattr(prices_service, "fetch_closes", fake_fetch)
    monkeypatch.setattr(prices_service, "fetch_market_times", lambda symbols, **_k: {})
    now = _naive_utc(datetime(2026, 11, 24, 16, 5, tzinfo=NY))
    prices_service.refresh_prices(session, earliest_needed=D - timedelta(days=5), today=D, now=now)
    assert seen["expected_gaps"] == {"VFIAX"}


# ---- the price-write guard (23/5: night sessions never become a close) --------------


def _seeded_etf(session: Session) -> Any:
    etf = instruments_repo.get_or_create(session, symbol="VTI", asset_class="etf")
    prices_repo.upsert_closes(session, etf.id, {D: Decimal("100.00")})  # the official 16:00 close
    session.flush()
    return etf


def test_golden_next_day_bar_and_overnight_quote_never_become_the_close(
    session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """21:30 ET on a trading day: a next-day bar and a day bar that moved overnight."""
    etf = _seeded_etf(session)
    night = datetime(2026, 11, 24, 21, 30, tzinfo=NY)
    dl = _Downloads({"VTI": {D: Decimal("101.75"), D + timedelta(days=1): Decimal("103.50")}})
    _install(monkeypatch, dl, {"VTI": _naive_utc(night)})
    prices_service.refresh_prices(
        session, earliest_needed=D - timedelta(days=5), today=D, now=_naive_utc(night)
    )
    assert prices_repo.recent_closes_by_instrument(
        session, [etf.id], on_or_before=D + timedelta(days=3), limit=5
    ) == {etf.id: [(D, Decimal("100.00"))]}


def test_tick_during_the_session_still_stores_todays_live_price(
    session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    etf = instruments_repo.get_or_create(session, symbol="VTI", asset_class="etf")
    session.flush()
    midday = datetime(2026, 11, 24, 11, 0, tzinfo=NY)
    dl = _Downloads({"VTI": {D: Decimal("101.25"), D + timedelta(days=1): Decimal("109")}})
    _install(monkeypatch, dl, {"VTI": _naive_utc(midday)})
    prices_service.refresh_due_prices(session, today=D, now=_naive_utc(midday))
    rows = prices_repo.recent_closes_by_instrument(
        session, [etf.id], on_or_before=D + timedelta(days=3), limit=5
    )
    assert rows == {etf.id: [(D, Decimal("101.25"))]}


def test_official_close_from_a_regular_session_quote_is_stored(
    session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    etf = _seeded_etf(session)
    after = datetime(2026, 11, 24, 17, 30, tzinfo=NY)
    close_print = datetime(2026, 11, 24, 16, 0, 1, tzinfo=NY)
    dl = _Downloads({"VTI": {D: Decimal("100.40")}})
    _install(monkeypatch, dl, {"VTI": _naive_utc(close_print)})
    prices_service.refresh_prices(
        session, earliest_needed=D - timedelta(days=5), today=D, now=_naive_utc(after)
    )
    rows = prices_repo.recent_closes_by_instrument(session, [etf.id], on_or_before=D, limit=5)
    assert rows == {etf.id: [(D, Decimal("100.40"))]}


def test_nav_funds_keep_their_after_close_publish(
    session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    fund = instruments_repo.get_or_create(session, symbol="VFIAX", asset_class="mutual_fund")
    session.flush()
    evening = datetime(2026, 11, 24, 18, 30, tzinfo=NY)
    dl = _Downloads({"VFIAX": {D: Decimal("450.10")}})
    _install(
        monkeypatch, dl, {"VFIAX": _naive_utc(evening)}
    )  # published at 18:30: not a "regular" quote
    prices_service.refresh_prices(
        session, earliest_needed=D - timedelta(days=5), today=D, now=_naive_utc(evening)
    )
    rows = prices_repo.recent_closes_by_instrument(session, [fund.id], on_or_before=D, limit=5)
    assert rows == {fund.id: [(D, Decimal("450.10"))]}
    assert price_cache_repo.get_last_refreshed_at_map(session, [fund.id])


# ---- the Tiingo fallback and the intraday samples obey the same guard ----------------


def test_tiingo_next_day_bar_is_never_stored(
    session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    from investment_dashboard.repositories import tiingo_state_repo as state_repo
    from investment_dashboard.services import tiingo_fallback_wiring as wiring

    now = datetime(2026, 6, 23, 22, 0, 0)  # 18:00 ET, after the close
    today = date(2026, 6, 23)
    instr = instruments_repo.get_or_create(session, symbol="VTI", asset_class="etf")
    price_cache_repo.upsert_last_refreshed_at(session, instr.id, now - timedelta(hours=2))
    prices_repo.upsert_closes(session, instr.id, {date(2026, 6, 18): Decimal("100")})
    session.flush()
    state = state_repo.load(session, now)
    state.stale_since["VTI"] = now - timedelta(hours=2)
    state_repo.save(session, state)

    monkeypatch.setattr(prices_service, "_resolve_tiingo_token", lambda: "tok")
    monkeypatch.setattr(
        prices_service,
        "fetch_closes",
        lambda *a, **k: (_ for _ in ()).throw(prices_service.YFinanceError("down")),
    )
    monkeypatch.setattr(
        wiring.tiingo_client,
        "fetch_closes",
        lambda symbols, start, end, *, token: {
            s: {today: Decimal("123.45"), today + timedelta(days=1): Decimal("150")}
            for s in symbols
        },
    )
    prices_service.refresh_due_prices(session, today=today, now=now)
    rows = prices_repo.recent_closes_by_instrument(
        session, [instr.id], on_or_before=today + timedelta(days=3), limit=5
    )
    assert [d for d, _ in rows[instr.id]] == [today, date(2026, 6, 18)]


def test_intraday_keeps_only_regular_session_samples() -> None:
    from investment_dashboard.services import intraday_snapshots_service as svc

    rows = {
        _naive_utc(datetime(2026, 11, 24, 8, 0, tzinfo=NY)): Decimal("1"),  # pre-market
        _naive_utc(datetime(2026, 11, 24, 10, 0, tzinfo=NY)): Decimal("2"),  # in session
        _naive_utc(datetime(2026, 11, 24, 16, 0, tzinfo=NY)): Decimal("3"),  # the close
        _naive_utc(datetime(2026, 11, 24, 21, 30, tzinfo=NY)): Decimal("4"),  # night session
        _naive_utc(datetime(2026, 11, 29, 21, 30, tzinfo=NY)): Decimal("5"),  # Sunday night
    }
    assert sorted(svc._regular_only(rows).values()) == [Decimal("2"), Decimal("3")]
