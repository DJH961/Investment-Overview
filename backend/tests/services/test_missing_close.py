"""A requested price that comes back with nothing is logged the first time (7.5.1).

Synthetic instruments and fake providers only. Times are UTC; June 2026 is EDT
(UTC-4), so 22:00 UTC is 18:00 New York.
"""

from __future__ import annotations

import contextlib
import logging
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy.orm import Session

from investment_dashboard.domain import missing_close
from investment_dashboard.repositories import instruments_repo, price_cache_repo, prices_repo
from investment_dashboard.repositories import tiingo_state_repo as state_repo
from investment_dashboard.services import (
    missing_close_service,
    prices_service,
    provider_status,
    pull_log,
    runtime_status,
)
from investment_dashboard.services import tiingo_fallback_wiring as wiring

_PULL_LOGGER = "investment_dashboard.pull"
#: Tuesday 2026-06-23, 18:00 New York: the day's session settled two hours ago.
_TUE_EVENING = datetime(2026, 6, 23, 22, 0)
_TUE = date(2026, 6, 23)
_MON = date(2026, 6, 22)


@pytest.fixture(autouse=True)
def _clean() -> Iterator[None]:
    missing_close_service.reset()
    pull_log.reset()
    provider_status.reset()
    runtime_status.reset()
    yield
    missing_close_service.reset()
    pull_log.reset()


@pytest.fixture
def yfinance(monkeypatch: pytest.MonkeyPatch) -> dict[str, dict[date, Decimal]]:
    """Fake yfinance: answers from this dict (missing symbol = empty answer)."""
    answers: dict[str, dict[date, Decimal]] = {}

    def _fetch(symbols, start, end, **_kwargs):
        return {s: dict(answers.get(s, {})) for s in symbols}

    monkeypatch.setattr(prices_service, "fetch_closes", _fetch)
    monkeypatch.setattr(prices_service, "fetch_market_times", lambda *a, **k: {})
    monkeypatch.setattr(prices_service, "_resolve_tiingo_token", lambda: None)
    monkeypatch.setattr(prices_service, "rebuild_settled_snapshots", lambda *a, **k: None)
    return answers


def _instrument(
    session: Session,
    symbol: str,
    asset_class: str,
    held: date | None,
    *,
    name: str | None = None,
) -> int:
    instr = instruments_repo.get_or_create(
        session, symbol=symbol, asset_class=asset_class, name=name
    )
    price_cache_repo.upsert_last_refreshed_at(session, instr.id, datetime(2026, 6, 1))
    if held is not None:
        prices_repo.upsert_closes(session, instr.id, {held: Decimal("100")})
    session.flush()
    return instr.id


def _pull(session: Session, now: datetime) -> None:
    aware = now.replace(tzinfo=UTC)
    prices_service.refresh_due_prices(session, today=aware.date(), now=now)


