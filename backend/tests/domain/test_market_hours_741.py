"""7.4.1: market holidays and half days, FX on a US holiday, and the close-write guard."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from hypothesis import given
from hypothesis import strategies as st

from investment_dashboard.domain import market_hours as mh
from investment_dashboard.services import live_bus

NY = ZoneInfo("America/New_York")
THANKSGIVING = date(2026, 11, 26)  # Thursday, a full-day holiday
BLACK_FRIDAY = date(2026, 11, 27)  # half day, closes 13:00 ET


def et(y: int, mo: int, d: int, h: int = 0, mi: int = 0) -> datetime:
    return datetime(y, mo, d, h, mi, tzinfo=NY)


# ---- a market holiday reads like one long overnight ---------------------------------


def test_holiday_keeps_the_last_session_and_waits_for_the_next(market_clock) -> None:  # type: ignore[no-untyped-def]
    now = market_clock(et(2026, 11, 26, 12, 0))
    assert live_bus.market_state(now) == "holiday"
    assert not mh.is_us_market_open(now)
    # The summary keeps Wednesday's session: the last close is its 16:00, the next open Friday.
    assert mh.last_session_close(now) == et(2026, 11, 25, 16, 0).astimezone(UTC)
    assert mh.latest_settled_session_date(now) == date(2026, 11, 25)
    assert mh.next_session_open(now) == et(2026, 11, 27, 9, 30).astimezone(UTC)
    assert mh.current_session_open(now) is None


def test_holiday_label_lasts_the_whole_day_and_ends_at_midnight(market_clock) -> None:  # type: ignore[no-untyped-def]
    for hour in (0, 3, 9, 12, 16, 23):
        now = market_clock(et(2026, 11, 26, hour, 5))
        assert live_bus.market_state(now) == "holiday", hour
    assert live_bus.market_state(market_clock(et(2026, 11, 27, 0, 5))) == "closed"
    assert live_bus.market_state(market_clock(et(2026, 11, 25, 22, 0))) == "closed"


def test_fx_keeps_trading_through_a_us_holiday(market_clock) -> None:  # type: ignore[no-untyped-def]
    now = market_clock(et(2026, 11, 26, 12, 0))
    assert mh.is_us_market_holiday_at(now)
    assert mh.is_forex_market_open(now)
    # FX is shut only in its own weekend window (Friday 17:00 ET to Sunday 17:00 ET).
    assert not mh.is_forex_market_open(et(2026, 11, 27, 17, 0))
    assert not mh.is_forex_market_open(et(2026, 11, 28, 12, 0))
    assert mh.is_forex_market_open(et(2026, 11, 29, 17, 0))


def test_named_moments_holiday_and_halfday(market_clock) -> None:  # type: ignore[no-untyped-def]
    holiday = market_clock("holiday")
    assert mh.is_us_market_holiday_at(holiday)
    assert holiday.astimezone(NY).weekday() < 5
    assert live_bus.market_state(holiday) == "holiday"
    half = market_clock("halfday")
    assert mh.is_early_close_day(half.astimezone(NY).date())
    assert mh.is_us_market_open(half)
    assert live_bus.market_state(half) == "open"
    assert mh.next_session_close(half).astimezone(NY).hour == 13


def test_half_day_closes_at_one(market_clock) -> None:  # type: ignore[no-untyped-def]
    assert mh.is_us_market_open(et(2026, 11, 27, 12, 59))
    assert not mh.is_us_market_open(et(2026, 11, 27, 13, 0))
    assert mh.latest_settled_session_date(et(2026, 11, 27, 13, 1)) == BLACK_FRIDAY
    assert mh.latest_settled_session_date(et(2026, 11, 27, 12, 0)) == date(2026, 11, 25)
    now = market_clock(et(2026, 11, 27, 14, 0))
    assert live_bus.market_state(now) == "closed"
    assert mh.last_session_close(now) == et(2026, 11, 27, 13, 0).astimezone(UTC)


@given(
    st.integers(min_value=0, max_value=23),
    st.integers(min_value=0, max_value=59),
    st.sampled_from([date(2026, 11, 26), date(2027, 1, 1), date(2026, 12, 25), date(2027, 5, 31)]),
)
def test_weekday_holiday_is_never_open_never_settled_and_fx_open(
    hour: int, minute: int, day: date
) -> None:
    now = datetime(day.year, day.month, day.day, hour, minute, tzinfo=NY)
    assert mh.is_us_market_holiday(day)
    assert not mh.is_us_market_open(now)
    assert not mh.is_trading_day(day)
    assert mh.latest_settled_session_date(now) < day
    assert mh.last_session_close(now).astimezone(NY).date() < day
    assert mh.next_session_open(now).astimezone(NY).date() > day
    # FX trades on every US holiday here (none falls in its Friday 17:00 to Sunday 17:00 window).
    assert mh.is_forex_market_open(now) == (now.weekday() != 4 or now.hour < 17)


# ---- the close-write guard ----------------------------------------------------------


def test_regular_session_quote_window() -> None:
    assert mh.is_regular_session_quote(et(2026, 11, 24, 9, 30))
    assert mh.is_regular_session_quote(et(2026, 11, 24, 16, 0))
    assert mh.is_regular_session_quote(et(2026, 11, 24, 16, 4))
    assert not mh.is_regular_session_quote(et(2026, 11, 24, 16, 6))
    assert not mh.is_regular_session_quote(et(2026, 11, 24, 21, 30))  # a night session print
    assert not mh.is_regular_session_quote(et(2026, 11, 24, 8, 0))  # pre-market
    assert not mh.is_regular_session_quote(et(2026, 11, 28, 12, 0))  # Saturday
    assert not mh.is_regular_session_quote(et(2026, 11, 26, 12, 0))  # holiday
    assert mh.is_regular_session_quote(et(2026, 11, 27, 13, 3))  # half day: 13:00 + grace
    assert not mh.is_regular_session_quote(et(2026, 11, 27, 15, 0))


def test_golden_guard_next_day_bar_at_2130_keeps_the_official_close() -> None:
    now = et(2026, 11, 24, 21, 30)
    closes = {date(2026, 11, 24): Decimal("101.75"), date(2026, 11, 25): Decimal("103.50")}
    kept = mh.guard_daily_closes(closes, now=now, quote_time=now)
    assert kept == {}  # the day's own bar came with an overnight quote time: not a close either
    official = mh.guard_daily_closes(closes, now=now, quote_time=et(2026, 11, 24, 16, 0))
    assert official == {
        date(2026, 11, 24): Decimal("101.75")
    }  # next-day bar dropped, regular quote kept


def test_guard_allows_today_only_while_the_session_is_open() -> None:
    today = date(2026, 11, 24)
    closes = {today: Decimal("100")}
    assert (
        mh.guard_daily_closes(
            closes, now=et(2026, 11, 24, 11, 0), quote_time=et(2026, 11, 24, 11, 0)
        )
        == closes
    )
    assert mh.guard_daily_closes(closes, now=et(2026, 11, 24, 8, 0)) == {}  # before the open
    assert (
        mh.guard_daily_closes(closes, now=et(2026, 11, 24, 16, 1)) == closes
    )  # settled at the bell


@given(
    st.datetimes(min_value=datetime(2026, 1, 1), max_value=datetime(2028, 12, 31)),
    st.lists(st.integers(min_value=-10, max_value=10), max_size=8),
    st.one_of(st.none(), st.integers(min_value=-40, max_value=40)),
)
def test_guard_never_keeps_a_bar_after_the_settled_session(
    naive: datetime, offsets: list[int], quote_offset_hours: int | None
) -> None:
    now = naive.replace(tzinfo=NY)
    anchor = now.date()
    closes = {anchor + timedelta(days=o): Decimal(100 + o) for o in offsets}
    quote = None if quote_offset_hours is None else now + timedelta(hours=quote_offset_hours)
    kept = mh.guard_daily_closes(closes, now=now, quote_time=quote)
    assert set(kept) <= set(closes)
    settled = mh.latest_settled_session_date(now)
    for d in kept:
        assert d <= settled or (mh.is_us_market_open(now) and d == mh.exchange_today(now))
    if quote is not None and not mh.is_regular_session_quote(quote):
        assert quote.astimezone(NY).date() not in kept
