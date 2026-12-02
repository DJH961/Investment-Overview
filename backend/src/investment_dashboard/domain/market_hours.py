"""Lightweight US-equity market-clock helper.

The dashboard's *Daily Growth* card wants to tell two situations apart:

* the **regular trading session is open right now** — prices and FX are moving
  intraday, so the card shows a live, time-stamped figure ("as of 15:42"); and
* the **session is closed** — the most recent print is a settled close, so the
  card pins to that date instead.

This helper models the New York Stock Exchange's *regular* weekday session,
09:30–16:00 America/New_York, **and** the full-day NYSE market holidays (so a
stale carried-forward close on a holiday is never dressed up as a live,
time-stamped figure). The holiday calendar is computed, not table-driven, so it
keeps the module dependency-free while staying correct for any year — it mirrors
the browser companion's ``web/src/market-hours.ts``. Half-day early closes
(13:00 ET) come from the explicit table :data:`EARLY_CLOSE_DAYS`, and every
"when does the session end" question goes through :func:`session_close`.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta, tzinfo
from decimal import Decimal
from enum import StrEnum
from functools import lru_cache
from zoneinfo import ZoneInfo

from investment_dashboard.domain import clock

#: The exchange whose regular session defines "the market is open" for the
#: dashboard. The portfolio is US-equity heavy, so NYSE/Nasdaq hours are the
#: relevant clock for intraday vs. settled wording.
_MARKET_TZ = ZoneInfo("America/New_York")
#: The exchange time zone (public alias).
MARKET_TZ = _MARKET_TZ

#: Regular cash session bounds (local exchange time). Half days close at
#: :data:`_EARLY_CLOSE` instead (see :data:`EARLY_CLOSE_DAYS`).
_OPEN = time(9, 30)
_CLOSE = time(16, 0)

#: Clock time (ET) of an NYSE half-day ("early close") session.
_EARLY_CLOSE = time(13, 0)

#: NYSE early-close (13:00 ET) sessions, listed explicitly per year and never
#: derived: the 3 July rule depends on where 4 July falls (no half day when 3 July
#: is itself the observed holiday or a weekend), and the 24 December one on where
#: Christmas falls. Checked against the NYSE holiday calendar; extend the table
#: each year (a missing year simply means "no half days known", i.e. 16:00).
EARLY_CLOSE_DAYS: frozenset[date] = frozenset(
    {
        # 2026: 3 Jul is the observed Independence Day (full holiday).
        date(2026, 11, 27),  # day after Thanksgiving
        date(2026, 12, 24),  # Christmas Eve (Thu)
        # 2027: 3 Jul is a Saturday; 24 Dec is the observed Christmas (full holiday).
        date(2027, 11, 26),  # day after Thanksgiving
        # 2028: 24 Dec is a Sunday.
        date(2028, 7, 3),  # Mon before Independence Day
        date(2028, 11, 24),  # day after Thanksgiving
        # 2029
        date(2029, 7, 3),  # Tue before Independence Day
        date(2029, 11, 23),  # day after Thanksgiving
        date(2029, 12, 24),  # Christmas Eve (Mon)
    }
)

#: ``datetime.weekday()`` returns 5/6 for Saturday/Sunday (Mon=0 … Sun=6).
_SATURDAY = 5
_FRIDAY = 4
_SUNDAY = 6

#: Spot-FX (forex) weekly boundary: the market closes Friday 17:00 ET and reopens
#: Sunday 17:00 ET, dark only across the weekend. Unlike the NYSE daily session,
#: forex trades nearly 24×5, so the EUR→USD spot that values the (USD-booked) book
#: is only genuinely live inside that window — over the weekend it sits frozen at
#: Friday's close. Mirrors the browser companion's ``FOREX_BOUNDARY_MINUTES``.
_FOREX_REOPEN = time(17, 0)

#: How recently a fresh price must have been pulled for a same-day figure to be
#: called *live* (rather than merely settled-today) while the market is open.
#: Stocks and ETFs are pulled about once a minute, so 2.5 minutes allows one
#: missed pull plus the pull's own duration. Anything older is not live: a price
#: from several minutes ago must never be labelled "Live". Shared by the header
#: chip, the per-row "As Of" badge and the Daily Growth caption so all three agree.
LIVE_PRICE_WINDOW_SECONDS = 150.0

#: How old the *price itself* (the provider's market time: when the quote was
#: struck on the exchange) may be for the figures to count as live. A pull can
#: succeed while the provider keeps serving a frozen quote (seen 2026-11-05:
#: yfinance served the same prices for 100 minutes), so a recent pull alone is
#: not enough.
QUOTE_LIVE_MAX_AGE_SECONDS = 150.0

#: Clock skew tolerated between the provider's market time and our clock: a quote
#: stamped a little "in the future" is still current, not invalid.
_CLOCK_SKEW_SECONDS = 60.0


def feed_is_fresh(
    last_update_at: datetime | None,
    now: datetime | None,
    *,
    window_seconds: float = LIVE_PRICE_WINDOW_SECONDS,
) -> bool:
    """Whether a price pulled at ``last_update_at`` is still fresh enough to be live.

    Returns ``True`` only when a fresh price actually landed within
    ``window_seconds`` of ``now`` — i.e. we can genuinely access live data right
    now. ``now=None`` means "no clock to judge against", so the check is skipped
    (the caller keeps its non-recency behaviour); ``last_update_at=None`` means we
    have no evidence of a recent pull, so the feed is **not** considered live.

    Both instants may be naive (interpreted as UTC) or timezone-aware; they are
    normalised before comparison so a naive cache timestamp and an aware ``now``
    compare correctly.
    """
    if now is None:
        return True
    if last_update_at is None:
        return False
    updated = (
        last_update_at.replace(tzinfo=UTC) if last_update_at.tzinfo is None else last_update_at
    )
    current = now.replace(tzinfo=UTC) if now.tzinfo is None else now
    age = (current - updated).total_seconds()
    return 0 <= age <= window_seconds


def is_live_now(
    *,
    market_open: bool,
    last_update_at: datetime | None,
    now: datetime,
    window_seconds: float = LIVE_PRICE_WINDOW_SECONDS,
    price_market_at: datetime | None = None,
    feed_stalled: bool = False,
    quote_max_age_seconds: float = QUOTE_LIVE_MAX_AGE_SECONDS,
) -> bool:
    """Whether the figures on screen are genuinely *live* right now.

    Live only when the market is open, a pull landed within ``window_seconds``,
    the newest price is itself recent (``price_market_at``, the provider's market
    time, within :data:`QUOTE_LIVE_MAX_AGE_SECONDS`; skipped when unknown) and
    the feed is not known to be serving frozen quotes (``feed_stalled``). Outside
    the session, or once prices go stale, the figures are settled ("prices as
    of ..."), not live. Shared by the header chip and the v6 API freshness block.
    """
    if not market_open or feed_stalled:
        return False
    if not feed_is_fresh(last_update_at, now, window_seconds=window_seconds):
        return False
    if price_market_at is None:
        return True
    # The provider's clock, not ours: a quote stamped a little ahead is current.
    struck = (
        price_market_at.replace(tzinfo=UTC) if price_market_at.tzinfo is None else price_market_at
    )
    current = now.replace(tzinfo=UTC) if now.tzinfo is None else now
    age = (current - struck).total_seconds()
    return -_CLOCK_SKEW_SECONDS <= age <= quote_max_age_seconds


def _observed(holiday: date) -> date:
    """The weekday the market is actually closed for a fixed-date ``holiday``.

    The NYSE observes a Saturday holiday on the preceding Friday and a Sunday
    holiday on the following Monday; any other weekday is observed on the day
    itself.
    """
    weekday = holiday.weekday()
    if weekday == _SATURDAY:  # Saturday → observed Friday.
        return holiday - timedelta(days=1)
    if weekday == _SATURDAY + 1:  # Sunday → observed Monday.
        return holiday + timedelta(days=1)
    return holiday


def _nth_weekday(year: int, month: int, weekday: int, nth: int) -> date:
    """The ``nth`` ``weekday`` (Mon=0 … Sun=6) of ``month`` in ``year``."""
    first = date(year, month, 1)
    offset = (weekday - first.weekday()) % 7
    return first + timedelta(days=offset + (nth - 1) * 7)


def _last_weekday(year: int, month: int, weekday: int) -> date:
    """The last ``weekday`` (Mon=0 … Sun=6) of ``month`` in ``year``."""
    next_month = date(year + (month == 12), (month % 12) + 1, 1)
    last_day = next_month - timedelta(days=1)
    offset = (last_day.weekday() - weekday) % 7
    return last_day - timedelta(days=offset)


def _easter_sunday(year: int) -> date:
    """Easter Sunday for ``year`` (anonymous Gregorian computus)."""
    a = year % 19
    b, c = divmod(year, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    ell = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * ell) // 451
    month, day = divmod(h + ell - 7 * m + 114, 31)
    return date(year, month, day + 1)


def _holidays_for_year(year: int) -> frozenset[date]:
    """The set of full-day NYSE market holidays observed in ``year``."""
    holidays = {
        _observed(date(year, 1, 1)),  # New Year's Day
        _nth_weekday(year, 1, 0, 3),  # MLK Day — 3rd Monday of January
        _nth_weekday(year, 2, 0, 3),  # Washington's Birthday — 3rd Monday of February
        _easter_sunday(year) - timedelta(days=2),  # Good Friday
        _last_weekday(year, 5, 0),  # Memorial Day — last Monday of May
        _observed(date(year, 7, 4)),  # Independence Day
        _nth_weekday(year, 9, 0, 1),  # Labor Day — 1st Monday of September
        _nth_weekday(year, 11, 3, 4),  # Thanksgiving — 4th Thursday of November
        _observed(date(year, 12, 25)),  # Christmas Day
    }
    if year >= 2022:  # Juneteenth — an NYSE holiday from 2022.
        holidays.add(_observed(date(year, 6, 19)))
    # New Year's Day of the *next* year is observed on 31 Dec when 1 Jan is a
    # Saturday, so it lands back in this year — include it so that day reads as a
    # holiday too (a refinement over the per-year web calendar).
    next_new_year = _observed(date(year + 1, 1, 1))
    if next_new_year.year == year:
        holidays.add(next_new_year)
    return frozenset(holidays)


def is_us_market_holiday(day: date) -> bool:
    """Return ``True`` when ``day`` is a full-day NYSE market holiday.

    Half-day early closes are **not** treated as holidays (see the module
    docstring); the market is genuinely open on those days, just for a shorter
    session.
    """
    return day in _holidays_for_year(day.year)


def is_early_close_day(day: date) -> bool:
    """Return ``True`` when ``day`` is an NYSE half-day session (13:00 ET close)."""
    return day in EARLY_CLOSE_DAYS


def session_close(day: date) -> time:
    """The exchange-local clock time the regular session ends on ``day``.

    13:00 ET on a half day (:data:`EARLY_CLOSE_DAYS`), else 16:00 ET. It does not
    say whether ``day`` trades at all (see :func:`is_trading_day`).
    """
    return _EARLY_CLOSE if day in EARLY_CLOSE_DAYS else _CLOSE


def is_trading_day(day: date) -> bool:
    """Return ``True`` when ``day`` is a regular NYSE trading session.

    A trading day is any weekday (Mon–Fri) that is not a full-day market
    holiday. Half-day early closes still count as trading days (the market is
    genuinely open, just for a shorter session — see :func:`is_us_market_holiday`).

    Charts use this to drop non-trading days from value-over-time series: their
    plotted value is only the prior session's close carried forward, so they add
    flat, meaningless steps. Skipping them lets the line's own smoothing bridge
    the gap instead.
    """
    return day.weekday() < _SATURDAY and not is_us_market_holiday(day)


def is_us_market_holiday_at(now: datetime | None = None) -> bool:
    """Return ``True`` when ``now`` falls on a full-day NYSE market holiday.

    The instant-aware companion of :func:`is_us_market_holiday` (which takes a bare
    ``date``): it resolves ``now`` to the exchange-local (New York) calendar date
    first, so it is correct regardless of the caller's timezone. Mirrors the browser
    companion's ``isUsMarketHoliday(now)``. The currency box uses it to tell a
    **US-only market holiday** (the NYSE is shut but spot-FX still trades, e.g. 4th
    of July) apart from the forex weekend close, so the holiday keeps its "Market
    holiday" wording while the weekend gets the frozen-Friday view.

    ``now`` defaults to the current instant (UTC). It may be naive (interpreted as
    exchange time) or timezone-aware (converted to exchange time first).
    """
    if now is None:
        now = clock.now()
    local = now.astimezone(_MARKET_TZ) if now.tzinfo is not None else now
    return is_us_market_holiday(local.date())


def is_us_trading_day(now: datetime | None = None) -> bool:
    """Return ``True`` when ``now`` falls on a regular NYSE trading day.

    The instant-aware companion of :func:`is_trading_day`: it resolves ``now`` to
    the exchange-local (New York) calendar date first, so it is correct regardless
    of the caller's timezone and stays ``True`` overnight and after-hours on a
    trading day — only weekends and full-day holidays read ``False``. The Overview
    uses it to tell a genuine *non-market day* (no session at all, so "today" is
    purely the overnight FX drift) apart from a trading day that merely happens to
    be shut right now.

    ``now`` defaults to the current instant (UTC). It may be naive (interpreted as
    exchange time) or timezone-aware (converted to exchange time first).
    """
    if now is None:
        now = clock.now()
    local = now.astimezone(_MARKET_TZ) if now.tzinfo is not None else now
    return is_trading_day(local.date())


def is_us_market_open(now: datetime | None = None) -> bool:
    """Return ``True`` when the NYSE regular session is open at ``now``.

    ``now`` defaults to the current instant (UTC). It may be naive (interpreted
    as already being in exchange time) or timezone-aware (converted to exchange
    time first). Weekends **and** full-day market holidays are always closed, so
    a randomly-closed session (a holiday) is never mistaken for an open one;
    otherwise the regular 09:30–16:00 America/New_York window applies (13:00 on a
    half day, :func:`session_close`).
    """
    if now is None:
        now = clock.now()
    local = now.astimezone(_MARKET_TZ) if now.tzinfo is not None else now
    if local.weekday() >= _SATURDAY:
        return False
    if is_us_market_holiday(local.date()):
        return False
    return _OPEN <= local.time() < session_close(local.date())


def latest_settled_session_date(now: datetime | None = None) -> date:
    """The exchange date of the most recent NYSE session whose close has passed.

    Holiday-aware (unlike :func:`previous_trading_day`): today counts only once
    its close (16:00 America/New_York, 13:00 on a half day) is in the past, otherwise the date rolls
    back over weekends and full-day market holidays to the prior trading day.
    This is "the close we should already be holding" — the desktop mirror of the
    browser companion's ``latestSettledSessionDate`` — used to decide whether a
    cached price is current enough that the feed needn't be polled again.

    ``now`` defaults to the current instant (UTC). It may be naive (interpreted
    as exchange time) or timezone-aware (converted to exchange time first).
    """
    if now is None:
        now = clock.now()
    local = now.astimezone(_MARKET_TZ) if now.tzinfo is not None else now
    day = local.date()
    settled_today = (
        local.weekday() < _SATURDAY
        and not is_us_market_holiday(day)
        and local.time() >= session_close(day)
    )
    if settled_today:
        return day
    day -= timedelta(days=1)
    while day.weekday() >= _SATURDAY or is_us_market_holiday(day):
        day -= timedelta(days=1)
    return day


def exchange_today(now: datetime | None = None) -> date:
    """Today's **New-York exchange calendar** date — the one internal clock.

    The desktop's source of truth for "what trading day is it?" so a daily close
    is filed under the NYSE session date rather than the publisher's *local*
    calendar (``date.today()``). Those differ for a publisher far enough east/west
    of New York around the date roll: someone exporting at 01:00 in Europe is on
    the next local calendar day while New York is still on the prior session.
    Stamping the export on this date keeps the blob's ``analytics.curve`` on the
    same ET day grid the web companion buckets by (``web/src/compute.ts``
    ``todayIso`` / ``exchangeDate``), so the two never split a close across two
    days (``legacy/v5:docs/time_alignment_plan.md``).

    ``now`` defaults to the current instant (UTC). It may be naive (interpreted as
    exchange time already) or timezone-aware (converted to exchange time first).
    """
    if now is None:
        now = clock.now()
    local = now.astimezone(_MARKET_TZ) if now.tzinfo is not None else now
    return local.date()


def previous_trading_day(today: date) -> date:
    """The most recent weekday strictly *before* ``today``.

    A dependency-free stand-in for "the last settled trading session" — like
    :func:`is_us_market_open` it models only the weekly Mon–Fri rhythm and
    ignores exchange holidays (see the module docstring). Saturday/Sunday roll
    back to Friday; any other weekday rolls back to the prior weekday.

    Used to tell a *genuinely* stale price (its newest close is more than one
    trading day behind, which usually means the provider is failing for that
    symbol) apart from one that is merely waiting on the next intraday refresh
    tick — the latter is normal overnight/at-weekend and must not be flagged.
    """
    day = today - timedelta(days=1)
    while day.weekday() >= _SATURDAY:
        day -= timedelta(days=1)
    return day


def trading_days_before(today: date, n: int) -> date:
    """The weekday that is ``n`` trading days strictly before ``today``.

    ``n == 1`` is exactly :func:`previous_trading_day`; larger ``n`` rolls back
    further, skipping weekends. Like the rest of this module it ignores exchange
    holidays, so callers that need to absorb a holiday (which leaves no settled
    print on a modelled "trading" day) add an extra day of grace on top.
    """
    if n <= 0:
        return today
    day = today
    for _ in range(n):
        day = previous_trading_day(day)
    return day


def regular_session_close(day: date, *, tz: tzinfo | None = None) -> datetime:
    """The NYSE regular-session close (16:00 America/New_York) on ``day``.

    Returns a timezone-aware instant marking "the last market action" of a
    settled trading day — the moment a same-day-but-closed price is *from*. When
    ``tz`` is given the instant is converted to that display timezone (so a CET
    user reads the 22:00 local close); otherwise it stays in exchange time.

    Holidays are ignored; half days close at 13:00 exchange time
    (:func:`session_close`), every other day at 16:00.
    """
    close = datetime.combine(day, session_close(day), tzinfo=_MARKET_TZ)
    return close.astimezone(tz) if tz is not None else close


def regular_session_open(day: date, *, tz: tzinfo | None = None) -> datetime:
    """The NYSE regular-session open (09:30 America/New_York) on ``day``.

    The open-side companion of :func:`regular_session_close`. Returns a
    timezone-aware instant; when ``tz`` is given it is converted to that display
    timezone, otherwise it stays in exchange time. Holidays and half-days are
    ignored (see the module docstring): the open is always modelled as 09:30
    exchange time.
    """
    open_ = datetime.combine(day, _OPEN, tzinfo=_MARKET_TZ)
    return open_.astimezone(tz) if tz is not None else open_


#: How long past the bell a quote still counts as the regular session's own print (the
#: closing auction stamps its trade a few seconds after the bell). Anything later is an
#: after-hours or overnight quote, never a close.
REGULAR_SESSION_GRACE = timedelta(minutes=5)


def is_regular_session_quote(at: datetime) -> bool:
    """``True`` when the instant ``at`` lies inside a regular session (open to close + grace).

    The session is the one of ``at``'s New York date: weekends and full-day holidays
    have none, a half day ends at 13:00. A quote stamped outside it (pre-market,
    after-hours, the US night sessions that start on 6 Dec 2026) is not a close.
    ``at`` may be naive (taken as UTC) or aware.
    """
    local = _aware_utc(at).astimezone(_MARKET_TZ)
    day = local.date()
    if not is_trading_day(day):
        return False
    return regular_session_open(day) <= local <= regular_session_close(day) + REGULAR_SESSION_GRACE


def may_store_close_for(day: date, now: datetime) -> bool:
    """May a daily close dated ``day`` be stored at ``now``?

    Only a settled session's date (``day`` up to :func:`latest_settled_session_date`)
    or today's date while today's regular session is open (the live quote of the
    day). A bar dated later (the next day's bar a night session starts on) is never
    a close, whatever its price.
    """
    at = _aware_utc(now)
    if day <= latest_settled_session_date(at):
        return True
    return is_us_market_open(at) and day == exchange_today(at)


def guard_daily_closes(
    closes: Mapping[date, Decimal], *, now: datetime, quote_time: datetime | None = None
) -> dict[date, Decimal]:
    """The daily closes that may be stored: no bar after the settled session, no off-session quote.

    Two rules, both for a US-listed market instrument (never for a NAV fund, whose
    print is published after the close by design: pass ``quote_time=None``):

    * a bar dated after the latest settled session (and not today's open session) is
      dropped (:func:`may_store_close_for`): the next-day bar a night session starts;
    * when the provider's quote time (``regularMarketTime``) is outside the regular
      session (:func:`is_regular_session_quote`), the bar of that quote's own date is
      dropped too: its price may be an after-hours or overnight print, not the close.
    """
    kept = {d: c for d, c in closes.items() if may_store_close_for(d, now)}
    if quote_time is not None and not is_regular_session_quote(quote_time):
        kept.pop(_aware_utc(quote_time).astimezone(_MARKET_TZ).date(), None)
    return kept


def is_forex_market_open(now: datetime | None = None) -> bool:
    """Return ``True`` when the spot-FX (forex) market is trading at ``now``.

    Unlike the NYSE *daily* session, forex trades nearly 24×5: it is open from
    **Sunday 17:00 ET** right through to **Friday 17:00 ET**, dark only across the
    weekend (all of Saturday, plus Friday evening and Sunday morning either side of
    it). The EUR→USD spot that values the (USD-booked) book is only genuinely live
    inside this window; over the weekend close the rate is frozen at Friday's close.

    The currency box uses this to stop dressing the frozen weekend quote up as
    "live" and instead present the whole Friday session view, frozen, with an
    explicit "Market closed · reopens Sun …" badge. Holiday / thin-liquidity
    sessions are deliberately not modelled — the weekend is the only ~48h window in
    which the spot sits frozen. Mirrors the browser companion's ``isForexMarketOpen``.

    ``now`` defaults to the current instant (UTC); naive instants are treated as
    exchange time, aware ones are converted to it first.
    """
    if now is None:
        now = clock.now()
    local = now.astimezone(_MARKET_TZ) if now.tzinfo is not None else now
    weekday = local.weekday()
    if weekday == _SATURDAY:
        return False
    if weekday == _FRIDAY and local.time() >= _FOREX_REOPEN:
        return False
    return not (weekday == _SUNDAY and local.time() < _FOREX_REOPEN)


def forex_market_reopen(now: datetime | None = None, *, tz: tzinfo | None = None) -> datetime:
    """The spot-FX market's **next** Sunday 17:00 ET reopen at or after ``now``.

    Only meaningful while the market is closed (see :func:`is_forex_market_open`);
    from inside the weekend close it resolves to the upcoming Sunday's reopen —
    today's reopen on a Sunday morning before 17:00 ET, else the next Sunday after a
    Friday-evening / Saturday close. Drives the calm "reopens Sun …" caption so the
    frozen weekend rate carries an explicit "back live at" stamp. Mirrors the
    browser companion's ``forexMarketReopenMs``.

    When ``tz`` is given the instant is converted to that display timezone (so the
    caption reads on the user's own clock); otherwise it stays in exchange time.
    """
    if now is None:
        now = clock.now()
    local = now.astimezone(_MARKET_TZ) if now.tzinfo is not None else now
    day = local.date()
    while day.weekday() != _SUNDAY:
        day += timedelta(days=1)
    reopen = datetime.combine(day, _FOREX_REOPEN, tzinfo=_MARKET_TZ)
    return reopen.astimezone(tz) if tz is not None else reopen


def last_forex_reopen(now: datetime | None = None) -> datetime:
    """The spot-FX market's **most recent** Sunday 17:00 ET reopen at or before ``now``.

    The backward-walking mirror of :func:`forex_market_reopen`. Only meaningful
    while the forex market is open, which guarantees a Sunday 17:00 ET boundary has
    already passed this week. The currency box uses it to tell a **weekend
    spill-over** (forex reopened Sunday but no US session has opened since — Sunday
    evening through Monday's 09:30 open) apart from a regular weekday overnight:
    when the last US session opened *before* this reopen, the only honest move is
    the single overnight drift since Friday's close. Mirrors the browser
    companion's ``lastForexReopenMs``.

    ``now`` defaults to the current instant (UTC); naive instants are treated as
    exchange time, aware ones are converted to it first. Returns an exchange-time
    instant.
    """
    if now is None:
        now = clock.now()
    local = now.astimezone(_MARKET_TZ) if now.tzinfo is not None else now
    day = local.date()
    while day.weekday() != _SUNDAY:
        day -= timedelta(days=1)
    return datetime.combine(day, _FOREX_REOPEN, tzinfo=_MARKET_TZ)


def last_forex_close(now: datetime | None = None) -> datetime:
    """The spot-FX market's **most recent** Friday 17:00 ET close at or before ``now``.

    Over the weekend nothing newer than the rate at this instant can exist, so a
    reading taken after it is final until the Sunday reopen (the scheduler uses
    this to skip weekend FX calls unless that reading is missing). Returns an
    exchange-time instant.
    """
    if now is None:
        now = clock.now()
    local = now.astimezone(_MARKET_TZ) if now.tzinfo is not None else now
    day = local.date()
    while day.weekday() != _FRIDAY:
        day -= timedelta(days=1)
    close = datetime.combine(day, _FOREX_REOPEN, tzinfo=_MARKET_TZ)
    if close > local.replace(tzinfo=_MARKET_TZ):
        close -= timedelta(days=7)  # a Friday before 17:00: last week's close
    return close


def _aware_utc(now: datetime) -> datetime:
    """``now`` as an aware UTC instant (a naive one is taken to be UTC)."""
    return now.replace(tzinfo=UTC) if now.tzinfo is None else now.astimezone(UTC)


def current_session_open(now: datetime) -> datetime | None:
    """The regular open (UTC) of the session trading at ``now``; ``None`` when shut."""
    at = _aware_utc(now)
    if not is_us_market_open(at):
        return None
    return regular_session_open(at.astimezone(_MARKET_TZ).date()).astimezone(UTC)


def next_session_open(now: datetime) -> datetime:
    """The first regular-session open (UTC) strictly after ``now``.

    Skips weekends and full-day holidays; the open is always 09:30 ET.
    """
    at = _aware_utc(now)
    day = at.astimezone(_MARKET_TZ).date()
    for _ in range(15):  # a long weekend plus slack; holidays never run that long
        if is_trading_day(day):
            opens = regular_session_open(day).astimezone(UTC)
            if opens > at:
                return opens
        day += timedelta(days=1)
    raise RuntimeError("no trading day within 15 days")  # pragma: no cover


def next_session_close(now: datetime) -> datetime:
    """The close (UTC) of the session open at ``now``, else of the next session.

    While open: today's close (13:00 ET on a half-day, see :func:`session_close`).
    While shut: the close of the session that opens at :func:`next_session_open`.
    """
    at = _aware_utc(now)
    if is_us_market_open(at):
        day = at.astimezone(_MARKET_TZ).date()
    else:
        day = next_session_open(at).astimezone(_MARKET_TZ).date()
    return regular_session_close(day).astimezone(UTC)


def last_session_close(now: datetime) -> datetime:
    """The most recent regular-session close (UTC) at or before ``now``.

    Skips weekends and full-day holidays; a half-day closes at 13:00 ET
    (:func:`session_close`). The overnight countdown runs from here to
    :func:`next_session_open`.
    """
    at = _aware_utc(now)
    day = at.astimezone(_MARKET_TZ).date()
    for _ in range(15):  # a long weekend plus slack; holidays never run that long
        if is_trading_day(day):
            closes = regular_session_close(day).astimezone(UTC)
            if closes <= at:
                return closes
        day -= timedelta(days=1)
    raise RuntimeError("no trading day within 15 days")  # pragma: no cover


class SessionPhase(StrEnum):
    """Which part of the (extended) trading week an instant falls in.

    Only :attr:`REGULAR` counts money (the official 09:30-16:00 session and its 16:00
    close); every other phase is a **label** for the browser, never a price source.
    """

    PRE = "pre"  # 04:00 to the open
    REGULAR = "regular"  # 09:30 to 16:00 (13:00 on a half day)
    POST = "post"  # the close to 20:00
    BREAK = "break"  # exchanges dark between the late session and the night session
    OVERNIGHT = "overnight"  # 21:00 to 04:00 (Sun-Thu nights, from EXTENDED_HOURS_FROM)
    WEEKEND = "weekend"  # Fri 20:00 to Sun 21:00
    HOLIDAY = "holiday"  # a weekday market holiday: a long overnight until the next open
    CLOSED = "closed"  # a weekday night before the night sessions existed


#: The first night session (Sun 2026-12-06, 21:00 ET; trade date Mon 7 Dec). Before it
#: there is no overnight phase, so history and ``?at=`` moments stay true.
EXTENDED_HOURS_FROM = datetime(2026, 12, 6, 21, 0, tzinfo=_MARKET_TZ)

#: Whether the night session starts at 21:00 on the holiday itself (before the next
#: business day). Taken from a secondary summary of the NYSE FAQ, **unconfirmed**; when
#: ``False`` a holiday runs until the next 04:00 pre-market instead.
HOLIDAY_EVENING_OVERNIGHT = True

_PRE_START = time(4, 0)
_LATE_END = time(20, 0)  # late (after-hours) session end; the break follows
_NIGHT_START = time(21, 0)

#: One phase span ``(start, end, phase)`` in UTC. On a half day the late session is
#: unknown (assumed absent), so the span from the 13:00 close to the evening is dark.
_Segment = tuple[datetime, datetime, SessionPhase]


@dataclass(frozen=True)
class SessionInfo:
    """The session phase at an instant and the boundaries around it (all UTC)."""

    phase: SessionPhase
    phase_ends_at: datetime
    next_open: datetime
    next_close: datetime
    last_settled_session_date: date


def _et(day: date, at: time) -> datetime:
    """The UTC instant of exchange-local wall time ``at`` on ``day``."""
    return datetime.combine(day, at, tzinfo=_MARKET_TZ).astimezone(UTC)


def _block(  # noqa: PLR0911
    day: date, *, extended: bool, holiday_evening: bool
) -> list[_Segment]:
    """The phases of ``[day 04:00 ET, next day 04:00 ET)`` under one hours regime."""
    nxt = day + timedelta(days=1)
    start, end = _et(day, _PRE_START), _et(nxt, _PRE_START)
    night = _et(day, _NIGHT_START)
    weekday = day.weekday()
    next_trades = is_trading_day(nxt)
    if is_trading_day(day):
        open_, close = _et(day, _OPEN), _et(day, session_close(day))
        late_end = _et(day, _LATE_END)
        segs: list[_Segment] = [
            (start, open_, SessionPhase.PRE),
            (open_, close, SessionPhase.REGULAR),
        ]
        if is_early_close_day(day):
            gap = SessionPhase.BREAK if extended else SessionPhase.CLOSED
            segs.append((close, late_end, gap))
        else:
            segs.append((close, late_end, SessionPhase.POST))
        if not next_trades:
            tail = SessionPhase.WEEKEND if weekday == _FRIDAY else SessionPhase.HOLIDAY
            segs.append((late_end, end, tail))
        elif extended:
            segs.append((late_end, night, SessionPhase.BREAK))
            segs.append((night, end, SessionPhase.OVERNIGHT))
        else:
            segs.append((late_end, end, SessionPhase.CLOSED))
        return segs
    if weekday == _SATURDAY:
        return [(start, end, SessionPhase.WEEKEND)]
    if weekday == _SUNDAY:
        if next_trades and extended:
            return [(start, night, SessionPhase.WEEKEND), (night, end, SessionPhase.OVERNIGHT)]
        return [(start, end, SessionPhase.WEEKEND)]
    if weekday == _FRIDAY:  # a Friday holiday: the weekend still starts at 20:00
        return [
            (start, _et(day, _LATE_END), SessionPhase.HOLIDAY),
            (_et(day, _LATE_END), end, SessionPhase.WEEKEND),
        ]
    if next_trades and extended and holiday_evening:
        return [(start, night, SessionPhase.HOLIDAY), (night, end, SessionPhase.OVERNIGHT)]
    return [(start, end, SessionPhase.HOLIDAY)]


@lru_cache(maxsize=512)
def _day_segments(day: date, holiday_evening: bool) -> tuple[_Segment, ...]:
    """The block of ``day`` with the pre-launch hours before the cutoff, the 23/5 ones after."""
    cutoff = EXTENDED_HOURS_FROM.astimezone(UTC)
    out: list[_Segment] = []
    for s, e, p in _block(day, extended=False, holiday_evening=holiday_evening):
        if s < cutoff:
            out.append((s, min(e, cutoff), p))
    for s, e, p in _block(day, extended=True, holiday_evening=holiday_evening):
        if e > cutoff:
            out.append((max(s, cutoff), e, p))
    return tuple(out)


def _merged(first: date, last: date, holiday_evening: bool) -> list[_Segment]:
    """The day blocks ``first``..``last`` joined where neighbours share a phase."""
    segs: list[_Segment] = []
    for offset in range((last - first).days + 1):
        for s, e, p in _day_segments(first + timedelta(days=offset), holiday_evening):
            if segs and segs[-1][2] == p and segs[-1][1] == s:
                segs[-1] = (segs[-1][0], e, p)
            else:
                segs.append((s, e, p))
    return segs


def phase_spans(
    start: datetime,
    end: datetime,
    *,
    holiday_evening_overnight: bool = HOLIDAY_EVENING_OVERNIGHT,
) -> list[tuple[SessionPhase, datetime, datetime]]:
    """The phases between ``start`` and ``end`` (UTC), clipped to that window, in order.

    The spans tile the window exactly. The clock bar draws the closed stretch (last close
    to next open) from these, so the browser never assumes where a phase begins.
    """
    s0, e0 = _aware_utc(start), _aware_utc(end)
    first = s0.astimezone(_MARKET_TZ).date() - timedelta(days=1)
    last = e0.astimezone(_MARKET_TZ).date() + timedelta(days=1)
    out: list[tuple[SessionPhase, datetime, datetime]] = []
    for s, e, p in _merged(first, last, holiday_evening_overnight):
        lo, hi = max(s, s0), min(e, e0)
        if lo < hi:
            out.append((p, lo, hi))
    return out


def session_at(
    now: datetime | None = None, *, holiday_evening_overnight: bool = HOLIDAY_EVENING_OVERNIGHT
) -> SessionInfo:
    """The session phase at ``now`` with the next boundary, open, close and settled date.

    Every instant has exactly one phase; the phases tile the week. ``phase_ends_at`` is
    the first later instant at which the phase differs. ``now`` may be naive (taken as
    UTC) or aware. Money stays on the regular session: :attr:`SessionPhase.REGULAR` is
    exactly :func:`is_us_market_open`.
    """
    at = _aware_utc(now if now is not None else clock.now())
    local_day = at.astimezone(_MARKET_TZ).date()
    # A Friday-night to Monday-holiday run is under 5 days.
    segs = _merged(
        local_day - timedelta(days=1), local_day + timedelta(days=8), holiday_evening_overnight
    )
    for s, e, p in segs:
        if s <= at < e:
            return SessionInfo(
                phase=p,
                phase_ends_at=e,
                next_open=next_session_open(at),
                next_close=next_session_close(at),
                last_settled_session_date=latest_settled_session_date(at),
            )
    raise RuntimeError("no session segment covers the instant")  # pragma: no cover


def forex_sessions(now: datetime | None = None, count: int = 5) -> list[tuple[datetime, datetime]]:
    """The last ``count`` spot-FX trading days as ``(open_utc, close_utc)`` pairs.

    A forex trading day runs 17:00 ET to 17:00 ET: Monday's day opens Sunday 17:00
    ET, Friday's closes Friday 17:00 ET, so the days of a week are contiguous and
    the weekend is the only gap between weeks. The newest pair is the latest day
    that has opened at ``now`` (over the weekend: Friday's), oldest first. Instants
    are timezone-aware UTC.
    """
    if now is None:
        now = clock.now()
    local = now.astimezone(_MARKET_TZ) if now.tzinfo is not None else now.replace(tzinfo=_MARKET_TZ)
    day = local.date() + timedelta(
        days=1
    )  # tomorrow's day may already have opened (Sunday evening)
    out: list[tuple[datetime, datetime]] = []
    for _ in range(400):  # bounded walk back over weekends
        if len(out) >= count:
            break
        if day.weekday() < _SATURDAY:
            prev = day - timedelta(days=1)  # Monday opens Sunday evening
            opened = datetime.combine(prev, _FOREX_REOPEN, tzinfo=_MARKET_TZ)
            closed = datetime.combine(day, _FOREX_REOPEN, tzinfo=_MARKET_TZ)
            if opened <= local:
                out.append((opened.astimezone(UTC), closed.astimezone(UTC)))
        day -= timedelta(days=1)
    out.reverse()
    return out