def _warnings(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [
        r.getMessage()
        for r in caplog.records
        if r.name == _PULL_LOGGER and r.levelno == logging.WARNING and "no " in r.getMessage()
    ]


def _recoveries(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [r.getMessage() for r in caplog.records if "recovered for" in r.getMessage()]


# --------------------------------------------------------------------------- #
# Service level: the pull path
# --------------------------------------------------------------------------- #
def test_etf_missing_its_close_warns_once_then_logs_recovery(
    session: Session, yfinance: dict, caplog: pytest.LogCaptureFixture
) -> None:
    _instrument(session, "VXUS", "etf", _MON)
    with caplog.at_level(logging.INFO, logger=_PULL_LOGGER):
        for minutes in (0, 10, 20):
            _pull(session, _TUE_EVENING + timedelta(minutes=minutes))
        warned = _warnings(caplog)
        assert warned == [
            "pull "
            + warned[0].split(" ")[1]
            + " | no close for VXUS on 2026-06-23: yfinance empty, "
            "Tiingo not tried (no token); last close 2026-06-22"
        ]
        record = next(r for r in caplog.records if r.getMessage() == warned[0])
        assert record.runtime_status_source == "Missing price"
        assert _recoveries(caplog) == []

        yfinance["VXUS"] = {_TUE: Decimal("101")}
        _pull(session, _TUE_EVENING + timedelta(minutes=30))
        _pull(session, _TUE_EVENING + timedelta(minutes=40))
    recovered = _recoveries(caplog)
    assert len(recovered) == 1
    assert "close recovered for VXUS: 2026-06-23 is in (last close 2026-06-23)" in recovered[0]
    assert len(_warnings(caplog)) == 1


def test_provider_symbol_is_named_and_next_session_warns_again(
    session: Session, yfinance: dict, caplog: pytest.LogCaptureFixture
) -> None:
    iid = _instrument(session, "ABC", "etf", _MON)
    from investment_dashboard.repositories import instrument_overrides_repo

    instrument_overrides_repo.upsert(session, iid, provider_symbol="ABC.X")
    session.flush()
    with caplog.at_level(logging.INFO, logger=_PULL_LOGGER):
        _pull(session, _TUE_EVENING)
        # Wednesday evening: still nothing, a new session date -> one more line.
        _pull(session, _TUE_EVENING + timedelta(days=1))
    warned = _warnings(caplog)
    assert len(warned) == 2
    assert "no close for ABC (asked as ABC.X) on 2026-06-23" in warned[0]
    assert "no close for ABC (asked as ABC.X) on 2026-06-24" in warned[1]


def test_yfinance_hard_failure_is_named(
    session: Session, yfinance: dict, monkeypatch: pytest.MonkeyPatch, caplog
) -> None:
    _instrument(session, "VTI", "etf", _MON)

    def _boom(*_a, **_k):
        raise prices_service.YFinanceError("down")

    monkeypatch.setattr(prices_service, "fetch_closes", _boom)
    with caplog.at_level(logging.INFO, logger=_PULL_LOGGER):
        _pull(session, _TUE_EVENING)
    assert any("no close for VTI on 2026-06-23: yfinance error" in m for m in _warnings(caplog))


def test_hours_before_a_session_settles_stay_quiet(
    session: Session, yfinance: dict, caplog: pytest.LogCaptureFixture
) -> None:
    _instrument(session, "VTI", "etf", _MON)
    with caplog.at_level(logging.INFO, logger=_PULL_LOGGER):
        # 13:00 New York: today's session is still trading; Monday's close is held.
        _pull(session, datetime(2026, 6, 23, 17, 0))
        # 16:10 New York: the session just closed, inside the settling grace.
        _pull(session, datetime(2026, 6, 23, 20, 10))
    assert _warnings(caplog) == []


def test_nav_fund_before_its_window_does_not_warn_then_warns_once_after(
    session: Session, yfinance: dict, caplog: pytest.LogCaptureFixture
) -> None:
    _instrument(session, "FAKEX", "mutual_fund", _MON)
    with caplog.at_level(logging.INFO, logger=_PULL_LOGGER):
        # Tuesday 18:00 / 23:00 New York: the NAV may still post tonight.
        _pull(session, _TUE_EVENING)
        _pull(session, datetime(2026, 6, 24, 3, 0))
        assert _warnings(caplog) == []
        # Wednesday 09:40 and 10:00 New York: the NAV window has passed.
        _pull(session, datetime(2026, 6, 24, 13, 40))
        _pull(session, datetime(2026, 6, 24, 14, 0))
    warned = _warnings(caplog)
    assert len(warned) == 1
    assert (
        "no NAV for FAKEX on 2026-06-23: yfinance empty, Tiingo not tried (no token)" in (warned[0])
    )


def test_nav_fund_with_the_canary_cap_spent_warns_once(
    session: Session, yfinance: dict, monkeypatch: pytest.MonkeyPatch, caplog
) -> None:
    _instrument(session, "FAKEX", "mutual_fund", _MON)
    state = state_repo.load(session, _TUE_EVENING)
    state.canary_count_today = 8
    state_repo.save(session, state)
    session.flush()

    @contextlib.contextmanager
    def _same_session():
        yield session

    monkeypatch.setattr("investment_dashboard.db.ledger_session_scope", _same_session)
    monkeypatch.setattr(prices_service, "_resolve_tiingo_token", lambda: "tok")

    def _no_call(*_a, **_k):
        raise AssertionError("the canary cap is spent: Tiingo must not be called")

    monkeypatch.setattr(wiring.tiingo_client, "fetch_closes", _no_call)
    with caplog.at_level(logging.INFO, logger=_PULL_LOGGER):
        # 18:00 and 18:10 New York, before the next-morning deadline.
        _pull(session, _TUE_EVENING)
        _pull(session, _TUE_EVENING + timedelta(minutes=10))
    warned = _warnings(caplog)
    assert len(warned) == 1
    assert (
        "no NAV for FAKEX on 2026-06-23: yfinance empty, "
        "Tiingo not tried (daily canary cap reached); last close 2026-06-22"
    ) in warned[0]


def test_money_market_fund_never_warns(
    session: Session, yfinance: dict, caplog: pytest.LogCaptureFixture
) -> None:
    _instrument(session, "VMFXX", "mutual_fund", None)
    _instrument(session, "MMKT", "mutual_fund", None, name="Some Money Market Fund")
    with caplog.at_level(logging.INFO, logger=_PULL_LOGGER):
        _pull(session, _TUE_EVENING)
        _pull(session, datetime(2026, 6, 24, 14, 0))
    assert _warnings(caplog) == []


def test_weekend_and_holiday_do_not_warn(
    session: Session, yfinance: dict, caplog: pytest.LogCaptureFixture
) -> None:
    _instrument(session, "VTI", "etf", date(2026, 6, 18))  # Thursday before Juneteenth
    _instrument(session, "FAKEX", "mutual_fund", date(2026, 6, 18))
    with caplog.at_level(logging.INFO, logger=_PULL_LOGGER):
        # Juneteenth (Friday 2026-06-19, NYSE closed) evening, then Saturday and Sunday.
        _pull(session, datetime(2026, 6, 19, 22, 0))
        _pull(session, datetime(2026, 6, 20, 16, 0))
        _pull(session, datetime(2026, 6, 21, 16, 0))
    assert _warnings(caplog) == []


# --------------------------------------------------------------------------- #
# Domain level
# --------------------------------------------------------------------------- #
def test_expected_session_skips_weekends_holidays_and_the_settling_grace() -> None:
    sat = datetime(2026, 6, 20, 16, 0, tzinfo=UTC)
    assert missing_close.expected_session(sat, is_nav=False, native_currency="USD") == date(
        2026, 6, 18
    )
    just_closed = datetime(2026, 6, 23, 20, 10, tzinfo=UTC)  # 16:10 New York
    assert missing_close.expected_session(just_closed, is_nav=False, native_currency="USD") == date(
        2026, 6, 22
    )
    assert missing_close.expected_session(just_closed, is_nav=True, native_currency="USD") == _TUE
    # Another exchange's calendar is not modelled: one session of slack.
    assert missing_close.expected_session(
        _TUE_EVENING.replace(tzinfo=UTC), is_nav=False, native_currency="EUR"
    ) == date(2026, 6, 22)


def test_nav_overdue_by_deadline_or_canary_cap() -> None:
    before = datetime(2026, 6, 24, 13, 0, tzinfo=UTC)  # 09:00 New York
    after = datetime(2026, 6, 24, 13, 30, tzinfo=UTC)  # 09:30 New York
    assert not missing_close.nav_overdue(_TUE, before, nav_wait=None)
    assert missing_close.nav_overdue(_TUE, after, nav_wait=None)
    assert missing_close.nav_overdue(_TUE, before, nav_wait=missing_close.CANARY_CAP_REASON)
    assert not missing_close.nav_overdue(_TUE, before, nav_wait="within canary cooldown")


def test_review_dedupes_and_recovers_symbols_that_are_no_longer_due() -> None:
    check = missing_close.CloseCheck(
        instrument_id=1,
        label="VTI",
        is_nav=False,
        session=_TUE,
        held=_MON,
        overdue=True,
        providers="yfinance empty, Tiingo not tried (no token)",
    )
    state, warn, rec = missing_close.review({}, [check], {1: _MON})
    assert warn == [check]
    assert rec == []
    state, warn, rec = missing_close.review(state, [check], {1: _MON})
    assert warn == []
    assert rec == []
    # Not due any more (a manual pull fixed it): recovery still logged once.
    state, warn, rec = missing_close.review(state, [], {1: _TUE})
    assert warn == []
    assert len(rec) == 1
    assert state == {}
    assert missing_close.recovery_line(rec[0]) == (
        "close recovered for VTI: 2026-06-23 is in (last close 2026-06-23)"
    )
    not_overdue = missing_close.CloseCheck(
        instrument_id=2,
        label="FAKEX",
        is_nav=True,
        session=_TUE,
        held=None,
        overdue=False,
        providers="",
    )
    assert missing_close.review({}, [not_overdue], {})[1] == []
