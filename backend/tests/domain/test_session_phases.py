"""7.5.0: the 23/5 session phases (labels only; money stays on the regular session)."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from itertools import pairwise
from zoneinfo import ZoneInfo

from hypothesis import assume, given, settings
from hypothesis import strategies as st

from investment_dashboard.domain import market_hours as mh
from investment_dashboard.domain.market_hours import SessionPhase as P

NY = ZoneInfo("America/New_York")


def et(y: int, mo: int, d: int, h: int = 0, mi: int = 0) -> datetime:
    return datetime(y, mo, d, h, mi, tzinfo=NY)


def phase(*args: int) -> P:
    return mh.session_at(et(*args)).phase


# ---- golden values, worked by hand --------------------------------------------------


def test_the_first_night_session_starts_sunday_9pm() -> None:
    assert phase(2026, 12, 6, 20, 59) == P.WEEKEND
    assert phase(2026, 12, 6, 21, 0) == P.OVERNIGHT
    info = mh.session_at(et(2026, 12, 6, 21, 0))
    assert info.phase_ends_at == et(2026, 12, 7, 4, 0).astimezone(UTC)
    assert info.next_open == et(2026, 12, 7, 9, 30).astimezone(UTC)
    assert info.next_close == et(2026, 12, 7, 16, 0).astimezone(UTC)
    assert info.last_settled_session_date == date(2026, 12, 4)


def test_a_monday_after_launch_walks_every_phase() -> None:
    assert phase(2026, 12, 7, 3, 59) == P.OVERNIGHT
    assert phase(2026, 12, 7, 4, 0) == P.PRE
    assert phase(2026, 12, 7, 9, 29) == P.PRE
    assert phase(2026, 12, 7, 9, 30) == P.REGULAR
    assert phase(2026, 12, 7, 15, 59) == P.REGULAR
    assert phase(2026, 12, 7, 16, 0) == P.POST
    assert phase(2026, 12, 7, 19, 59) == P.POST
    assert phase(2026, 12, 7, 20, 0) == P.BREAK
    assert phase(2026, 12, 7, 20, 59) == P.BREAK
    assert phase(2026, 12, 7, 21, 0) == P.OVERNIGHT


def test_friday_evening_is_the_weekend_until_sunday_9pm() -> None:
    assert phase(2026, 12, 11, 19, 59) == P.POST
    assert phase(2026, 12, 11, 20, 0) == P.WEEKEND
    assert phase(2026, 12, 12, 12, 0) == P.WEEKEND
    info = mh.session_at(et(2026, 12, 11, 22, 0))
    assert info.phase_ends_at == et(2026, 12, 13, 21, 0).astimezone(UTC)


def test_before_the_launch_there_is_no_overnight() -> None:
    assert phase(2026, 12, 1, 3, 0) == P.CLOSED  # a Monday-night span, 30 Nov 20:00 on
    assert phase(2026, 11, 30, 22, 0) == P.CLOSED
    assert phase(2026, 12, 2, 4, 0) == P.PRE
    assert phase(2026, 12, 6, 12, 0) == P.WEEKEND


def test_half_day_christmas_eve_then_christmas() -> None:
    assert phase(2026, 12, 24, 9, 30) == P.REGULAR
    assert phase(2026, 12, 24, 12, 59) == P.REGULAR
    assert phase(2026, 12, 24, 13, 0) == P.BREAK  # no late session assumed
    assert phase(2026, 12, 24, 20, 30) == P.HOLIDAY  # the evening before the holiday
    assert phase(2026, 12, 25, 12, 0) == P.HOLIDAY
    assert phase(2026, 12, 25, 20, 0) == P.WEEKEND  # a Friday holiday: weekend from 20:00
    assert phase(2026, 12, 27, 21, 0) == P.OVERNIGHT
    info = mh.session_at(et(2026, 12, 25, 12, 0))
    assert info.phase_ends_at == et(2026, 12, 25, 20, 0).astimezone(UTC)
    assert info.last_settled_session_date == date(2026, 12, 24)


def test_a_midweek_holiday_is_a_long_overnight_then_the_night_session() -> None:
    # Thanksgiving, Thu 26 Nov 2026: pre-launch hours, holiday runs to Friday 04:00.
    info = mh.session_at(et(2026, 11, 26, 12, 0))
    assert info.phase == P.HOLIDAY
    assert info.phase_ends_at == et(2026, 11, 27, 4, 0).astimezone(UTC)
    # Monday 2027-01-18 (MLK): the night session starts on the holiday itself ...
    assert mh.session_at(et(2027, 1, 18, 12, 0)).phase == P.HOLIDAY
    assert mh.session_at(et(2027, 1, 18, 21, 0)).phase == P.OVERNIGHT
    assert mh.session_at(et(2027, 1, 17, 22, 0)).phase == P.WEEKEND  # Sunday before: no night
    # ... or, with the flag off, only at the next pre-market.
    off = mh.session_at(et(2027, 1, 18, 22, 0), holiday_evening_overnight=False)
    assert off.phase == P.HOLIDAY
    assert off.phase_ends_at == et(2027, 1, 19, 4, 0).astimezone(UTC)


# ---- properties ---------------------------------------------------------------------

_moments = st.datetimes(min_value=datetime(2026, 1, 1), max_value=datetime(2029, 12, 20))


@settings(max_examples=300, deadline=None)
@given(_moments)
def test_regular_phase_is_exactly_the_open_market(naive: datetime) -> None:
    at = naive.replace(tzinfo=UTC)
    info = mh.session_at(at)
    assert (info.phase == P.REGULAR) == mh.is_us_market_open(at)
    assert info.phase_ends_at > at


@settings(max_examples=300, deadline=None)
@given(_moments)
def test_phases_tile_without_gaps_or_overlaps(naive: datetime) -> None:
    at = naive.replace(tzinfo=UTC)
    info = mh.session_at(at)
    end = info.phase_ends_at
    assert mh.session_at(end - timedelta(microseconds=1)).phase == info.phase
    after = mh.session_at(end)
    assert after.phase != info.phase
    assert after.phase_ends_at > end


@settings(max_examples=200, deadline=None)
@given(_moments)
def test_boundaries_come_from_the_calendar(naive: datetime) -> None:
    at = naive.replace(tzinfo=UTC)
    info = mh.session_at(at)
    assert info.next_open == mh.next_session_open(at)
    assert info.next_close == mh.next_session_close(at)
    assert info.last_settled_session_date == mh.latest_settled_session_date(at)
    local_close = info.next_close.astimezone(NY)
    day = local_close.date()
    assert mh.is_trading_day(day)
    assert local_close.time() == mh.session_close(day)
    if info.phase == P.HOLIDAY:  # a holiday span never sits on a weekend
        assert at.astimezone(NY).weekday() < 5 or info.phase_ends_at.astimezone(NY).weekday() < 5


def test_freshness_payload_carries_the_phase() -> None:
    from investment_dashboard.readmodels.overview import _freshness

    block = _freshness({}, now=et(2026, 12, 7, 22, 0).astimezone(UTC))
    assert block["phase"] == "overnight"
    assert block["phase_ends_at"] == et(2026, 12, 8, 4, 0).astimezone(UTC).isoformat()
    assert block["next_open"] == block["next_open_at"]
    assert block["next_close"] == block["next_close_at"]
    assert block["market_state"] == "closed"


def test_phase_spans_tile_the_closed_stretch() -> None:
    start, end = et(2026, 12, 7, 16, 0), et(2026, 12, 8, 9, 30)
    spans = mh.phase_spans(start, end)
    assert [p for p, _, _ in spans] == [P.POST, P.BREAK, P.OVERNIGHT, P.PRE]
    assert spans[0][1] == start.astimezone(UTC)
    assert spans[-1][2] == end.astimezone(UTC)
    assert all(a[2] == b[1] for a, b in pairwise(spans))
    # a long weekend: Friday 16:00 to Tuesday 09:30 over the Monday holiday (MLK 2027)
    weekend = mh.phase_spans(et(2027, 1, 15, 16, 0), et(2027, 1, 19, 9, 30))
    assert [p for p, _, _ in weekend] == [P.POST, P.WEEKEND, P.HOLIDAY, P.OVERNIGHT, P.PRE]


@settings(max_examples=150, deadline=None)
@given(_moments)
def test_phase_spans_tile_every_closed_stretch(naive: datetime) -> None:
    at = naive.replace(tzinfo=UTC)
    assume(not mh.is_us_market_open(at))
    start, end = mh.last_session_close(at), mh.next_session_open(at)
    spans = mh.phase_spans(start, end)
    assert spans[0][1] == start
    assert spans[-1][2] == end
    assert all(a[2] == b[1] and a[0] != b[0] for a, b in pairwise(spans))
    assert not any(p == P.REGULAR for p, _, _ in spans)
