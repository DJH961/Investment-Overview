"""Intraday-snapshots service — captures, reconstructs + serves the "1 Day" curve.

The longer-range Overview curves read one cached value *per day*
(:mod:`investment_dashboard.services.snapshots_service`). A "Day" range built on
that has at most one or two points, so it draws a near-empty line. This service
keeps the *within-day* shape instead.

The trick that makes the curve robust is **decomposition**: every stored sample
holds only the EUR value of the *intraday-priced* holdings (stocks/ETFs), not
the whole-portfolio total. The constant base — cash plus NAV holdings (mutual
funds and money-market funds, which print at most one NAV a day) — is added back
once, at render time. Because that base is never baked into the samples, the two
capture sources below always sit on a single consistent basis, and a holding
whose NAV is revalued after the close (a mutual fund) only shifts the whole
curve uniformly instead of spiking it at the instants captured before the
revaluation, or stepping the curve where a live-watched stretch meets a
reconstructed one.

Two complementary sources feed the samples:

* **Live capture** — :func:`record_if_market_open` appends a market-component
  sample on every successful price refresh **while the US market is open**, so
  the curve only ever contains real market-time points and grows denser the more
  often the app auto-updates prices. A small dedupe floor collapses bursts (a
  page-load refresh + the periodic tick firing within seconds).
* **Reconstruction** — :func:`reconstruct_last_session` backfills the most recent
  trading session at **5-minute granularity** from the price feed's intraday bars,
  so opening the app late in the day, after the close, or over a weekend still
  shows a full "1 Day" curve for the last trading day rather than a stub. It
  fills *gaps* only: any 5-minute mark already captured live is left untouched,
  so a live-watched stretch keeps its denser, real points. The coverage guard
  (:func:`_session_is_covered`) re-pulls not just an under-spanned curve but one
  with an *internal hole* — a midday stall where live captures stopped and later
  resumed, or a missing morning — so a transient gap is smartly refilled on the
  next render instead of being drawn as a flat straight line. The "1 Week"
  curve (:func:`week_series_with_fx`) applies the **same per-session
  reconstruction** at the same 5-minute density: a day whose cached points don't
  *span* the open→close is re-pulled to lay down that day's full set of 5-minute
  bars, so the 1-day slice of the week is identical to the standalone 1D curve
  (``legacy/v5:docs/graph-unification-plan.md`` C8).

:func:`day_series_market_eur` returns the current session's merged market
components; :func:`build_intraday_value_series` (in the Overview query layer)
adds the settled cash + NAV base, converts to the display currency, localises to
the user's timezone, and caps with the live current value — *pinned to the
market close* (:func:`session_close_utc`) once the session is over, so the curve
ends when the market closes rather than trailing a flat line overnight or all
weekend.

Holdings without intraday prices stay **constant** through the session, so they
neither distort the intraday shape nor drop out of the total: cash and all NAV
holdings (mutual funds, money-market funds) ride in the render-time base, while a
market-priced holding the feed served no intraday bars for is simply carried at a
flat ratio of 1.

The most recent *week* of trading sessions is retained (see
:data:`WEEK_SESSIONS`); older samples are pruned as fresh ones land. Keeping a
rolling week — rather than only the current session — lets the Overview "1 Week"
curve reuse the very same cached intraday points (including today's dense live
captures) instead of re-fetching the whole week from the feed on every render.
The data is pure cache, regenerable as the app keeps running.
"""

from __future__ import annotations

import logging
import threading
from bisect import bisect_right
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from itertools import pairwise
from typing import TYPE_CHECKING, Any
from zoneinfo import ZoneInfo

from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from investment_dashboard.domain import feed_stall, market_hours
from investment_dashboard.domain.currency import usd_to_eur_at
from investment_dashboard.domain.instruments import NAV_ASSET_CLASSES, SYNTHETIC_ASSET_CLASSES
from investment_dashboard.domain.late_data import Divergence, Holding, value_at_rate
from investment_dashboard.domain.market_hours import (
    exchange_today,
    is_regular_session_quote,
    is_us_market_holiday,
    is_us_market_open,
    regular_session_close,
)
from investment_dashboard.domain.money_market import is_money_market
from investment_dashboard.repositories import intraday_repo
from investment_dashboard.services import app_config_service

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

    from investment_dashboard.domain.day_move import HoldingDaySplit
    from investment_dashboard.models import IntradayValue
    from investment_dashboard.services.positions_service import Position

log = logging.getLogger(__name__)

#: Exchange clock that defines "today's session" (matches ``domain.market_hours``).
_MARKET_TZ = ZoneInfo("America/New_York")

#: ``datetime.weekday()`` returns 5/6 for Saturday/Sunday.
_SATURDAY = 5

#: Regular cash-session open (local exchange time). A weekday only becomes "the
#: current session" once its market has opened; before then the most recent
#: *started* trading day is still the one shown (see :func:`last_session_date`).
_MARKET_OPEN = time(9, 30)

#: Minimum spacing between stored live samples. A page load and the periodic
#: tick can both fire within a second or two; this collapses such bursts to one
#: point while still keeping every genuine auto-update (the default refresh
#: cadence is comfortably above it).
MIN_CAPTURE_GAP_SECONDS = 20

#: Bar width used to reconstruct a missed session. **5-minute density** to match
#: the web companion (``legacy/v5:docs/graph-unification-plan.md`` C8: "if web is 5-min,
#: Python is 5-min"), so the desktop's 1D / 1W curves and the web's are the same
#: graph at the same resolution. yfinance bills nothing per request, so the denser
#: grid is free on the desktop's unmetered primary.
RECONSTRUCT_INTERVAL = "5m"

#: Half-window (seconds) around a reconstructed bar within which an existing live
#: sample counts as "already covered". Reconstruction only *backfills*: a 5-min
#: bar is skipped when a live sample already sits inside its slot, so a
#: live-watched stretch keeps its denser, real points instead of being thinned to
#: the 5-min grid. 2.5 min = half the bar width, so each bar is suppressed only by
#: a live sample inside its own slot (never by one in a neighbouring slot).
RECONSTRUCT_COVERAGE_GAP_SECONDS = 2 * 60 + 30

#: Minimum number of stored "1 Day" samples below which a reconstructed session is
#: judged under-covered (a stray bar from a partial / stalled fetch) and re-pulled
#: rather than trusted complete. A single sample carries no time-spread to assess.
RECONSTRUCT_MIN_COVERAGE_SAMPLES = 2

#: Fraction of the elapsed session that the stored "1 Day" samples must *span*
#: before the reconstruction is trusted as complete (a coverage test, not a mere
#: presence test). A morning-only or stray-bar fetch spans too little and is
#: re-pulled — cheap, since the desktop's yfinance primary is unmetered, so we can
#: safely bias toward re-pulling when coverage is uncertain.
RECONSTRUCT_COVERAGE_FRACTION = Decimal("0.6")

#: Largest tolerated hole (seconds) between consecutive "1 Day" samples — and
#: between the session open and the first sample — before the session is judged
#: gappy and re-pulled to fill it. The span check above only measures first→last,
#: so it cannot see a *hole in the middle* (live captures that stalled midday and
#: resumed, leaving a flat straight line across the gap) or a *missing morning*
#: (a late first sample with a still-wide overall span). A fully reconstructed
#: 5-min grid has ~5-min spacing, so a 15-minute hole means several bars are
#: missing. The check is *strict* (a gap of 15 min or more is too wide), so a
#: session stored at the legacy 15-min cadence reads as under-covered and is
#: re-pulled, densifying it to the 5-min grid on the next backfill / startup.
RECONSTRUCT_MAX_GAP_SECONDS = 15 * 60  # 15 minutes

#: Fraction of a *finished* week session (open→close) that its cached samples must
#: span before that day is trusted complete. Mirrors
#: :data:`RECONSTRUCT_COVERAGE_FRACTION` for the "1 Week" curve: a day left with
#: only clustered morning points (the feed stalled before midday) spans too
#: little, so it is re-pulled to lay down the day's full set of 5-minute bars
#: rather than freezing at a gappy curve. The in-progress anchor session is exempt
#: (it grows from today's dense live captures, gap-filled by the 1D reconstruction).
WEEK_COVERAGE_FRACTION = Decimal("0.6")

#: Largest tolerated hole (seconds) inside a *finished* week session — between the
#: open and the first cached sample, or between any two consecutive samples —
#: before the day is judged gappy and re-pulled. Mirrors
#: :data:`RECONSTRUCT_MAX_GAP_SECONDS` for the "1 Week" curve: the count + span
#: tests only see "too few points" and the first→last reach, so they miss an
#: *internal hole* — a missing morning (a late first sample with a still-wide
#: overall span) or a midday stall (captures stopped and later resumed, leaving a
#: flat straight line across the gap). A day sourced at :data:`WEEK_INTERVAL`
#: (5-minute) bars normally spaces points 5 min apart, so a 15-minute hole means
#: several bars are missing and the day is re-pulled to supplement it (a day still
#: stored at the legacy 15-min cadence likewise re-pulls and densifies to 5-min).
WEEK_MAX_GAP_SECONDS = 15 * 60  # 15 minutes

#: ``app_config`` key recording the last session date we reconstructed, so we
#: fetch intraday bars at most once per session instead of on every page load.
_RECONSTRUCTED_KEY = "intraday_reconstructed_day"

#: ``app_config`` key *prefix* recording, per session day, the anchor session for
#: which the Overview "Week" curve last fetched that day's intraday bars. Stored
#: as ``{prefix}{day}`` → ``{anchor_session}`` so a missing day is fetched at most
#: once per session (it is re-attempted only once the anchor session rolls on),
#: mirroring :data:`_RECONSTRUCTED_KEY` for the "1 Day" reconstruction.
_WEEK_FETCHED_PREFIX = "intraday_week_fetched:"

#: Number of recent trading sessions the Overview "Week" (1W) curve spans.
WEEK_SESSIONS = 5

#: Bar width used to source the "Week" curve's intraday path. **5-minute density**
#: to match the "1 Day" curve (:data:`RECONSTRUCT_INTERVAL`) and the web companion
#: (``legacy/v5:docs/graph-unification-plan.md`` C8), so the 1-day slice of the week is the
#: same dense per-session reconstruction as the standalone 1D curve — identical,
#: not merely similar. Every sourced bar is kept (no token/credit limit on the
#: desktop feed), so a full session yields ~78 genuine 5-minute marks.
WEEK_INTERVAL = "5m"

#: ``app_config`` key of the "Graph reload resolution" setting: the bar width a
#: manual reload / repull asks yfinance for. ``auto`` follows the live price
#: refresh cadence (1 minute at the default 60 s).
RELOAD_INTERVAL_KEY = "graph_reload_interval"
RELOAD_INTERVAL_AUTO = "auto"
#: Bar widths a reload may use, finest first.
RELOAD_INTERVAL_LADDER: tuple[str, ...] = ("1m", "2m", "5m")
#: yfinance's technical limits: 1-minute bars only for roughly the last 7 days
#: (and at most ~7 calendar days per request), 2-minute bars for ~60 days.
YF_1M_MAX_AGE_DAYS = 6
YF_2M_MAX_AGE_DAYS = 59
YF_1M_MAX_SPAN_DAYS = 6


def interval_seconds(interval: str) -> int:
    """Seconds in a yfinance bar width such as ``"1m"``/``"15m"``/``"1h"`` (60 if unknown)."""
    try:
        if interval.endswith("m"):
            return int(interval[:-1]) * 60
        if interval.endswith("h"):
            return int(interval[:-1]) * 3600
    except ValueError:
        pass
    return 60


def desired_reload_interval(session: Session) -> str:
    """The reload bar width wanted: the setting, or (``auto``) the live cadence's."""
    raw = app_config_service.get(session, RELOAD_INTERVAL_KEY)
    if raw in RELOAD_INTERVAL_LADDER:
        return str(raw)
    from investment_dashboard.services import auto_refresh  # noqa: PLC0415

    live = auto_refresh.get_interval_seconds(session)
    if live <= 90:
        return "1m"
    if live <= 180:
        return "2m"
    return "5m"


def effective_interval(desired: str, day: date, today: date) -> str:
    """Finest bar width yfinance serves for ``day`` that is not finer than ``desired``.

    Intervals outside the 1m/2m/5m ladder (the export's 15m/30m grid) pass through.
    """
    if desired not in RELOAD_INTERVAL_LADDER:
        return desired
    age = (today - day).days
    floor = "1m" if age <= YF_1M_MAX_AGE_DAYS else "2m" if age <= YF_2M_MAX_AGE_DAYS else "5m"
    return RELOAD_INTERVAL_LADDER[
        max(RELOAD_INTERVAL_LADDER.index(desired), RELOAD_INTERVAL_LADDER.index(floor))
    ]


#: Minimum number of intraday points a *completed* week session must carry to
#: count as fully sourced. A finished session holding fewer than this is treated
#: as missing data and re-pulled (see ``_is_covered`` in
#: :func:`week_series_with_fx`), so a partial earlier fetch or a sparse legacy
#: capture can't freeze a day at an incomplete curve. The old floor of 5 dates
#: from a coarse sourcing grid and was far too low: at the current 5-minute
#: cadence a genuine session yields ~78 bars, so a curve carrying only a handful
#: of points is plainly under-covered yet sailed past the old floor. This is still
#: only a *floor* — the span + max-gap tests do the fine-grained work — but it is
#: now set high enough to reject a thin, coarse-cadence day on the count alone. A
#: fully sourced 5-minute session clears it with wide margin.
WEEK_POINTS_PER_COMPLETE_SESSION = 30
#: A forced reload re-pulls a finished day holding fewer than this share of the bars
#: its resolution would give (so a sparse day can be upgraded, not just hole-filled).
WEEK_DENSITY_FRACTION = 0.7
#: Coarser bar widths tried, in order, when the provider serves nothing at the wanted one
#: (yfinance keeps 1m about a week, 2m / 5m / 15m / 30m about 60 days).
_INTERVAL_FALLBACKS = ("1m", "2m", "5m", "15m", "30m")

#: Smallest share count treated as a real holding (mirrors the Overview filter).
_MIN_SHARES = Decimal("0.0000001")

#: Asset classes that price at most once a day (a NAV) rather than intraday, plus
#: cash-like balances. Their value is carried in the render-time base, never in
#: the stored samples, so it can't distort or spike the intraday curve. Money
#: market funds share the broad ``mutual_fund`` class (see
#: :mod:`investment_dashboard.domain.money_market`), so this one set covers them.
_NAV_ASSET_CLASSES = NAV_ASSET_CLASSES | SYNTHETIC_ASSET_CLASSES

#: Serialises reconstruction so two tabs opening at once don't double-fetch.
_reconstruct_lock = threading.Lock()


def is_intraday_priced(position: Position) -> bool:
    """Whether ``position`` has a genuine *intraday* market price (stock/ETF).

    NAV holdings (mutual funds, money-market funds) and cash print at most once a
    day, so they belong in the render-time base, not the intraday samples.
    """
    effective = position.effective
    asset_class = (
        effective.asset_class if effective is not None else position.instrument.asset_class
    )
    return asset_class not in _NAV_ASSET_CLASSES


def _is_usd_native(position: Position) -> bool:
    """Whether ``position``'s EUR value moves with the EUR/USD rate.

    Only USD-booked holdings are revalued against the intraday EUR/USD bars we
    fetch (USD is the booked currency; EUR is the FX-derived view). EUR-native
    holdings are FX-independent, and other currencies have no intraday FX feed
    here, so both keep the day's settled rate — a safe, uniform fallback.
    """
    return position.account.native_currency.upper() == "USD"


def _native_usd_of(position: Position, fx_eur_usd: Decimal | None) -> Decimal | None:
    """One holding's USD value: USD-booked holdings at their native amount (no FX).

    Only a genuinely non-USD holding is converted (EUR -> USD at ``fx_eur_usd``);
    ``None`` when it needs a rate that is missing. USD is never ``eur * fx``.
    """
    if _is_usd_native(position):
        return position.current_value_native
    if fx_eur_usd:
        return position.current_value_eur * fx_eur_usd
    return None


def market_value_usd(positions: list[Position], fx_eur_usd: Decimal | None) -> Decimal | None:
    """Native-USD counterpart of :func:`market_value_eur` (the stored USD column)."""
    total = Decimal(0)
    for p in positions:
        if p.shares > _MIN_SHARES and is_intraday_priced(p):
            value = _native_usd_of(p, fx_eur_usd)
            if value is None:
                return None
            total += value
    return total


def _market_component_usd(
    priced: list[Position],
    price_lookups: dict[str, Callable[[datetime], Decimal | None]],
    at: datetime,
    *,
    fx_t: Decimal | None,
) -> Decimal | None:
    """Native-USD market component at ``at``: ``sum native_i * price_i(at)/close_i``.

    The FX-free twin of :func:`_market_component_pivot_eur`: USD-booked holdings
    never touch a rate; only EUR-booked ones convert, at this minute's ``fx_t``.
    """
    market = Decimal(0)
    for p in priced:
        lookup = price_lookups.get(p.instrument.symbol)
        price_t = lookup(at) if lookup is not None else None
        if price_t is None or price_t <= 0:
            price_t = p.current_price_native
        ratio = price_t / p.current_price_native  # type: ignore[operator]
        value = _native_usd_of(p, fx_t)
        if value is None:
            return None
        market += value * ratio
    return market


def _usd_by_instant(
    priced: list[Position],
    bars_by_symbol: dict[str, dict[datetime, Decimal]],
    samples: list[tuple[datetime, Decimal, Decimal | None]],
) -> dict[datetime, Decimal | None]:
    """Native-USD market component for each reconstructed ``(t, eur, fx)`` sample."""
    lookups = {sym: _make_forward_fill(bars) for sym, bars in bars_by_symbol.items()}
    return {t: _market_component_usd(priced, lookups, t, fx_t=fx) for t, _eur, fx in samples}


# --- per-holding prices next to each portfolio sample (7.1) -----------------------
#
# Every portfolio sample in ``intraday_value`` is a sum over the intraday-priced
# holdings of ``value_i x price_i(t) / close_i``. The price each holding was
# repriced at is written to ``intraday_symbol_prices`` (kind ``holding``) at the
# same instant, from the same bars (no extra fetching), so a holding's 1D/1W
# chart is a read and the holdings sum to the portfolio line at every instant.


def _holding_prices_at(
    priced: list[Position],
    bars_by_symbol: dict[str, dict[datetime, Decimal]],
    times: Iterable[datetime],
) -> dict[str, dict[datetime, Decimal]]:
    """``{symbol: {t: price}}``: the price each holding was repriced at for ``times``.

    The same forward fill and fallback (the position's own close) as
    :func:`_market_component_usd` / :func:`_reconstruct_session_samples`.
    """
    lookups = {sym: _make_forward_fill(bars) for sym, bars in bars_by_symbol.items()}
    wanted = list(times)
    out: dict[str, dict[datetime, Decimal]] = {}
    for p in priced:
        sym = p.instrument.symbol
        if sym in out:
            continue  # one price per symbol, whichever account holds it
        lookup = lookups.get(sym)
        rows: dict[datetime, Decimal] = {}
        for t in wanted:
            price_t = lookup(t) if lookup is not None else None
            if price_t is None or price_t <= 0:
                price_t = p.current_price_native
            if price_t is not None and price_t > 0:
                rows[t] = price_t
        if rows:
            out[sym] = rows
    return out


def _regular_only(rows: dict[datetime, Decimal]) -> dict[datetime, Decimal]:
    """Only the samples struck inside a regular NYSE session.

    23/5 safety: a quote from an after-hours or overnight session (the US night sessions
    start on 6 Dec 2026) is never a session sample or a close, whatever its price.
    """
    return {t: v for t, v in rows.items() if is_regular_session_quote(t)}


def _store_holding_prices(cache: Session, prices: dict[str, dict[datetime, Decimal]]) -> int:
    from investment_dashboard.repositories import symbol_prices_repo  # noqa: PLC0415

    written = 0
    for sym, rows in prices.items():
        written += symbol_prices_repo.upsert_prices(
            cache, sym, _regular_only(rows), kind=symbol_prices_repo.KIND_HOLDING
        )
    return written


def _prune_holding_prices(cache: Session, cutoff: datetime) -> None:
    """Drop holding prices older than ``cutoff`` (the same cut as ``intraday_value``)."""
    from investment_dashboard.repositories import symbol_prices_repo  # noqa: PLC0415

    symbol_prices_repo.delete_before(cache, cutoff, kind=symbol_prices_repo.KIND_HOLDING)


def _drop_holding_prices_at(cache: Session, times: list[datetime]) -> None:
    from investment_dashboard.repositories import symbol_prices_repo  # noqa: PLC0415

    symbol_prices_repo.delete_at(cache, times, kind=symbol_prices_repo.KIND_HOLDING)


def _drop_holding_prices_in(cache: Session, start: datetime, end: datetime) -> None:
    from investment_dashboard.repositories import symbol_prices_repo  # noqa: PLC0415

    symbol_prices_repo.delete_in_range(cache, start, end, kind=symbol_prices_repo.KIND_HOLDING)


def _row_eur(row: IntradayValue) -> Decimal:
    """EUR of a stored sample: ``usd / fx`` at its instant, else the EUR column."""
    if row.market_value_usd is not None and row.fx_eur_usd:
        return usd_to_eur_at(row.market_value_usd, row.fx_eur_usd)
    return row.market_value_eur


def market_value_eur(positions: list[Position]) -> Decimal:
    """EUR value of the *intraday-priced* holdings — the stored sample quantity.

    This is the portion of the portfolio that actually moves intraday; the
    constant cash + NAV remainder is added back when the curve is rendered.
    """
    return sum(
        (
            p.current_value_eur
            for p in positions
            if p.shares > _MIN_SHARES and is_intraday_priced(p)
        ),
        start=Decimal(0),
    )


def is_drifting_nav(position: Position) -> bool:
    """Whether ``position`` is a NAV mutual fund whose value drifts day to day.

    Ordinary mutual funds publish a fresh NAV every session, so across the
    multi-day "Week" curve their contribution should slope with their dated
    closes rather than ride flat at *today's* NAV (≈ half the book can be funds,
    so a week of flat funds materially understates the curve's movement). Their
    daily close — which *is* the NAV — is already persisted to ``price_history``
    by the normal close pull, so the per-day value is free to read.

    Excluded (they stay in the truly-flat render-time base): cash, savings, and
    money-market / settlement funds (≈ $1.00 NAV), which do not meaningfully
    drift and should never wiggle on the curve.
    """
    effective = position.effective
    asset_class = (
        effective.asset_class if effective is not None else position.instrument.asset_class
    )
    if asset_class != "mutual_fund":
        return False
    name = effective.name if effective is not None else position.instrument.name
    return not is_money_market(position.instrument.symbol, asset_class=asset_class, name=name)


def nav_drift_value_eur(positions: list[Position]) -> Decimal:
    """EUR value of the day-drifting NAV funds among ``positions``.

    Companion to :func:`market_value_eur`: the intraday sleeve moves minute to
    minute, this sleeve moves once per session (its NAV). Both are pulled out of
    the flat render-time base so the "Week" curve can reapply each at its own
    dated value. Money-market funds and cash stay in the flat base.
    """
    return sum(
        (p.current_value_eur for p in positions if p.shares > _MIN_SHARES and is_drifting_nav(p)),
        start=Decimal(0),
    )


def nav_drift_value_usd(positions: list[Position], fx_eur_usd: Decimal | None) -> Decimal | None:
    """Native-USD value of the day-drifting NAV funds (USD funds need no rate)."""
    total = Decimal(0)
    for p in positions:
        if p.shares > _MIN_SHARES and is_drifting_nav(p):
            value = _native_usd_of(p, fx_eur_usd)
            if value is None:
                return None
            total += value
    return total


def window_usd_by_instant(
    session: Session, *, now: datetime, multi_session: bool
) -> dict[datetime, Decimal]:
    """Stored native-USD market component per sample instant for the Day or Week window."""
    if multi_session:
        return week_usd_by_instant(session, now=now)
    from investment_dashboard.db import cache_read_session  # noqa: PLC0415

    start, end = session_window_utc(now)
    with cache_read_session(session) as cache:
        rows = intraday_repo.list_in_range(cache, start, end)
    return {r.captured_at: r.market_value_usd for r in rows if r.market_value_usd is not None}


def session_date_of(at_utc: datetime) -> date:
    """Exchange (session) date of a naive- or aware-UTC sample instant."""
    aware = at_utc if at_utc.tzinfo is not None else at_utc.replace(tzinfo=UTC)
    return aware.astimezone(_MARKET_TZ).date()


def _nearest_complete_date(target: date, candidates: list[date]) -> date | None:
    """The complete-NAV session date closest to ``target`` (ties → the *later* one).

    Used to gap-fill a session date whose own NAV sleeve could not be valued: it
    inherits the value of the nearest day that *could*, preferring a more recent
    (later) NAV when two are equidistant — the freshest published NAV is the
    better stand-in for a missing one.
    """
    if not candidates:
        return None
    return min(candidates, key=lambda d: (abs((d - target).days), -d.toordinal()))


def week_nav_drift_with_fx(
    session: Session,
    *,
    now: datetime | None = None,
    live_fallback: tuple[Decimal, Decimal | None] | None = None,
) -> dict[date, tuple[Decimal, Decimal | None]]:
    """Per-session NAV-fund EUR value (and that day's settled EUR/USD) for the week.

    For each of the recent trading sessions the "Week" curve plots, the
    day-drifting NAV funds (see :func:`is_drifting_nav`) are revalued at *that
    day's* persisted close — their published NAV — and that day's settled
    EUR/USD rate, so the fund sleeve slopes per-day instead of riding flat at
    today's NAV. The EUR value carries each day's own settled FX so the USD view
    cancels it exactly to native USD (the same currency model the intraday market
    component uses); the rate is returned alongside.

    **Smart, self-correcting gap-fill.** A session date whose drifting funds
    cannot be valued — its NAV close hasn't been pulled yet, or no FX rate exists
    for that date so :func:`positions_service.compute_positions` returns a zero /
    ``value_warning`` EUR value — would otherwise punch the whole NAV sleeve to
    **zero** for that day, nose-diving the start of the "1 Week" curve to roughly
    the value of the stocks *without* their NAV funds (issue #169). Instead such a
    day inherits the nearest *complete* day's dated NAV (and that day's FX), and
    when no day in the window is complete it falls back to ``live_fallback`` —
    today's live NAV value + spot rate, supplied by the caller. This never
    speculatively fetches: the value is re-derived from whatever the cache holds
    on *every* render, so once a later good close-bar / FX pull patches the gap
    the very next render uses the genuine per-day NAV and the curve self-corrects
    in retrospect.

    Reads only the price cache the daily close pulls already populate — no extra
    network fetch. Returns ``{}`` when there are no drifting NAV funds.
    """
    from investment_dashboard.services import fx_service, positions_service  # noqa: PLC0415

    now = now or datetime.now(UTC)
    # First pass: value each session date's drifting sleeve and flag whether the
    # whole sleeve could actually be valued that day (a single unvaluable fund
    # makes the day incomplete, so its zero contribution can't masquerade as a
    # real NAV drop).
    raw: dict[date, tuple[Decimal, Decimal | None, bool]] = {}
    held_dates: list[date] = []
    for session_date in recent_trading_sessions(now):
        positions = positions_service.compute_positions(session, as_of=session_date)
        drifting = [p for p in positions if p.shares > _MIN_SHARES and is_drifting_nav(p)]
        if not drifting:
            continue
        held_dates.append(session_date)
        nav_eur = sum((p.current_value_eur for p in drifting), start=Decimal(0))
        usd_funds = [p for p in drifting if _is_usd_native(p)]
        if usd_funds:
            settled_fx = fx_service.get_rate_eur_to_quote(session, session_date, quote="USD")
            # The sleeve's *native* USD value, FX-free for USD-booked funds (USD is
            # the booked currency): each USD fund contributes its native USD value
            # directly; any non-USD fund is converted at the day's settled rate.
            # Pair ``nav_eur`` with the effective rate that recovers exactly this
            # native USD (``nav_usd / nav_eur``), rather than an independently
            # fetched rate that can disagree with the rate ``nav_eur`` was struck
            # at. That disagreement is what collapsed the USD NAV term while the EUR
            # term stayed flat — the USD-only "1 Week" nosedive of issue #169. With
            # a consistent rate the USD line can never drift from the EUR line.
            nav_usd = sum((p.current_value_native for p in usd_funds), start=Decimal(0))
            if settled_fx is not None:
                nav_usd += (
                    sum(
                        (p.current_value_eur for p in drifting if not _is_usd_native(p)),
                        start=Decimal(0),
                    )
                    * settled_fx
                )
            fx = (nav_usd / nav_eur) if nav_eur > 0 else settled_fx
        else:
            fx = None
        # A day is "complete" only when every drifting fund could actually be
        # valued. ``value_warning`` is the single authoritative signal here: it is
        # set precisely when the holding has no price, a zero native value, or no
        # FX rate (see :func:`positions_service.compute_positions`), so a fund
        # genuinely worth ~0 is *not* mistaken for an unvaluable one.
        complete = all(not p.value_warning for p in drifting)
        raw[session_date] = (nav_eur, fx, complete)

    if not raw:
        return {}

    complete_dates = [d for d, (_eur, _fx, ok) in raw.items() if ok]
    out: dict[date, tuple[Decimal, Decimal | None]] = {}
    for session_date in held_dates:
        nav_eur, fx, complete = raw[session_date]
        if complete:
            out[session_date] = (nav_eur, fx)
            continue
        donor = _nearest_complete_date(session_date, complete_dates)
        if donor is not None:
            donor_eur, donor_fx, _ok = raw[donor]
            # Pair the borrowed EUR value with the rate it was struck at so the
            # USD line still cancels to native USD; keep this day's own rate only
            # as a last resort when the donor had none.
            out[session_date] = (donor_eur, donor_fx if donor_fx is not None else fx)
        elif live_fallback is not None:
            live_eur, live_fx = live_fallback
            out[session_date] = (live_eur, live_fx if live_fx is not None else fx)
        else:
            # No complete day and no live fallback to lean on — keep the raw
            # (possibly zero) value rather than invent one.
            out[session_date] = (nav_eur, fx)
    return out


def _intraday_sleeve_complete(positions: list[Position]) -> bool:
    """Whether *every* held intraday-priced holding could be valued this instant.

    A live capture must reflect the **whole** intraday sleeve. When the app has
    only partly loaded — e.g. the user just opened/logged in and not every
    price (or its FX rate) has arrived yet — one or more holdings carry no usable
    value (``value_warning``: no price sourced, a zero value, or no FX rate).
    Recording then would store a sample that silently *omits* that holding and so
    punch a spurious dip/spike into the curve at that timestamp. Returns ``False``
    in that case so the caller drops the sample and lets a later, fully-loaded
    refresh recapture the instant cleanly. An empty sleeve is trivially complete.
    """
    return all(
        not p.value_warning and p.current_price_native is not None and p.current_price_native > 0
        for p in positions
        if p.shares > _MIN_SHARES and is_intraday_priced(p)
    )


def _intraday_sleeve_fresh(session: Session, positions: list[Position], session_date: date) -> bool:
    """Whether every held intraday-priced holding is priced *at the current session*.

    A live sample must value the **whole** intraday sleeve at one consistent
    instant. A holding whose newest cached close predates the current trading
    session carries an **outdated** price — the refresh failed to land today's bar
    for it (rate-limited, deferred, or the provider stalled on that one symbol),
    so it is still showing a previous session's price while the rest of the sleeve
    has moved on. Folding it into the sample would blend that stale price with the
    live ones, so the stored value misrepresents the portfolio at that timestamp.
    Returns ``False`` then so the caller drops the *entire* sample and waits until
    that holding's price for the session is recovered, rather than recording a
    portfolio value that silently mixes timestamps. An empty sleeve is trivially
    fresh.

    Complements :func:`_intraday_sleeve_complete`: that guard catches a holding
    with *no* usable price/FX yet (still loading); this one catches a holding that
    *has* a price but one stamped to an earlier session than the live capture.
    """
    intraday_ids = [
        p.instrument.id for p in positions if p.shares > _MIN_SHARES and is_intraday_priced(p)
    ]
    if not intraday_ids:
        return True
    from investment_dashboard.services import prices_service  # noqa: PLC0415

    price_dates = prices_service.latest_price_dates_for(session, intraday_ids)
    return all(
        (as_of := price_dates.get(iid)) is not None and as_of >= session_date
        for iid in intraday_ids
    )


def _to_naive_utc(now: datetime) -> datetime:
    """Normalise an aware/naive instant to a naive UTC timestamp (storage form)."""
    if now.tzinfo is not None:
        return now.astimezone(UTC).replace(tzinfo=None)
    return now


def _is_trading_day(day: date) -> bool:
    """Whether ``day`` is a weekday the NYSE actually trades (not a holiday)."""
    return day.weekday() < _SATURDAY and not is_us_market_holiday(day)


def previous_trading_session(session_date: date) -> date:
    """The most recent trading day strictly before ``session_date``.

    Holiday- and weekend-aware (unlike
    :func:`domain.market_hours.previous_trading_day`), so the "1 Day" chart's
    prior-close reference line marks the genuine previous *session* even across a
    holiday (e.g. the day before Independence Day, not the holiday itself).
    """
    day = session_date - timedelta(days=1)
    while not _is_trading_day(day):
        day -= timedelta(days=1)
    return day


def last_session_date(now: datetime | None = None) -> date:
    """Exchange date of the most recent trading session that has *started*.

    "Started" matters: a brand-new trading day only becomes the session once its
    market has opened (09:30 exchange time). Before the open — early in the
    morning, all weekend, or on a holiday — the most recent trading day that has
    actually begun is returned, so the "1 Day" curve keeps showing the *last*
    trading session's shape until a fresh session starts rather than blanking out
    on an as-yet-empty day. Weekends and full-day NYSE holidays are skipped (both
    here and when rolling back), and the whole calculation is done in exchange
    time so it is timezone-correct regardless of where the user is.
    """
    now = now or datetime.now(UTC)
    aware = now if now.tzinfo is not None else now.replace(tzinfo=UTC)
    local = aware.astimezone(_MARKET_TZ)
    day = local.date()
    # Today counts as the current session only once it is a trading day *and* its
    # market has opened. Otherwise roll back to the most recent started session.
    if _is_trading_day(day) and local.time() >= _MARKET_OPEN:
        return day
    day -= timedelta(days=1)
    while not _is_trading_day(day):
        day -= timedelta(days=1)
    return day


def _session_start_utc(session_date: date) -> datetime:
    """Naive-UTC instant of 00:00 exchange-time on ``session_date``."""
    start_local = datetime.combine(session_date, time(0, 0), tzinfo=_MARKET_TZ)
    return start_local.astimezone(UTC).replace(tzinfo=None)


def _session_open_utc(session_date: date) -> datetime:
    """Naive-UTC instant of the regular-session open (09:30 ET) on ``session_date``."""
    open_local = datetime.combine(session_date, _MARKET_OPEN, tzinfo=_MARKET_TZ)
    return open_local.astimezone(UTC).replace(tzinfo=None)


def _session_close_utc(session_date: date) -> datetime:
    """Naive-UTC instant of the regular-session close (16:00 ET) on ``session_date``."""
    return regular_session_close(session_date).astimezone(UTC).replace(tzinfo=None)


def session_window_utc(now: datetime | None = None) -> tuple[datetime, datetime]:
    """``(start, end)`` naive-UTC bounds of the session shown by the "Day" range.

    ``start`` is 00:00 exchange-time of the most recent trading day; ``end`` is
    ``now`` while that session is current, or the day's end once it is in the
    past (so a weekend still bounds Friday's full session).
    """
    now = now or datetime.now(UTC)
    session = last_session_date(now)
    start = _session_start_utc(session)
    session_end = _session_start_utc(session + timedelta(days=1))
    end = min(_to_naive_utc(now), session_end)
    return start, end


def session_close_utc(now: datetime | None = None) -> datetime:
    """Naive-UTC instant of the regular-session close (16:00 ET) for the "Day" session.

    The "1 Day" curve must *end when the market closes* rather than trailing a
    flat line out to the current wall-clock time. Once the session has shut the
    live portfolio value is simply the settled close, so its point is pinned
    here — which also bounds the curve neatly overnight and over a weekend (a
    Saturday shows Friday's session ending at Friday 16:00, not running into
    Saturday). Holidays/half-days are not modelled (see
    :mod:`investment_dashboard.domain.market_hours`).
    """
    now = now or datetime.now(UTC)
    close = regular_session_close(last_session_date(now))
    return close.astimezone(UTC).replace(tzinfo=None)


def record_if_market_open(  # noqa: PLR0911
    *, now: datetime | None = None, positions: list[Position] | None = None
) -> bool:
    """Append one intraday market-component sample when the US market is open.

    Stores only the EUR value of the intraday-priced holdings (stocks/ETFs); the
    cash + NAV base is reapplied at render time, so a mutual fund's post-close
    NAV revaluation can never spike the curve at the live points captured before
    it (see the module docstring). The live EUR→USD spot at the capture instant
    is stored alongside, so the point can later be re-expressed in either currency
    at that minute's *true* rate rather than a single uniform conversion.

    Best-effort and self-pruning: returns ``True`` when a sample was written,
    ``False`` when the market is closed, the dedupe floor suppressed it, the
    intraday sleeve was still loading (some holding lacked a price/FX rate, so a
    sample then would omit it and spike the curve — see
    :func:`_intraday_sleeve_complete`), or a holding's price was **outdated** —
    stamped to an earlier session than this capture (see
    :func:`_intraday_sleeve_fresh`), so the whole portfolio value is dropped until
    that holding's current-session price is recovered. Opens its own sessions (it
    runs from the background refresh thread) and never raises — a capture failure
    must never break a price refresh.

    ``positions`` lets the refresh tick hand over the holdings it already computed
    after this tick's prices landed (they must be that fresh), saving a recompute.
    """
    now = now or datetime.now(UTC)
    if not is_us_market_open(now):
        return False

    from investment_dashboard.db import (  # noqa: PLC0415
        cache_write_session,
        ledger_session_scope,
    )
    from investment_dashboard.services import (  # noqa: PLC0415
        feed_stall_service,
        fx_service,
        positions_service,
    )

    # A stalled feed keeps answering with frozen quotes: a point now would draw a
    # flat line and then a jump when quotes move again. Store nothing and leave a
    # gap that the intraday re-pull can fill once the provider has the bars.
    if feed_stall_service.is_stalled():
        return False

    captured_at = _to_naive_utc(now)
    try:
        with ledger_session_scope() as session:
            if positions is None:
                positions = positions_service.compute_positions(session)
            # Guard against a partly-loaded portfolio (e.g. the user just opened
            # the app and not every price/FX rate has arrived): a sample that
            # silently omits a still-loading holding would punch a spurious
            # dip/spike into the curve. Drop it and let a later, complete refresh
            # recapture this instant cleanly.
            if not _intraday_sleeve_complete(positions):
                return False
            # Guard against an *outdated* holding price: if any intraday-priced
            # holding is still showing a previous session's close (its today bar
            # failed to land — rate-limited/deferred/provider stalled), the total
            # would blend a stale price with the live ones. Ignore the whole
            # portfolio value until that holding's current-session price recovers.
            if not _intraday_sleeve_fresh(session, positions, last_session_date(now)):
                return False
            value_eur = market_value_eur(positions)
            # The EUR value above is at today's spot; record that same spot so the
            # USD view of this point is the FX-free price-only figure.
            fx_eur_usd = fx_service.get_rate_eur_to_quote(session, exchange_today(), quote="USD")
            # Stored USD is the native sum (never ``value_eur * fx``).
            value_usd = market_value_usd(positions, fx_eur_usd)
            with cache_write_session(session) as cache:
                last = intraday_repo.latest(cache)
                if (
                    last is not None
                    and (captured_at - last.captured_at).total_seconds() < MIN_CAPTURE_GAP_SECONDS
                ):
                    return False
                intraday_repo.insert_sample(cache, captured_at, value_eur, fx_eur_usd, value_usd)
                # Each holding's price at this instant, next to the portfolio sample.
                live_priced = [
                    p
                    for p in positions
                    if p.shares > _MIN_SHARES
                    and is_intraday_priced(p)
                    and p.current_price_native is not None
                ]
                _store_holding_prices(cache, _holding_prices_at(live_priced, {}, [captured_at]))
                intraday_repo.delete_before(cache, week_window_start_utc(now))
                _prune_holding_prices(cache, week_window_start_utc(now))
            # Keep the session boundary rates in the ledger tier before cache samples
            # are pruned. This is best-effort so it cannot interrupt intraday capture.
            try:
                from investment_dashboard.services import (  # noqa: PLC0415
                    fx_session_rates_service,
                )

                fx_session_rates_service.record_once_per_day(session, now=now)
            except Exception:  # pragma: no cover - defensive
                log.warning("FX session rates recording failed", exc_info=True)
    except Exception:  # pragma: no cover - defensive: capture is best-effort
        log.warning("intraday value capture failed", exc_info=True)
        return False
    log.debug(
        "intraday capture @ %s: market-component €%s (fx EUR/USD=%s)",
        captured_at,
        value_eur,
        fx_eur_usd,
    )
    return True


def day_series_market_eur(
    session: Session, *, now: datetime | None = None
) -> list[tuple[datetime, Decimal]]:
    """Return ``[(captured_at_utc, market_value_eur), ...]`` for the current session.

    Oldest first. ``captured_at`` is a naive UTC timestamp; the caller localises
    it for display and adds the cash + NAV base. Merges reconstructed + live
    samples. Empty when nothing has been captured or reconstructed yet.
    """
    return [(at, eur) for at, eur, _ in day_series_with_fx(session, now=now)]


def day_series_with_fx(
    session: Session, *, now: datetime | None = None
) -> list[tuple[datetime, Decimal, Decimal | None]]:
    """Return ``[(captured_at_utc, market_value_eur, fx_eur_usd), ...]``, oldest first.

    The FX-aware companion to :func:`day_series_market_eur`: ``fx_eur_usd`` is the
    EUR→USD spot (USD per 1 EUR) struck at each sample's own instant, so the
    render can re-express the curve at the true per-timestamp rate. ``None`` for
    points whose rate was never recorded (legacy rows / no rate sourced), letting
    the caller fall back to today's spot for those.
    """
    from investment_dashboard.db import cache_read_session  # noqa: PLC0415

    now = now or datetime.now(UTC)
    start, end = session_window_utc(now)
    with cache_read_session(session) as cache:
        rows = intraday_repo.list_in_range(cache, start, end)
    return [(r.captured_at, _row_eur(r), r.fx_eur_usd) for r in rows]


def fx_samples_between(
    session: Session, start: datetime, end: datetime
) -> list[tuple[datetime, Decimal]]:
    """Return stored positive ``(captured_at_utc, EUR/USD)`` samples in the range.

    Reads the cache tier only; callers can use this to retain rates before the
    short-lived intraday sample window is pruned.
    """
    from investment_dashboard.db import cache_read_session  # noqa: PLC0415

    with cache_read_session(session) as cache:
        rows = intraday_repo.list_in_range(cache, start, end)
    return [
        (row.captured_at, row.fx_eur_usd)
        for row in rows
        if row.fx_eur_usd is not None and row.fx_eur_usd > 0
    ]


def session_close_fx(session: Session, *, now: datetime | None = None) -> Decimal | None:
    """The EUR→USD rate (USD per 1 EUR) struck at the most recent session's close.

    Intraday samples are captured *only while the US market is open*
    (:func:`record_if_market_open`), each stamped with the live EUR/USD spot at
    that instant. The newest sample of the current "Day" session therefore carries
    the rate as the session settled — the **session-close FX** the live 1D/1W
    curves freeze their EUR view to overnight so their market-day trajectory does
    not slide with after-hours FX (see
    :mod:`investment_dashboard.domain.session_fx`).

    Returns the latest non-null rate among the session's samples, or ``None`` when
    no session sample carries a rate yet (the freeze then degrades to the live
    spot). Reads only the cached samples — no network.
    """
    samples = day_series_with_fx(session, now=now)
    for _at, _market_eur, fx in reversed(samples):
        if fx is not None and fx > 0:
            return fx
    return None


def session_open_fx(session: Session, *, now: datetime | None = None) -> Decimal | None:
    """The EUR→USD rate (USD per 1 EUR) struck around the current session's **open**.

    The mirror of :func:`session_close_fx`: intraday samples are captured *only
    while the US market is open* (:func:`record_if_market_open`), each stamped with
    the live EUR/USD spot at that instant, so the **oldest** sample of the current
    "Day" session carries the rate roughly as the session opened. This is the
    market-open FX anchor the Overview measures the live market-hours currency
    slice from while the session is running (so last night's overnight slice can be
    carved out as the remainder and survive the market start; see
    :mod:`investment_dashboard.domain.session_fx`).

    Returns the earliest non-null rate among the session's samples, or ``None``
    when no session sample carries a rate yet. Reads only the cached samples — no
    network. The day rule's figures use :func:`day_open_rate`, which adds a fallback.
    """
    samples = day_series_with_fx(session, now=now)
    for _at, _market_eur, fx in samples:
        if fx is not None and fx > 0:
            return fx
    return None


def sample_fx_at(
    session: Session, at: datetime, *, max_age: timedelta = timedelta(minutes=30)
) -> Decimal | None:
    """EUR/USD stored beside the newest intraday sample in ``[at - max_age, at]``.

    The rate struck at (or just before) the instant ``at``, from the per-instant rate
    every sample carries. ``None`` when no sample with a rate lies that close (samples
    exist only while the market trades and only for the retained week). No network.
    """
    from investment_dashboard.db import cache_read_session  # noqa: PLC0415

    end = _to_naive_utc(at)
    with cache_read_session(session) as cache:
        rows = intraday_repo.list_in_range(cache, end - max_age, end)
    for row in reversed(rows):
        if row.fx_eur_usd is not None and row.fx_eur_usd > 0:
            return row.fx_eur_usd
    return None


def stored_sample_rates(
    session: Session, start: datetime, end: datetime
) -> dict[datetime, Decimal]:
    """``{captured_at: EUR/USD}`` of the stored portfolio samples in ``[start, end]``.

    The per-instant rate each sample carries (samples without one are left out).
    A pure read, no network: the holding deep-dive's 1D/1W EUR line uses it.
    """
    from investment_dashboard.db import cache_read_session  # noqa: PLC0415

    with cache_read_session(session) as cache:
        rows = intraday_repo.list_in_range(cache, start, end)
    return {
        r.captured_at: r.fx_eur_usd for r in rows if r.fx_eur_usd is not None and r.fx_eur_usd > 0
    }


@dataclass(frozen=True)
class SampleAt:
    """A stored intraday sample: the intraday-priced holdings' value and the rate then."""

    market_eur: Decimal
    #: Native-USD market component (FX-free); ``None`` for a legacy row without it.
    market_usd: Decimal | None
    fx_eur_usd: Decimal
    captured_at: datetime | None = None


def _sample_from_rows(rows: list[IntradayValue], *, earliest: bool = False) -> SampleAt | None:
    seq = rows if earliest else reversed(rows)
    for row in seq:
        if row.fx_eur_usd is not None and row.fx_eur_usd > 0:
            return SampleAt(
                _row_eur(row),
                row.market_value_usd,
                row.fx_eur_usd,
                captured_at=row.captured_at,
            )
    return None


def sample_at(
    session: Session, at: datetime, *, max_age: timedelta = timedelta(minutes=30)
) -> SampleAt | None:
    """The newest stored intraday sample near ``at`` that carries a rate.

    First searches ``[at - max_age, at]`` for the newest sample with a valid
    ``fx_eur_usd``. When none lies that close and ``at`` sits inside a trading
    session (or within ``max_age`` after its close), falls back to the newest
    earlier sample within that same session (``[open, at]``), or — if ``at`` is
    just after the open before the first sample landed — the earliest sample in
    ``(at, min(close, at + 5 min)]`` within that session. Never crosses into an
    earlier session. No network.
    """
    from investment_dashboard.db import cache_read_session  # noqa: PLC0415

    end = _to_naive_utc(at)
    with cache_read_session(session) as cache:
        rows = intraday_repo.list_in_range(cache, end - max_age, end)
        found = _sample_from_rows(rows)
        if found is not None:
            return found
        day = session_date_of(end)
        if not _is_trading_day(day):
            return None
        open_utc = _session_open_utc(day)
        close_utc = _session_close_utc(day)
        if not (open_utc <= end <= close_utc + max_age):
            return None
        session_rows = intraday_repo.list_in_range(cache, open_utc, end)
        found = _sample_from_rows(session_rows)
        if found is not None:
            return found
        lookahead_end = min(close_utc, end + timedelta(minutes=5))
        if lookahead_end > end:
            after_rows = [
                r
                for r in intraday_repo.list_in_range(cache, end, lookahead_end)
                if r.captured_at > end
            ]
            return _sample_from_rows(after_rows, earliest=True)
    return None


def day_open_rate(session: Session, *, now: datetime | None = None) -> Decimal | None:
    """The open rate the DAY RULE splits on (A = previous close rate -> this rate).

    :func:`session_open_fx` when a session sample carries a rate. When none does
    (nothing was captured or reconstructed for that session, for example the server
    was down and the feed served no bars), the ECB reference rate **dated on the
    session day itself** stands in: that fixing is struck at 14:15 CET, always
    before the 09:30 ET open, so last night's currency move is not silently counted
    as zero. Never a forward-filled earlier day's rate (that would be the previous
    close again and say "nothing moved overnight"). ``None`` when neither exists.
    Every day-split figure (hero, holdings rows, the tick) goes through here so they
    cannot disagree; the currency box keeps its own anchor rules. No network.
    """
    from investment_dashboard.services import fx_service  # noqa: PLC0415

    now = now or datetime.now(UTC)
    rate = session_open_fx(session, now=now)
    if rate is not None and rate > 0:
        return rate
    return fx_service.get_settled_rate_on(session, last_session_date(now), quote="USD")


def _market_component_pivot_eur(
    priced: list[Position],
    price_lookups: dict[str, Callable[[datetime], Decimal | None]],
    at: datetime,
    *,
    fx_t: Decimal | None,
    base_fx: Decimal | None,
) -> Decimal:
    """EUR pivot of the intraday-priced sleeve at instant ``at``.

    ``Σ value_i · price_i(at)/close_i``, with each USD-booked holding's *derived*
    EUR pivot rebased from the day's settled rate (``base_fx``, baked into
    ``current_value_eur``) to this minute's rate (``fx_t``) so the EUR view tracks
    per-minute FX while the native USD value stays FX-free (recovered at render by
    removing exactly this rate). A symbol the feed served no bar for — or one whose
    bar is a corrupt non-positive close (a known feed glitch that elsewhere flags
    an instrument as anomalous) — is carried at a flat ratio of 1 rather than
    punching a spurious spike into the curve.

    ``price_lookups`` maps each symbol to a forward-fill closure built once via
    :func:`_make_forward_fill`, so repricing many instants never re-sorts a
    symbol's bars per point.
    """
    market = Decimal(0)
    for p in priced:
        lookup = price_lookups.get(p.instrument.symbol)
        price_t = lookup(at) if lookup is not None else None
        if price_t is None or price_t <= 0:
            price_t = p.current_price_native
        ratio = price_t / p.current_price_native  # type: ignore[operator]
        contrib = p.current_value_eur * ratio
        if fx_t and base_fx and _is_usd_native(p):
            contrib = contrib * base_fx / fx_t
        market += contrib
    return market


def _make_forward_fill(
    bars: dict[datetime, Decimal],
) -> Callable[[datetime], Decimal | None]:
    """Build a forward-fill lookup over ``bars`` that sorts the keys only once.

    Returns a closure mapping an instant to the latest bar value at or just before
    it (or the earliest bar when every bar is later), via binary search — matching
    :func:`_forward_filled` exactly but without re-sorting on every call, so a hot
    loop repricing many instants over the same bars stays cheap.
    """
    if not bars:
        return lambda _at: None
    times = sorted(bars)
    values = [bars[t] for t in times]

    def lookup(at: datetime) -> Decimal | None:
        idx = bisect_right(times, at)
        return values[idx - 1] if idx else values[0]

    return lookup


def _forward_filled(bars: dict[datetime, Decimal], at: datetime) -> Decimal | None:
    """Latest bar value at/just-before ``at`` (or the earliest, if all later).

    Convenience wrapper over :func:`_make_forward_fill` for a single lookup; hot
    loops should build the closure once and reuse it instead.
    """
    return _make_forward_fill(bars)(at)


def reconstruct_last_session(
    session: Session,
    *,
    now: datetime | None = None,
    force: bool = False,
    replace_disagreeing: bool = False,
    fetcher: object | None = None,
    fx_fetcher: object | None = None,
    fx_fallback_fetcher: object | None = None,
    interval: str = RECONSTRUCT_INTERVAL,
) -> int:
    """Backfill the most recent session's intraday curve from the price feed.

    ``replace_disagreeing`` (the manual reload) also drops live points that sit
    on a provider bar's slot yet differ from it by more than
    :data:`DISAGREE_FRACTION` (a bad print or half-loaded portfolio captured
    live), so the bar takes their place.

    Fetches ~5-minute intraday bars for the held, intraday-priced instruments on
    the last trading day and records the *market component* per bar — the EUR
    value of those holdings, ``Σ value_i · price_i(t)/close_i``, each USD-booked
    holding re-marked at that minute's **own** EUR/USD rate (from intraday
    ``EURUSD=X`` bars) rather than the day's single settled spot, and the rate
    itself stored alongside. The constant cash + NAV base is added at render time,
    so a holding the feed served no bars for is simply carried flat and the
    reconstruction is on the same basis as the live captures.

    Only *gaps* are filled: a 5-minute mark already captured live is skipped, so
    a live-watched stretch keeps its denser real points.

    Idempotent and guarded: it runs the network fetch at most once per session
    (tracked in ``app_config``) unless ``force`` is set. Best-effort — returns
    the number of points written (0 on any failure / no data), never raises.
    ``fetcher`` / ``fx_fetcher`` override the intraday price / FX sources in tests;
    ``fx_fallback_fetcher`` overrides the budget-gated Tiingo intraday-FX backup
    consulted (yfinance-first) when the primary FX feed serves nothing.
    """
    now = now or datetime.now(UTC)
    session_date = last_session_date(now)
    with _reconstruct_lock:
        # Skip the network fetch only once the session is *adequately covered*.
        # The per-session marker alone is not enough, and neither is a mere
        # presence test: a first attempt that wrote nothing — or only a stray bar
        # before the feed stalled / before the rest of the day's bars published —
        # would otherwise pin a gappy curve for the rest of the session (it is
        # never retried). Re-running while the session is under-covered means the
        # last market day always fills in, no matter when the app is opened (e.g.
        # before the next session's open) or how the prior fetch fared. A portfolio
        # with no intraday-priced holdings still short-circuits cheaply inside
        # ``_reconstruct_session`` (before any network call), so this never spams
        # the feed for a genuinely empty day.
        if (
            not force
            and _already_reconstructed(session, session_date)
            and _session_is_covered(session, session_date, now)
        ):
            return 0
        try:
            written = _reconstruct_session(
                session,
                session_date,
                replace_disagreeing=replace_disagreeing,
                fetcher=fetcher,
                fx_fetcher=fx_fetcher,
                fx_fallback_fetcher=fx_fallback_fetcher,
                interval=interval,
            )
        except Exception:  # pragma: no cover - defensive: best-effort backfill
            log.warning("intraday session reconstruction failed", exc_info=True)
            return 0
        # Mark the attempt done either way so a holiday / empty day doesn't
        # re-hit the network on every page load; ``force`` bypasses the guard.
        _mark_reconstructed(session, session_date)
        log.info(
            "intraday reconstruct for %s: backfilled %d point(s) (force=%s)",
            session_date,
            written,
            force,
        )
        return written


def _intraday_fx_fallback(
    start_day: date,
    end_day: date,
    *,
    interval: str,
    injected: object | None,
    allow_default: bool,
) -> dict[datetime, Decimal]:
    """Best-effort secondary intraday EUR/USD bars to fill a yfinance FX gap.

    Engaged only after the keyless yfinance intraday feed returned nothing, so
    yfinance is always tried first. ``injected`` overrides the source in tests;
    otherwise the real budget-gated Tiingo secondary
    (:func:`fx_service.intraday_fx_bars_via_tiingo`) runs only on the production
    path (``allow_default`` — i.e. the caller didn't inject its own FX fetcher),
    so a test wiring a fake ``fx_fetcher`` never reaches for a token / keyring or
    the network. These are *historical* last-session bars, never a live weekend
    spot, so the fallback is valid even while the spot-FX market is shut.
    """
    if injected is not None:
        try:
            bars = injected(start_day, end_day, interval=interval)  # type: ignore[operator]
        except Exception:  # pragma: no cover - defensive: best-effort overlay
            log.warning("injected intraday FX fallback failed", exc_info=True)
            return {}
        return dict(bars) if bars else {}
    if not allow_default:
        return {}
    from investment_dashboard.services import fx_service  # noqa: PLC0415

    return fx_service.intraday_fx_bars_via_tiingo(start_day, end_day, interval=interval)


def _reconstruct_session(
    session: Session,
    session_date: date,
    *,
    fetcher: object | None,
    fx_fetcher: object | None = None,
    fx_fallback_fetcher: object | None = None,
    replace_disagreeing: bool = False,
    interval: str = RECONSTRUCT_INTERVAL,
) -> int:
    from investment_dashboard.adapters import yfinance_client  # noqa: PLC0415
    from investment_dashboard.db import cache_read_session, cache_write_session  # noqa: PLC0415
    from investment_dashboard.services import (  # noqa: PLC0415
        fx_service,
        positions_service,
        prices_service,
    )

    positions = positions_service.compute_positions(session, as_of=session_date)
    priced = [
        p
        for p in positions
        if p.shares > _MIN_SHARES
        and p.current_price_native is not None
        and p.current_price_native != 0
        and p.current_value_eur != 0
        and is_intraday_priced(p)
    ]
    if not priced:
        return 0

    symbols = sorted({p.instrument.symbol for p in priced})
    # Instrument mapping: provider tickers, and no fetch for manual/delisted ones.
    fetch = prices_service.via_provider_symbols(
        session, fetcher or yfinance_client.fetch_intraday_closes
    )
    bars_by_symbol: dict[str, dict[datetime, Decimal]] = fetch(  # type: ignore[operator]
        symbols, session_date, interval=interval
    )
    bar_times = sorted({t for bars in bars_by_symbol.values() for t in bars})
    if not bar_times:
        return 0

    # Per-timestamp EUR/USD bars so the *derived* EUR pivot of each USD-booked
    # holding can be expressed at the rate actually struck at that minute. USD is
    # the booked currency and stays FX-free (price only); only the EUR view needs
    # a rate. ``base_fx`` is the settled rate the positions' EUR values are already
    # expressed at, used to rebase the pivot to each minute's rate. Both are
    # best-effort: a missing intraday rate forward-fills / falls back to
    # ``base_fx``, leaving the pivot at the day's settled rate rather than failing.
    needs_fx = any(_is_usd_native(p) for p in priced)
    base_fx = fx_service.get_rate_eur_to_quote(session, session_date, quote="USD")
    fx_bars: dict[datetime, Decimal] = {}
    if needs_fx and base_fx:
        fx_fetch = fx_fetcher or yfinance_client.fetch_eur_usd_intraday
        try:
            fx_bars = fx_fetch(  # type: ignore[operator]
                session_date, interval=interval
            )
        except Exception:  # pragma: no cover - defensive: FX overlay is best-effort
            log.warning("intraday EUR/USD reconstruction fetch failed", exc_info=True)
            fx_bars = {}
        if not fx_bars:
            # yfinance served no intraday FX (outage / a quiet weekend row): let the
            # budget-gated Tiingo secondary fill the *historical* last-session rate.
            # yfinance always runs first; this never fires a live weekend spot.
            fx_bars = _intraday_fx_fallback(
                session_date,
                session_date,
                interval=interval,
                injected=fx_fallback_fetcher,
                allow_default=fx_fetcher is None,
            )

    # Backfill gaps only: keep every instant already captured live and skip any
    # reconstructed bar that falls inside a live sample's slot, so a live-watched
    # stretch keeps its denser real points.
    with cache_read_session(session) as cache:
        live_rows = [
            (r.captured_at, _row_eur(r))
            for r in intraday_repo.list_in_range(
                cache, _session_start_utc(session_date), bar_times[-1]
            )
        ]
    live_times = [t for t, _ in live_rows]

    written = 0
    # Build each forward-fill lookup once (sorts per symbol a single time) so the
    # per-instant repricing below never re-sorts a symbol's bars per point.
    price_lookups = {sym: _make_forward_fill(bars) for sym, bars in bars_by_symbol.items()}
    fx_lookup = _make_forward_fill(fx_bars)

    if replace_disagreeing and live_rows:
        bar_values = _reconstruct_session_samples(
            bar_times,
            priced,
            price_lookups,
            fx_lookup,
            base_fx=base_fx,
            fx_present=bool(fx_bars),
        )
        bad = _disagreeing_live_points(live_rows, bar_values)
        if bad:
            with cache_write_session(session) as cache:
                intraday_repo.delete_at(cache, bad)
                _drop_holding_prices_at(cache, bad)
            log.info("replaced %d live graph point(s) that disagreed with the bars", len(bad))
            dropped = set(bad)
            live_times = [t for t in live_times if t not in dropped]
    # Reprice every bar instant via the *shared* per-session reconstruction core,
    # skipping any slot already covered by a live sample so a live-watched stretch
    # keeps its denser real points. The same core builds the 1W path's gap days
    # (:func:`_build_week_day_samples`), so the 1-day slice of the week is the
    # identical dense reconstruction as this standalone 1D curve.
    samples = _reconstruct_session_samples(
        bar_times,
        priced,
        price_lookups,
        fx_lookup,
        base_fx=base_fx,
        fx_present=bool(fx_bars),
        skip=lambda t: _covered_by_live(live_times, t, _half_window(interval)),
    )
    usd_at = _usd_by_instant(priced, bars_by_symbol, samples)
    holding_prices = _holding_prices_at(priced, bars_by_symbol, [t for t, _m, _fx in samples])
    with cache_write_session(session) as cache:
        for t, market, point_fx in samples:
            intraday_repo.insert_sample(cache, t, market, point_fx, usd_at.get(t))
            written += 1
        _store_holding_prices(cache, holding_prices)
        intraday_repo.delete_before(cache, _week_window_start_for(session_date))
        _prune_holding_prices(cache, _week_window_start_for(session_date))
    return written


def _reconstruct_session_samples(
    bar_times: list[datetime],
    priced: list[Position],
    price_lookups: dict[str, Callable[[datetime], Decimal | None]],
    fx_lookup: Callable[[datetime], Decimal | None],
    *,
    base_fx: Decimal | None,
    fx_present: bool,
    skip: Callable[[datetime], bool] | None = None,
) -> list[tuple[datetime, Decimal, Decimal | None]]:
    """Reprice each bar instant into a ``(t, market_value_eur, fx_eur_usd)`` sample.

    The **one** per-session reconstruction shared by the "1 Day"
    (:func:`_reconstruct_session`) and "1 Week" (:func:`_build_week_day_samples`)
    paths, so both lay down the identical dense 5-minute curve for a session and
    the 1-day slice of the week equals the standalone 1D curve by construction
    (``legacy/v5:docs/graph-unification-plan.md`` C8).

    Records the intraday-priced (market) component only — the cash + NAV base is
    reapplied at render time, keeping reconstruction on the same basis as the live
    captures. ``fx_t`` is the rate struck at this minute (forward-filled), or the
    day's settled spot (``base_fx``) when no intraday FX is available. ``skip``
    (1D path) drops any instant already covered by a live sample so a live-watched
    stretch keeps its denser real points.
    """
    samples: list[tuple[datetime, Decimal, Decimal | None]] = []
    for t in bar_times:
        if skip is not None and skip(t):
            continue
        fx_t = fx_lookup(t) if fx_present else None
        point_fx = fx_t or base_fx
        market = _market_component_pivot_eur(priced, price_lookups, t, fx_t=fx_t, base_fx=base_fx)
        samples.append((t, market, point_fx))
    return samples


#: A live point differing from the provider's bar in the same slot by more than
#: this fraction of the value is treated as bad and replaced on a manual reload.
#: 0.5 % of the market component is far beyond what a minute of trading moves a
#: diversified ETF portfolio, yet catches a half-loaded or stale-blended capture.
DISAGREE_FRACTION = Decimal("0.005")


def _disagreeing_live_points(
    live_rows: list[tuple[datetime, Decimal]],
    bar_values: list[tuple[datetime, Decimal, Decimal | None]],
) -> list[datetime]:
    """Live instants whose value is far from the bar sharing their slot."""
    bars = sorted((t, v) for t, v, _ in bar_values)
    bar_times = [t for t, _ in bars]
    out: list[datetime] = []
    for at, value in live_rows:
        i = bisect_right(bar_times, at)
        nearest = [bars[k] for k in (i - 1, i) if 0 <= k < len(bars)]
        near = [
            v
            for t, v in nearest
            if abs((t - at).total_seconds()) <= RECONSTRUCT_COVERAGE_GAP_SECONDS
        ]
        if not near:
            continue
        ref = min(near, key=lambda v: abs(v - value))
        if ref and abs(value - ref) / abs(ref) > DISAGREE_FRACTION:
            out.append(at)
    return out


def _covered_by_live(
    live_times: list[datetime],
    at: datetime,
    half_window: float = RECONSTRUCT_COVERAGE_GAP_SECONDS,
) -> bool:
    """Whether a live sample sits within the coverage half-window of ``at``."""
    return any(abs((t - at).total_seconds()) <= half_window for t in live_times)


def _half_window(interval: str) -> float:
    """Half a bar width (at least 30 s): a finer reload fills smaller gaps."""
    return max(30.0, interval_seconds(interval) / 2)


def _already_reconstructed(session: Session, session_date: date) -> bool:
    return app_config_service.get(session, _RECONSTRUCTED_KEY) == session_date.isoformat()


def _session_is_covered(session: Session, session_date: date, now: datetime) -> bool:
    """Whether the stored "1 Day" samples *adequately cover* ``session_date``.

    A coverage test, not a mere presence test. Used to decide whether a
    reconstruction marked "done" can be trusted: a prior attempt that landed
    nothing, a single stray bar, or only the morning before the feed stalled
    leaves the curve gappy yet would pass an "any sample exists" check and pin the
    done-marker for the rest of the session (it is never retried). The session is
    judged covered only when the stored samples all hold:

    * at least :data:`RECONSTRUCT_MIN_COVERAGE_SAMPLES` points;
    * a first→last span of at least :data:`RECONSTRUCT_COVERAGE_FRACTION` of the
      session elapsed so far (catches a morning-only / trailing-stalled curve); and
    * no *internal hole* — neither the gap from the open to the first sample nor
      any gap between consecutive samples reaches :data:`RECONSTRUCT_MAX_GAP_SECONDS`
      (catches a midday stall the span test cannot see, where captures stopped and
      later resumed, leaving a flat straight line across the gap — and a coarse
      legacy 15-min cadence, which is re-pulled and densified to the 5-min grid).

    Any failure re-pulls to fill the gaps (cheap — yfinance is unmetered). The
    next render's reconstruction lays its 5-min grid across the hole, after which
    the session reads as covered and the re-pulling stops.
    """
    from investment_dashboard.db import cache_read_session  # noqa: PLC0415

    start = _session_start_utc(session_date)
    end = _session_start_utc(session_date + timedelta(days=1))
    with cache_read_session(session) as cache:
        times = sorted(r.captured_at for r in intraday_repo.list_in_range(cache, start, end))
    if len(times) < RECONSTRUCT_MIN_COVERAGE_SAMPLES:
        return False
    open_utc = _session_open_utc(session_date)
    elapsed_end = min(_to_naive_utc(now), _session_close_utc(session_date))
    expected_span = (elapsed_end - open_utc).total_seconds()
    if expected_span <= 0:
        # Before the open there is no span to require; any stored samples suffice.
        return True
    actual_span = (times[-1] - times[0]).total_seconds()
    if Decimal(actual_span) < RECONSTRUCT_COVERAGE_FRACTION * Decimal(expected_span):
        return False
    # No internal hole: measure the open→first gap and every consecutive gap so an
    # early premarket point can't mask a missing morning. A hole of the tolerance
    # or wider means data is missing mid-session (or the curve is only at the
    # legacy coarse cadence), so re-pull to fill / densify it.
    return _max_gap_seconds([open_utc, *times]) < RECONSTRUCT_MAX_GAP_SECONDS


def day_graph_covered(session: Session, *, now: datetime | None = None) -> bool:
    """Whether the last session's "1 Day" samples adequately cover it so far (read-only).

    The cheap check the refresh tick uses to skip :func:`backfill_graphs` while
    the live captures keep the curve whole (see :func:`_session_is_covered`).
    """
    now = now or datetime.now(UTC)
    return _session_is_covered(session, last_session_date(now), now)


def _max_gap_seconds(times: list[datetime]) -> float:
    """Largest gap (seconds) between consecutive instants in ``times`` (sorted).

    ``0`` for fewer than two instants. Used to spot an internal hole in an
    otherwise well-spanned "1 Day" curve — the span test only sees first→last.
    """
    ordered = sorted(times)
    if len(ordered) < 2:
        return 0.0
    return max((b - a).total_seconds() for a, b in pairwise(ordered))


def _mark_reconstructed(session: Session, session_date: date) -> None:
    app_config_service.set_value(session, _RECONSTRUCTED_KEY, session_date.isoformat())


def recent_trading_sessions(
    now: datetime | None = None, *, count: int = WEEK_SESSIONS
) -> list[date]:
    """The most recent ``count`` trading sessions, oldest first.

    Anchored on :func:`last_session_date` and walked back over weekends/holidays
    with :func:`previous_trading_session`, so the "Week" curve always spans real
    sessions rather than a fixed seven calendar days.
    """
    day = last_session_date(now)
    days = [day]
    for _ in range(max(0, count - 1)):
        day = previous_trading_session(day)
        days.append(day)
    return sorted(days)


def _week_window_start_for(anchor: date) -> datetime:
    """Naive-UTC start of the oldest session in the week window ending ``anchor``.

    Walks back :data:`WEEK_SESSIONS` − 1 trading sessions from ``anchor`` (the
    most recently started session) and returns 00:00 exchange-time of that oldest
    day. This is the prune cutoff for the intraday cache: everything from here up
    to the live tip is the rolling week the "1 Week" curve reuses, so a sample is
    only dropped once it ages out of the whole window rather than out of a single
    session.
    """
    day = anchor
    for _ in range(max(0, WEEK_SESSIONS - 1)):
        day = previous_trading_session(day)
    return _session_start_utc(day)


def week_window_start_utc(now: datetime | None = None) -> datetime:
    """Naive-UTC start of the oldest session in the current week window."""
    return _week_window_start_for(last_session_date(now))


def _pick_session_points(bar_times: list[datetime]) -> list[datetime]:
    """Return a day's bar instants to plot — *all* of them, chronologically.

    The week curve is sourced at :data:`WEEK_INTERVAL` (5-minute) bars with no
    token/credit limit, so every sourced bar is kept rather than thinned to a few
    representative points: a full trading day yields ~78 genuine 5-minute marks,
    giving the curve the same dense intraday shape as the standalone 1D curve.
    De-duplicates and sorts defensively; the open and close stay exact as the
    first and last instants.
    """
    return sorted(set(bar_times))


def _week_day_is_covered(
    session_date: date,
    anchor: date,
    now: datetime,
    sample_times: list[datetime],
    max_gap_seconds: float = WEEK_MAX_GAP_SECONDS,
    check_tail: bool = False,
) -> bool:
    """Whether ``session_date``'s cached "1 Week" samples adequately cover it.

    Pure predicate over the day's stored sample instants (``sample_times``), so
    both the cache-first fetcher (:func:`week_series_with_fx`) and the read-only
    data-health probe (:func:`assess_graph_coverage`) judge "below target" the
    same way:

    * the in-progress *anchor* session is exempt — its close hasn't happened yet
      and it grows from today's dense live captures, so any sample counts; and
    * a *finished* session must carry the full representative span: at least
      :data:`WEEK_POINTS_PER_COMPLETE_SESSION` points, a first→last reach across
      at least :data:`WEEK_COVERAGE_FRACTION` of the open→close session, *and* no
      internal hole — neither the open→first gap nor any gap between consecutive
      samples may reach :data:`WEEK_MAX_GAP_SECONDS` (catches a missing morning, a
      midday stall the count + span tests cannot see, or a coarse legacy cadence).

    Too few points, points all clustered in one stretch, or a wide hole mid-day —
    means the day is below target (data is missing), so it reports uncovered to
    trigger a re-pull that supplements the gap.
    """
    if not sample_times:
        return False
    if session_date == anchor and _to_naive_utc(now) <= _session_close_utc(session_date):
        return True
    if len(sample_times) < WEEK_POINTS_PER_COMPLETE_SESSION:
        return False
    open_utc = _session_open_utc(session_date)
    session_span = (_session_close_utc(session_date) - open_utc).total_seconds()
    if session_span <= 0:
        return True
    actual_span = (sample_times[-1] - sample_times[0]).total_seconds()
    if Decimal(actual_span) < WEEK_COVERAGE_FRACTION * Decimal(session_span):
        return False
    # No internal hole: measure the open→first gap and every consecutive gap, so a
    # missing morning or a midday stall (which the span test cannot see) re-pulls
    # to fill it. A gap of 15 min or larger means several 5-minute bars are missing
    # (or the day is still at the legacy 15-min cadence and is densified to 5-min).
    edges = [open_utc, *sample_times]
    if check_tail:
        # A reload also demands the afternoon: a day whose captures stopped well
        # before the close would otherwise pass on its 60 % span alone.
        edges.append(_session_close_utc(session_date))
    return _max_gap_seconds(edges) < max_gap_seconds


def week_usd_by_instant(
    session: Session, *, now: datetime | None = None
) -> dict[datetime, Decimal]:
    """``{captured_at_utc: stored native USD market component}`` over the week window.

    The FX-free USD twin of :func:`week_series_with_fx` (call it first: it persists
    freshly sourced days). Rows without a stored USD value are left out.
    """
    from investment_dashboard.db import cache_read_session  # noqa: PLC0415

    now = now or datetime.now(UTC)
    sessions = recent_trading_sessions(now)
    if not sessions:
        return {}
    start = _session_start_utc(sessions[0])
    end = min(_to_naive_utc(now), _session_start_utc(sessions[-1] + timedelta(days=1)))
    with cache_read_session(session) as cache:
        rows = intraday_repo.list_in_range(cache, start, end)
    return {r.captured_at: r.market_value_usd for r in rows if r.market_value_usd is not None}


def week_series_with_fx(
    session: Session,
    *,
    now: datetime | None = None,
    force: bool = False,
    fetcher: object | None = None,
    fx_fetcher: object | None = None,
    fx_fallback_fetcher: object | None = None,
    interval: str = WEEK_INTERVAL,
) -> list[tuple[datetime, Decimal, Decimal | None]]:
    """All sourced 5-minute market-component samples over the week.

    Returns ``[(at_utc, market_value_eur, fx_eur_usd), ...]`` (oldest first) — the
    same shape as :func:`day_series_with_fx`, so the render path
    (:func:`build_week_value_series`) can reapply the cash + NAV base and convert
    to either currency with the identical per-minute FX model used by the "1 Day"
    curve. USD stays FX-free (booked currency); EUR is derived at each bar's own
    EUR/USD rate, so the two currency lines genuinely diverge across the week.

    Each session is repriced against *that day's* held positions (so a buy or
    sell mid-week is reflected), keeping *every* sourced 5-minute bar (~78/day)
    so the curve carries each day's full intraday shape — the same dense
    per-session reconstruction the standalone 1D curve uses, so the 1-day slice of
    the week is identical to it (``legacy/v5:docs/graph-unification-plan.md`` C8).

    **Cache-first.** The rolling-week intraday cache (live "1 Day" captures plus
    previously-fetched/reconstructed earlier days — all on the identical EUR
    market-component basis) is read first, and only sessions with *no* cached
    coverage trigger a network fetch. Today's dense live captures are therefore
    reused verbatim inside the week curve instead of being re-downloaded. Freshly
    fetched bars are *persisted* (same shape the "1 Day" path writes), so a later
    render serves them straight from cache, and each missing day is fetched at
    most once per session (guarded by :data:`_WEEK_FETCHED_PREFIX`).

    Best-effort and network-backed: returns ``[]`` when nothing is cached and no
    intraday bars could be sourced, letting the caller fall back to the daily
    snapshot series.

    ``force`` bypasses the per-session fetched-day guard so every uncovered day
    is re-pulled even if it was already attempted this anchor session — used by
    the historic re-download (e.g. after a cache reset), where the intraday
    samples are wiped but the ``app_config`` markers survive, which would
    otherwise leave the "1 Week" curve empty until the next anchor session.

    ``interval`` overrides the bar width used to reconstruct *gap* days (default
    :data:`WEEK_INTERVAL`); the centralized data export passes its configurable
    grid (e.g. ``"15m"``) so the blob's market-sleeve backbone can be denser.

    ``fx_fetcher`` overrides the primary (yfinance) intraday EUR/USD source and
    ``fx_fallback_fetcher`` the budget-gated Tiingo secondary consulted
    (yfinance-first) when that primary serves nothing — both for tests.
    """
    from investment_dashboard.db import cache_read_session  # noqa: PLC0415

    now = now or datetime.now(UTC)
    # `sessions` are NYSE session dates (ET) from `recent_trading_sessions` →
    # `last_session_date`, which resolves "today" in exchange time and rolls back
    # over weekends/holidays. So the week window — `sessions[0]` (oldest, the
    # prev-close/start anchor) through `sessions[-1]` (the live anchor) — is
    # already on the one ET clock the export and web companion share
    # (`legacy/v5:docs/time_alignment_plan.md`); do not regress it to a local-date picker.
    sessions = recent_trading_sessions(now)
    if not sessions:
        return []
    anchor = sessions[-1]
    week_start = _session_start_utc(sessions[0])
    window_end = min(_to_naive_utc(now), _session_start_utc(sessions[-1] + timedelta(days=1)))

    # 1. Cache first — the rolling week already on hand. A *completed* (earlier)
    #    session is covered only once it holds at least
    #    :data:`WEEK_POINTS_PER_COMPLETE_SESSION` points, so a partial earlier
    #    fetch or a single stray live capture no longer freezes a day at an
    #    incomplete curve — it is re-pulled to fill the gaps. The current/anchor
    #    session is exempt: its close may not have happened yet and it grows from
    #    today's dense live captures, so any sample counts and it is never
    #    re-downloaded (those live points are denser than a coarse re-fetch and
    #    must be preserved).
    with cache_read_session(session) as cache:
        cached = [
            (r.captured_at, _row_eur(r), r.fx_eur_usd)
            for r in intraday_repo.list_in_range(cache, week_start, window_end)
        ]

    def _is_covered(session_date: date) -> bool:
        start = _session_start_utc(session_date)
        end = _session_start_utc(session_date + timedelta(days=1))
        sample_times = sorted(at for at, _, _ in cached if start <= at < end)
        if not force:
            return _week_day_is_covered(session_date, anchor, now, sample_times)
        # A reload is stricter: a few-minute hole or a missing afternoon is filled
        # too (gaps only; stored finer samples are kept by the fetch).
        day_interval = effective_interval(interval, session_date, exchange_today(now))
        step = interval_seconds(day_interval)
        tolerance = min(WEEK_MAX_GAP_SECONDS, max(3 * step, 180))
        if not _week_day_is_covered(
            session_date, anchor, now, sample_times, max_gap_seconds=tolerance, check_tail=True
        ):
            return False
        # A finished day stored coarser than the reload resolution (say 10-minute
        # points when 5-minute bars are wanted) has no hole, yet can still be
        # upgraded: re-pull it unless it already holds most of the bars.
        if session_date == anchor and _to_naive_utc(now) <= _session_close_utc(session_date):
            return True
        span = (_session_close_utc(session_date) - _session_open_utc(session_date)).total_seconds()
        return span <= 0 or len(sample_times) >= WEEK_DENSITY_FRACTION * (span / step)

    # 2. Fetch only the gaps, and only days not already attempted this session
    #    (``force`` re-pulls every uncovered day regardless of the marker).
    to_fetch = [
        d
        for d in sessions
        if not _is_covered(d) and (force or not _week_day_fetched(session, d, anchor))
    ]

    fetched: list[tuple[datetime, Decimal, Decimal | None]] = []
    if to_fetch:
        fetched = _fetch_and_persist_week_days(
            session,
            to_fetch,
            anchor,
            week_start,
            fetcher=fetcher,
            fx_fetcher=fx_fetcher,
            fx_fallback_fetcher=fx_fallback_fetcher,
            interval=interval,
            today=exchange_today(now),
        )

    # 3. Merge cached + freshly fetched (disjoint by session), oldest first.
    merged: dict[datetime, tuple[datetime, Decimal, Decimal | None]] = {}
    for sample in [*cached, *fetched]:
        merged[sample[0]] = sample
    return sorted(merged.values(), key=lambda s: s[0])


def _priced_intraday_positions(session: Session, session_date: date) -> list[Position]:
    """Held, intraday-priced positions as of ``session_date`` (the week sleeve)."""
    from investment_dashboard.services import positions_service  # noqa: PLC0415

    return [
        p
        for p in positions_service.compute_positions(session, as_of=session_date)
        if p.shares > _MIN_SHARES
        and p.current_price_native is not None
        and p.current_price_native != 0
        and p.current_value_eur != 0
        and is_intraday_priced(p)
    ]


def _build_week_day_samples(
    session: Session,
    session_date: date,
    priced: list[Position],
    bars_by_symbol: dict[str, dict[datetime, Decimal]],
    fx_bars: dict[datetime, Decimal],
) -> list[tuple[datetime, Decimal, Decimal | None]]:
    """All 5-minute market-component samples for one session day.

    Reprices via the **shared** per-session reconstruction core
    (:func:`_reconstruct_session_samples`) — the same one the 1D path uses — so a
    week day is laid down at the identical 5-minute density as the standalone 1D
    curve. Unlike the 1D path it does not skip live-covered slots: the week merges
    cached + freshly fetched by timestamp (:func:`week_series_with_fx`), which
    dedupes against any live captures already on hand.
    """
    from investment_dashboard.services import fx_service  # noqa: PLC0415

    start = _session_start_utc(session_date)
    end = _session_start_utc(session_date + timedelta(days=1))
    day_symbols = {p.instrument.symbol for p in priced}
    day_bar_times = sorted(
        {t for sym in day_symbols for t in bars_by_symbol.get(sym, {}) if start <= t < end}
    )
    if not day_bar_times:
        return []
    base_fx = (
        fx_service.get_rate_eur_to_quote(session, session_date, quote="USD")
        if any(_is_usd_native(p) for p in priced)
        else None
    )
    # Build each forward-fill lookup once so repricing every 5-minute instant
    # below never re-sorts a symbol's bars per point.
    price_lookups = {sym: _make_forward_fill(bars) for sym, bars in bars_by_symbol.items()}
    fx_lookup = _make_forward_fill(fx_bars)
    return _reconstruct_session_samples(
        _pick_session_points(day_bar_times),
        priced,
        price_lookups,
        fx_lookup,
        base_fx=base_fx,
        fx_present=bool(fx_bars),
    )


def _near(sorted_times: list[datetime], at: datetime, half_window: float) -> bool:
    """Whether any of ``sorted_times`` lies within ``half_window`` seconds of ``at``."""
    i = bisect_right(sorted_times, at)
    return any(
        0 <= k < len(sorted_times) and abs((sorted_times[k] - at).total_seconds()) <= half_window
        for k in (i - 1, i)
    )


def _interval_runs(days: list[date], desired: str, today: date) -> list[tuple[str, list[date]]]:
    """Group ``days`` into ``(bar width, consecutive-ish days)`` yfinance requests.

    Each day gets :func:`effective_interval`; days sharing a width form one
    request, split so a 1-minute request never spans more than
    :data:`YF_1M_MAX_SPAN_DAYS` calendar days (yfinance rejects longer 1m spans).
    """
    runs: list[tuple[str, list[date]]] = []
    for day in sorted(days):
        width = effective_interval(desired, day, today)
        if runs:
            last_width, last_days = runs[-1]
            span_ok = width != "1m" or (day - last_days[0]).days <= YF_1M_MAX_SPAN_DAYS
            if last_width == width and span_ok:
                last_days.append(day)
                continue
        runs.append((width, [day]))
    return runs


def _fetch_run_with_fallback(
    fetch: object,
    symbols: list[str],
    run_days: list[date],
    wanted: str,
) -> tuple[dict[str, dict[datetime, Decimal]], str]:
    """One provider request for ``run_days``; when it serves nothing (or fails), a coarser width.

    The ladder only goes coarser (1m -> 2m -> 5m -> 15m -> 30m): a day at the edge of the
    1-minute window (or past it) still gets bars at the finest width the provider keeps.
    Returns the bars and the width they came at; every attempt goes to the activity log.
    """
    from investment_dashboard.activity_log import activity  # noqa: PLC0415

    ladder = (
        [wanted]
        if wanted not in _INTERVAL_FALLBACKS
        else list(_INTERVAL_FALLBACKS[_INTERVAL_FALLBACKS.index(wanted) :])
    )
    last: dict[str, dict[datetime, Decimal]] = {}
    for width in ladder:
        try:
            bars: dict[str, dict[datetime, Decimal]] = fetch(  # type: ignore[operator]
                symbols, run_days[0], run_days[-1], interval=width
            )
        except Exception:
            log.warning("week curve intraday fetch failed at %s", width, exc_info=True)
            activity("market_data").warning(
                "intraday bars %s..%s at %s: request failed", run_days[0], run_days[-1], width
            )
            continue
        count = sum(len(v) for v in bars.values())
        activity("market_data").info(
            "intraday bars %s..%s at %s: %d bars", run_days[0], run_days[-1], width, count
        )
        if count:
            return bars, width
        last = bars
    return last, ladder[-1]


def _fetch_and_persist_week_days(
    session: Session,
    to_fetch: list[date],
    anchor: date,
    week_start: datetime,
    *,
    fetcher: object | None,
    fx_fetcher: object | None,
    fx_fallback_fetcher: object | None = None,
    interval: str = WEEK_INTERVAL,
    today: date | None = None,
) -> list[tuple[datetime, Decimal, Decimal | None]]:
    """Fetch, build, persist and mark the uncovered week sessions in ``to_fetch``.

    Returns the freshly built samples (empty when the feed served no bars). Every
    attempted day is marked done so a quiet/offline day doesn't re-hit the network
    on every render this session; it is re-attempted once the anchor session rolls
    on. Best-effort: a network failure is logged and yields no samples.
    """
    from investment_dashboard.adapters import yfinance_client  # noqa: PLC0415
    from investment_dashboard.db import cache_read_session, cache_write_session  # noqa: PLC0415
    from investment_dashboard.services import prices_service  # noqa: PLC0415

    positions_by_day = {d: _priced_intraday_positions(session, d) for d in to_fetch}
    symbols = sorted({p.instrument.symbol for priced in positions_by_day.values() for p in priced})

    fetched: list[tuple[datetime, Decimal, Decimal | None]] = []
    usd_at: dict[datetime, Decimal | None] = {}
    if symbols:
        needs_fx = any(_is_usd_native(p) for priced in positions_by_day.values() for p in priced)
        fetch = prices_service.via_provider_symbols(
            session, fetcher or yfinance_client.fetch_intraday_closes_range
        )
        # One request per (bar width, <= 6-day span) run of days: the finest width
        # yfinance serves for the day's age (1m only for the last week, 2m for ~60
        # days, 5m otherwise), never finer than the caller asked for.
        today = today or exchange_today()
        runs = _interval_runs(to_fetch, interval, today)
        used_interval: dict[date, str] = {}
        bars_by_symbol: dict[str, dict[datetime, Decimal]] = {}
        fx_bars: dict[datetime, Decimal] = {}
        for wanted_interval, run_days in runs:
            run_bars, run_interval = _fetch_run_with_fallback(
                fetch, symbols, run_days, wanted_interval
            )
            for d in run_days:
                used_interval[d] = run_interval
            for sym, bars in run_bars.items():
                bars_by_symbol.setdefault(sym, {}).update(bars)
            if not (needs_fx and run_bars):
                continue
            fx_fetch = fx_fetcher or yfinance_client.fetch_eur_usd_intraday_range
            run_fx: dict[datetime, Decimal] = {}
            try:
                run_fx = fx_fetch(run_days[0], run_days[-1], interval=run_interval)  # type: ignore[operator]
            except Exception:  # pragma: no cover - defensive: FX overlay is best-effort
                log.warning("week curve EUR/USD fetch failed", exc_info=True)
            if not run_fx:
                # yfinance served no intraday FX over the window: let the budget-gated
                # Tiingo secondary fill the *historical* per-minute rates (yfinance
                # first; never a live weekend spot).
                run_fx = _intraday_fx_fallback(
                    run_days[0],
                    run_days[-1],
                    interval=run_interval,
                    injected=fx_fallback_fetcher,
                    allow_default=fx_fetcher is None,
                )
            fx_bars.update(run_fx)

        # Fill gaps only: a bar that falls in the slot of a stored (live, finer)
        # sample is not written, so a reload never replaces exact points.
        with cache_read_session(session) as cache:
            stored_times = sorted(
                r.captured_at
                for r in intraday_repo.list_in_range(
                    cache,
                    _session_start_utc(to_fetch[0]),
                    _session_start_utc(to_fetch[-1] + timedelta(days=1)),
                )
            )
        day_interval = {d: i for i, days in runs for d in days} | used_interval
        holding_prices: dict[str, dict[datetime, Decimal]] = {}
        for session_date in to_fetch:
            built = _build_week_day_samples(
                session, session_date, positions_by_day[session_date], bars_by_symbol, fx_bars
            )
            usd_at.update(_usd_by_instant(positions_by_day[session_date], bars_by_symbol, built))
            half = _half_window(day_interval.get(session_date, interval))
            stored_set = set(stored_times)
            kept = [s for s in built if s[0] in stored_set or not _near(stored_times, s[0], half)]
            fetched.extend(kept)
            day_prices = _holding_prices_at(
                positions_by_day[session_date], bars_by_symbol, [t for t, _m, _fx in kept]
            )
            for sym, rows in day_prices.items():
                holding_prices.setdefault(sym, {}).update(rows)

        # Persist what we sourced so the next render reads it from cache, and
        # prune anything older than the rolling week.
        if fetched:
            with cache_write_session(session) as cache:
                for t, market, point_fx in fetched:
                    intraday_repo.insert_sample(cache, t, market, point_fx, usd_at.get(t))
                _store_holding_prices(cache, holding_prices)
                intraday_repo.delete_before(cache, week_start)
                _prune_holding_prices(cache, week_start)

    for session_date in to_fetch:
        _mark_week_day_fetched(session, session_date, anchor)
    return fetched


def _week_day_fetched(session: Session, day: date, anchor: date) -> bool:
    """Whether ``day``'s week-curve bars were already fetched this anchor session."""
    return (
        app_config_service.get(session, f"{_WEEK_FETCHED_PREFIX}{day.isoformat()}")
        == anchor.isoformat()
    )


def _mark_week_day_fetched(session: Session, day: date, anchor: date) -> None:
    app_config_service.set_value(
        session, f"{_WEEK_FETCHED_PREFIX}{day.isoformat()}", anchor.isoformat()
    )


@dataclass(frozen=True)
class GraphCoverage:
    """Read-only verdict on whether the live intraday graphs reached target.

    ``day_below_target`` is set when the "1 Day" session has *finished* yet its
    stored curve never reached the coverage target (so it can no longer fill).
    ``week_days_below_target`` lists the finished "1 Week" sessions still short of
    their representative span. Both ignore the *in-progress* session, which is
    expected to still be filling, and any day on which nothing intraday is held
    (there is nothing to plot, so it is vacuously covered).
    """

    day_below_target: bool
    week_days_below_target: tuple[date, ...]

    @property
    def has_gaps(self) -> bool:
        return self.day_below_target or bool(self.week_days_below_target)


def assess_graph_coverage(session: Session, *, now: datetime | None = None) -> GraphCoverage:
    """Report which live intraday graphs are below target — read-only, no network.

    Mirrors the coverage predicates the backfill itself uses
    (:func:`_session_is_covered` for "1 Day", :func:`_week_day_is_covered` for
    "1 Week") so the Data Health surface flags exactly the days the backfill tried
    yet could not fill. Only *finished* sessions on which intraday-priced holdings
    were actually held are considered, so an in-progress (still-filling) session
    or a day with nothing to plot never raises a false alarm. Performs no network
    calls and writes nothing, so it is safe to call on every Data Health render.
    """
    from investment_dashboard.db import cache_read_session  # noqa: PLC0415

    now = now or datetime.now(UTC)
    now_naive = _to_naive_utc(now)

    # "1 Day": flag only once the session has closed and still fell short — while
    # it is open the reconstruction is expected to keep filling it.
    day = last_session_date(now)
    day_below_target = (
        now_naive > _session_close_utc(day)
        and bool(_priced_intraday_positions(session, day))
        and not _session_is_covered(session, day, now)
    )

    # "1 Week": each finished, held session that never reached its span target.
    # The in-progress *anchor* session is excluded here — it is still filling and
    # its coverage is represented by the "1 Day" check above, so it is never
    # double-flagged or flagged early.
    sessions = recent_trading_sessions(now)
    anchor = sessions[-1]
    finished_sessions = sessions[:-1]
    week_start = _session_start_utc(sessions[0])
    window_end = min(now_naive, _session_start_utc(sessions[-1] + timedelta(days=1)))
    with cache_read_session(session) as cache:
        cached_times = [
            r.captured_at for r in intraday_repo.list_in_range(cache, week_start, window_end)
        ]

    week_gaps: list[date] = []
    for session_date in finished_sessions:
        if not _priced_intraday_positions(session, session_date):
            continue
        start = _session_start_utc(session_date)
        end = _session_start_utc(session_date + timedelta(days=1))
        sample_times = sorted(t for t in cached_times if start <= t < end)
        if not _week_day_is_covered(session_date, anchor, now, sample_times):
            week_gaps.append(session_date)

    return GraphCoverage(day_below_target=day_below_target, week_days_below_target=tuple(week_gaps))


@dataclass(frozen=True)
class HoldingIntradayCoverage:
    """Read-only verdict on per-holding 1W intraday bar coverage (``kind="holding"``)."""

    missing_symbols: tuple[str, ...]
    missing_days_by_symbol: dict[str, tuple[date, ...]]

    @property
    def has_gaps(self) -> bool:
        return bool(self.missing_symbols)


def _holding_intraday_gaps(
    session: Session, *, now: datetime, only_symbol: str | None = None
) -> tuple[dict[str, list[date]], dict[str, list[date]]]:
    """Return ``(held_days_by_symbol, missing_days_by_symbol)`` over the 1W sessions."""
    from investment_dashboard.db import cache_read_session  # noqa: PLC0415
    from investment_dashboard.repositories import symbol_prices_repo  # noqa: PLC0415

    now_naive = _to_naive_utc(now)
    sessions = recent_trading_sessions(now)
    if not sessions:
        return {}, {}
    anchor = sessions[-1]
    held_days_by_symbol: dict[str, list[date]] = {}
    for day in sessions:
        for p in _priced_intraday_positions(session, day):
            sym = p.instrument.symbol
            if only_symbol is not None and sym != only_symbol:
                continue
            days_for_sym = held_days_by_symbol.setdefault(sym, [])
            if day not in days_for_sym:
                days_for_sym.append(day)
    if not held_days_by_symbol:
        return {}, {}

    week_start = _session_start_utc(sessions[0])
    window_end = min(now_naive, _session_start_utc(anchor + timedelta(days=1)))
    anchor_open_ended = now_naive <= _session_close_utc(anchor)
    with cache_read_session(session) as cache:
        stored = symbol_prices_repo.prices_in_range(
            cache,
            sorted(held_days_by_symbol),
            week_start,
            window_end,
            kind=symbol_prices_repo.KIND_HOLDING,
        )
        anchor_has_portfolio = (
            len(intraday_repo.list_in_range(cache, _session_start_utc(anchor), window_end)) >= 2
            if anchor_open_ended
            else False
        )

    missing_by_symbol: dict[str, list[date]] = {}
    for sym, held_days in sorted(held_days_by_symbol.items()):
        sym_prices = stored.get(sym, {})
        for day in held_days:
            is_finished = (day != anchor) or (now_naive > _session_close_utc(day))
            if not is_finished and not anchor_has_portfolio:
                continue
            day_start = _session_start_utc(day)
            day_end = _session_start_utc(day + timedelta(days=1))
            symbol_times = sorted(t for t in sym_prices if day_start <= t < day_end)
            if not _week_day_is_covered(day, anchor, now, symbol_times):
                missing_by_symbol.setdefault(sym, []).append(day)
    return held_days_by_symbol, missing_by_symbol


def assess_holding_intraday_coverage(
    session: Session, *, now: datetime | None = None
) -> HoldingIntradayCoverage:
    """Report which held stocks/ETFs lack 1W per-holding bars — read-only, no network."""
    now = now or datetime.now(UTC)
    _held, missing = _holding_intraday_gaps(session, now=now)
    by_symbol = {sym: tuple(days) for sym, days in sorted(missing.items())}
    return HoldingIntradayCoverage(
        missing_symbols=tuple(by_symbol),
        missing_days_by_symbol=by_symbol,
    )


def _resolve_intraday_symbol(session: Session, instrument_id: int) -> str:
    """Validate ``instrument_id`` is an existing intraday-priced instrument and return its symbol."""
    from investment_dashboard.db import config_read_session  # noqa: PLC0415
    from investment_dashboard.errors import NotFoundError, ValidationError  # noqa: PLC0415
    from investment_dashboard.repositories import (  # noqa: PLC0415
        instrument_overrides_repo,
        instruments_repo,
    )
    from investment_dashboard.services.instrument_enrichment_service import (  # noqa: PLC0415
        effective_instrument,
    )

    instr = instruments_repo.get_instrument(session, instrument_id)
    if instr is None:
        raise NotFoundError(f"instrument {instrument_id} not found")
    with config_read_session(session) as cfg:
        overrides = instrument_overrides_repo.get_override_map(cfg, [instr.id])
    eff = effective_instrument(instr, overrides.get(instr.id))
    if (eff.asset_class or instr.asset_class) in _NAV_ASSET_CLASSES:
        raise ValidationError("A NAV or cash instrument has no intraday price bars.")
    return instr.symbol


def _fetch_holding_bars(
    session: Session,
    *,
    needed_by_symbol: dict[str, list[date]],
    days_to_fetch: list[date],
    interval: str,
    today: date,
    now_naive: datetime,
    fetcher: object | None,
) -> dict[str, dict[datetime, Decimal]]:
    from investment_dashboard.adapters import yfinance_client  # noqa: PLC0415
    from investment_dashboard.services import prices_service  # noqa: PLC0415

    fetch = prices_service.via_provider_symbols(
        session, fetcher or yfinance_client.fetch_intraday_closes_range
    )
    target_symbols = sorted(needed_by_symbol)
    rows_to_store: dict[str, dict[datetime, Decimal]] = {}
    for wanted_interval, run_days in _interval_runs(days_to_fetch, interval, today):
        run_days_set = set(run_days)
        run_symbols = sorted(
            sym for sym in target_symbols if any(d in run_days_set for d in needed_by_symbol[sym])
        )
        run_bars, _used_width = _fetch_run_with_fallback(
            fetch, run_symbols, run_days, wanted_interval
        )
        for sym in run_symbols:
            sym_wanted = set(needed_by_symbol[sym]) & run_days_set
            for t, price in (run_bars.get(sym) or {}).items():
                if price is None or price <= 0:
                    continue
                t_naive = _to_naive_utc(t)
                d = session_date_of(t_naive)
                if d in sym_wanted and (
                    _session_open_utc(d) <= t_naive <= min(_session_close_utc(d), now_naive)
                ):
                    rows_to_store.setdefault(sym, {})[t_naive] = price
    return rows_to_store


def backfill_holding_intraday_prices(
    session: Session,
    *,
    now: datetime | None = None,
    instrument_id: int | None = None,
    force: bool = False,
    fetcher: object | None = None,
    interval: str | None = None,
) -> dict[str, Any]:
    """Fetch and store missing 1W per-holding intraday bars (``kind="holding"``).

    Writes only to ``intraday_symbol_prices`` (``KIND_HOLDING``); never deletes or
    alters existing ``intraday_value`` portfolio samples.
    """
    from investment_dashboard.activity_log import activity  # noqa: PLC0415
    from investment_dashboard.db import cache_write_session  # noqa: PLC0415

    now = now or datetime.now(UTC)
    now_naive = _to_naive_utc(now)
    today = exchange_today(now)
    sessions = recent_trading_sessions(now)
    interval = interval or desired_reload_interval(session)
    only_symbol = (
        _resolve_intraday_symbol(session, instrument_id) if instrument_id is not None else None
    )
    if not sessions:
        return {"symbols": 0, "days": 0, "rows_written": 0, "missing": []}

    held_days_by_symbol, missing_by_symbol = _holding_intraday_gaps(
        session, now=now, only_symbol=only_symbol
    )
    needed_by_symbol = held_days_by_symbol if force else missing_by_symbol
    target_symbols = sorted(needed_by_symbol)
    days_to_fetch = sorted({d for days in needed_by_symbol.values() for d in days})
    if not target_symbols or not days_to_fetch:
        return {"symbols": 0, "days": 0, "rows_written": 0, "missing": []}

    rows_to_store = _fetch_holding_bars(
        session,
        needed_by_symbol=needed_by_symbol,
        days_to_fetch=days_to_fetch,
        interval=interval,
        today=today,
        now_naive=now_naive,
        fetcher=fetcher,
    )
    written = 0
    with cache_write_session(session) as cache:
        if rows_to_store:
            written = _store_holding_prices(cache, rows_to_store)
        _prune_holding_prices(cache, week_window_start_utc(now))

    missing_symbols = [sym for sym in target_symbols if not rows_to_store.get(sym)]
    activity("market_data").info(
        "holding intraday backfill: %d symbol(s), %d day(s), %d row(s) written%s",
        len(target_symbols),
        len(days_to_fetch),
        written,
        f"; missing {', '.join(missing_symbols)}" if missing_symbols else "",
    )
    return {
        "symbols": len(target_symbols),
        "days": len(days_to_fetch),
        "rows_written": written,
        "missing": missing_symbols,
    }


def backfill_graphs(*, now: datetime | None = None) -> GraphCoverage:
    """Top up the live "1 Day" + "1 Week" graphs to target — every auto-update.

    Run from the background refresh tick (see
    :func:`investment_dashboard.services.auto_refresh.tick_refresh`) so an
    under-filled graph keeps trying to complete on *every* auto-update,
    regardless of whether the US market is currently open — unlike the live
    capture, which only appends a point while the market trades. Both fills are
    cache-first and self-limiting (a fully-covered graph is a no-op):

    * **1 Day** — :func:`reconstruct_last_session` re-pulls the last session only
      while it is under-covered, laying its 5-minute grid across any gap.
    * **1 Week** — :func:`week_series_with_fx` with ``force=True`` re-attempts the
      uncovered sessions each tick (bypassing the once-per-anchor render guard,
      which exists only to keep page renders off the network), so a day that came
      up short keeps being topped up rather than frozen until the next restart.

    Returns the resulting :class:`GraphCoverage` so the caller can flag a graph
    that still could not be filled. Best-effort: opens its own session and never
    raises — a backfill failure must never break a price refresh.
    """
    from investment_dashboard.db import ledger_session_scope  # noqa: PLC0415

    now = now or datetime.now(UTC)
    try:
        with ledger_session_scope() as session:
            reconstruct_last_session(session, now=now)
            week_series_with_fx(session, now=now, force=True)
            backfill_holding_intraday_prices(session, now=now, force=False)
            coverage = assess_graph_coverage(session, now=now)
        if coverage.has_gaps:
            log.info(
                "intraday graph still below target after backfill "
                "(1 Day=%s, 1 Week gaps=%s) — surfaced in Data Health",
                coverage.day_below_target,
                [d.isoformat() for d in coverage.week_days_below_target],
            )
        return coverage
    except Exception:  # pragma: no cover - defensive: backfill is best-effort
        log.warning("intraday graph backfill failed", exc_info=True)
        return GraphCoverage(day_below_target=False, week_days_below_target=())


def clear_day_samples(
    session: Session,
    session_date: date | None = None,
    *,
    now: datetime | None = None,
) -> int:
    """Wipe cached 1D intraday samples and clear the done marker.

    Returns the number of samples deleted.
    """
    from investment_dashboard.db import cache_write_session  # noqa: PLC0415

    now = now or datetime.now(UTC)
    session_date = session_date or last_session_date(now)
    start = _session_start_utc(session_date)
    end = _session_start_utc(session_date + timedelta(days=1))
    with cache_write_session(session) as cache:
        deleted = intraday_repo.delete_in_range(cache, start, end)
        _drop_holding_prices_in(cache, start, end)
    app_config_service.delete_key(session, _RECONSTRUCTED_KEY)
    return deleted


def clear_week_samples(
    session: Session,
    *,
    now: datetime | None = None,
    from_date: date | None = None,
) -> int:
    """Wipe cached 1W intraday samples and clear week & day done markers.

    ``from_date`` (a ledger change dated then) wipes only the samples from that
    day's start on: a trade changes share counts from its date forward, so earlier
    sessions' stored values (and their exact live points) are still right and are
    neither deleted nor re-downloaded. ``None`` wipes everything.

    Returns the number of samples deleted.
    """
    from investment_dashboard.db import cache_write_session  # noqa: PLC0415

    with cache_write_session(session) as cache:
        if from_date is None:
            deleted = intraday_repo.delete_all(cache)
            _drop_holding_prices_in(cache, datetime.min, datetime.max)
        else:
            deleted = intraday_repo.delete_in_range(
                cache, _session_start_utc(from_date), datetime.max
            )
            _drop_holding_prices_in(cache, _session_start_utc(from_date), datetime.max)
    app_config_service.delete_key(session, _RECONSTRUCTED_KEY)
    app_config_service.delete_by_prefix(session, _WEEK_FETCHED_PREFIX)
    return deleted


def _sample_key(row: IntradayValue) -> Decimal:
    """The FX-free value of a sample (USD when stored), for frozen-run checks."""
    return row.market_value_usd if row.market_value_usd is not None else row.market_value_eur


def drop_frozen_samples(session: Session, start: datetime, end: datetime) -> int:
    """Delete stored points that only repeat a frozen quote in ``[start, end]``.

    See :func:`investment_dashboard.domain.feed_stall.frozen_points`: when the
    provider kept serving the same prices, the live capture stored a flat line.
    Removing it turns the stretch back into a gap that the intraday re-pull can
    fill (or that the graph marks as "no market data"). Returns rows removed.
    """
    from investment_dashboard.db import cache_read_session, cache_write_session  # noqa: PLC0415

    with cache_read_session(session) as cache:
        rows = intraday_repo.list_in_range(cache, start, end)
        samples = [(r.captured_at, _sample_key(r)) for r in rows]
    frozen = feed_stall.frozen_points(samples)
    if not frozen:
        return 0
    with cache_write_session(session) as cache:
        removed = intraday_repo.delete_at(cache, frozen)
        _drop_holding_prices_at(cache, frozen)
    log.info("removed %d frozen graph point(s) between %s and %s", removed, start, end)
    return removed


def drop_samples_after(session: Session, since: datetime, until: datetime) -> int:
    """Delete live points captured in ``(since, until]`` (a stall just detected).

    The detector needs a few identical pulls before it calls a stall, so the
    points stored in the meantime already repeat the frozen quote. Never raises.
    """
    from investment_dashboard.db import cache_write_session  # noqa: PLC0415

    start = _to_naive_utc(since) + timedelta(seconds=1)
    end = _to_naive_utc(until)
    if end < start:
        return 0
    try:
        with cache_write_session(session) as cache:
            _drop_holding_prices_in(cache, start, end)
            return intraday_repo.delete_in_range(cache, start, end)
    except Exception:  # pragma: no cover - defensive
        log.warning("could not remove frozen graph points", exc_info=True)
        return 0


#: A hole this long inside a session (or at its open / close) is worth filling.
GAP_FILL_MIN_SECONDS = 15 * 60


def graph_gaps(session: Session, *, now: datetime | None = None) -> list[tuple[datetime, datetime]]:
    """Holes in the stored 1D / 1W points, ``[(start, end)]`` naive UTC, oldest first.

    Looks at every session of the week window: the open → first point, every gap
    between points, and (for a finished session) the last point → close, when
    the stretch is at least :data:`GAP_FILL_MIN_SECONDS`. Only sessions on which
    stocks/ETFs were held count. Read-only.
    """
    from investment_dashboard.db import cache_read_session  # noqa: PLC0415

    now_naive = _to_naive_utc(now or datetime.now(UTC))
    gaps: list[tuple[datetime, datetime]] = []
    for day in recent_trading_sessions(now):
        open_at, close_at = _session_open_utc(day), _session_close_utc(day)
        end = min(close_at, now_naive)
        if end <= open_at or not _priced_intraday_positions(session, day):
            continue
        with cache_read_session(session) as cache:
            times = [r.captured_at for r in intraday_repo.list_in_range(cache, open_at, end)]
        edges = [open_at, *sorted(times), end]
        for a, b in pairwise(edges):
            if (b - a).total_seconds() >= GAP_FILL_MIN_SECONDS:
                gaps.append((a, b))
    return gaps


class TiingoGapFillError(RuntimeError):
    """The Tiingo gap fill cannot run (no token, or not enough budget left)."""


def fill_gaps_from_tiingo(  # noqa: PLR0915
    session: Session,
    *,
    now: datetime | None = None,
    fetcher: object | None = None,
    fx_fetcher: object | None = None,
    token: str | None = None,
) -> dict[str, object]:
    """Fill the 1D / 1W graph holes from Tiingo's 5-minute IEX bars.

    Costs one Tiingo request per held stock/ETF on the gap days plus one for
    EUR/USD, all charged up front; refuses (:class:`TiingoGapFillError`) when the
    budget left cannot cover them, so it never half-runs. Only instants inside a
    hole are written: points the app captured itself are never replaced.
    ``fetcher(symbol, start_day, end_day)`` / ``fx_fetcher(start_day, end_day)``
    are injectable for tests. Returns a summary for the repair job and the log.
    """
    from investment_dashboard.activity_log import activity  # noqa: PLC0415
    from investment_dashboard.db import cache_write_session  # noqa: PLC0415
    from investment_dashboard.services import (  # noqa: PLC0415
        fx_service,
        prices_service,
        tiingo_usage_service,
    )

    now = now or datetime.now(UTC)
    gaps = graph_gaps(session, now=now)
    if not gaps:
        return {"gaps": 0, "points": 0, "calls": 0}
    token = token if token is not None else prices_service._resolve_tiingo_token()
    if not token and fetcher is None:
        raise TiingoGapFillError("No Tiingo token: add one in Settings > Providers first.")

    days = sorted({session_date_of(a.replace(tzinfo=UTC)) for a, _ in gaps})
    priced_by_day = {d: _priced_intraday_positions(session, d) for d in days}
    symbols = sorted({p.instrument.symbol for ps in priced_by_day.values() for p in ps})
    needs_fx = any(_is_usd_native(p) for ps in priced_by_day.values() for p in ps)
    calls = len(symbols) + (1 if needs_fx else 0)
    if fetcher is None:
        granted, left = tiingo_usage_service.reserve(calls)
        if not granted:
            raise TiingoGapFillError(
                f"Filling {len(gaps)} gap(s) needs {calls} Tiingo request(s) "
                f"({len(symbols)} holdings + EUR/USD) but only {left} are left "
                "in this hour/day. Try after the hourly reset, or raise the caps in Settings."
            )

    if fetcher is None:
        from investment_dashboard.adapters.tiingo_client import fetch_iex_intraday  # noqa: PLC0415

        def fetcher(symbol: str, start_day: date, end_day: date) -> dict[datetime, Decimal]:
            return fetch_iex_intraday(symbol, start_day, end_day, interval="5min", token=token)

    def fetch_many(
        syms: list[str], start_day: date, end_day: date
    ) -> dict[str, dict[datetime, Decimal]]:
        out: dict[str, dict[datetime, Decimal]] = {}
        for sym in syms:
            try:
                out[sym] = fetcher(sym, start_day, end_day)  # type: ignore[operator]
            except Exception:  # pragma: no cover - network churn: skip that symbol
                log.warning("Tiingo intraday fetch failed for %s", sym, exc_info=True)
                out[sym] = {}
        return out

    bars_by_symbol: dict[str, dict[datetime, Decimal]] = prices_service.via_provider_symbols(
        session, fetch_many
    )(symbols, days[0], days[-1])
    fx_bars: dict[datetime, Decimal] = {}
    if needs_fx:
        if fx_fetcher is not None:
            fx_bars = dict(fx_fetcher(days[0], days[-1]))  # type: ignore[operator]
        else:
            # Already charged above, so bypass the per-call gate.
            fx_bars = fx_service.intraday_fx_bars_via_tiingo(
                days[0], days[-1], interval=RECONSTRUCT_INTERVAL, charge_budget=lambda: True
            )

    def in_gap(t: datetime) -> bool:
        return any(a < t < b for a, b in gaps)

    written = 0
    missing = [s for s in symbols if not bars_by_symbol.get(s)]
    for day in days:
        priced = priced_by_day[day]
        # A holding without bars would be carried flat and bend the line: fill a
        # day only when Tiingo had bars for every stock/ETF held that day.
        if not priced or any(p.instrument.symbol in missing for p in priced):
            continue
        samples = _build_week_day_samples(session, day, priced, bars_by_symbol, fx_bars)
        keep = [s for s in samples if in_gap(s[0])]
        if not keep:
            continue
        usd_at = _usd_by_instant(priced, bars_by_symbol, keep)
        holding_prices = _holding_prices_at(priced, bars_by_symbol, [t for t, _m, _fx in keep])
        with cache_write_session(session) as cache:
            for t, market, point_fx in keep:
                intraday_repo.insert_sample(cache, t, market, point_fx, usd_at.get(t))
            _store_holding_prices(cache, holding_prices)
        written += len(keep)
    activity("market_data").info(
        "graph gap fill from Tiingo: %d gap(s), %d point(s) written, %d request(s)%s",
        len(gaps),
        written,
        calls,
        f"; no bars for {', '.join(missing)}" if missing else "",
    )
    return {"gaps": len(gaps), "points": written, "calls": calls, "no_bars": missing}


def _prune_week(session: Session, *, now: datetime) -> None:
    """Drop frozen runs across the week window and forget the fetch markers."""
    drop_frozen_samples(session, week_window_start_utc(now), _to_naive_utc(now))
    app_config_service.delete_key(session, _RECONSTRUCTED_KEY)
    app_config_service.delete_by_prefix(session, _WEEK_FETCHED_PREFIX)


def reload_day_graph(
    session: Session,
    *,
    now: datetime | None = None,
    fetcher: object | None = None,
    fx_fetcher: object | None = None,
    fx_fallback_fetcher: object | None = None,
) -> int:
    """Re-pull the 1D graph without losing the denser live points.

    Earlier this wiped every stored point and rebuilt the day from 5-minute bars,
    which threw away the once-a-minute live captures (a coarser, less exact line)
    and could not bring back anything the provider no longer serves. Now it keeps
    the live points, drops only frozen-feed runs and points that disagree with the
    provider's bars, then fills every gap from the bars. Returns points written.
    """
    now = now or datetime.now(UTC)
    day = last_session_date(now)
    drop_frozen_samples(
        session, _session_start_utc(day), _session_start_utc(day + timedelta(days=1))
    )
    app_config_service.delete_key(session, _RECONSTRUCTED_KEY)
    return reconstruct_last_session(
        session,
        now=now,
        force=True,
        replace_disagreeing=True,
        fetcher=fetcher,
        fx_fetcher=fx_fetcher,
        fx_fallback_fetcher=fx_fallback_fetcher,
        interval=_day_interval(desired_reload_interval(session), now),
    )


def _day_interval(desired: str, now: datetime) -> str:
    """Bar width for the latest session's reload (the finest yfinance serves for its age)."""
    return effective_interval(desired, last_session_date(now), exchange_today(now))


def reload_week_graph(
    session: Session,
    *,
    now: datetime | None = None,
    fetcher: object | None = None,
    fx_fetcher: object | None = None,
    fx_fallback_fetcher: object | None = None,
    interval: str | None = None,
) -> int:
    """Re-pull the 1W graph, keeping the stored live points.

    Drops frozen-feed runs across the week, clears the per-day "fetched" markers
    and re-pulls every day that is not fully covered (the 1D session included),
    at the "Graph reload resolution" setting (``interval`` overrides it). Stored
    finer samples are kept; only gaps are filled. Nothing the provider no longer
    serves is thrown away. Returns the total number of samples in the week curve.
    """
    now = now or datetime.now(UTC)
    interval = interval or desired_reload_interval(session)
    _prune_week(session, now=now)
    reconstruct_last_session(
        session,
        now=now,
        force=True,
        replace_disagreeing=True,
        fetcher=fetcher,
        fx_fetcher=fx_fetcher,
        fx_fallback_fetcher=fx_fallback_fetcher,
        interval=_day_interval(interval, now),
    )
    samples = week_series_with_fx(
        session,
        now=now,
        force=True,
        fetcher=fetcher,
        fx_fetcher=fx_fetcher,
        fx_fallback_fetcher=fx_fallback_fetcher,
        interval=interval,
    )
    backfill_holding_intraday_prices(
        session, now=now, force=False, fetcher=fetcher, interval=interval
    )
    return len(samples)


def reload_graphs(
    session: Session,
    *,
    now: datetime | None = None,
    fetcher: object | None = None,
    fx_fetcher: object | None = None,
    fx_fallback_fetcher: object | None = None,
) -> dict[str, int]:
    """Reload all live graphs (1D and 1W), keeping the stored live points.

    Used by the manual "Reload graphs" repair. An import or transaction edit
    changes share counts, so those paths wipe the samples themselves
    (:func:`clear_week_samples`) before the graphs rebuild.
    """
    from investment_dashboard.services import snapshots_service  # noqa: PLC0415

    now = now or datetime.now(UTC)
    interval = desired_reload_interval(session)
    _prune_week(session, now=now)
    day_pts = reconstruct_last_session(
        session,
        now=now,
        force=True,
        replace_disagreeing=True,
        fetcher=fetcher,
        fx_fetcher=fx_fetcher,
        fx_fallback_fetcher=fx_fallback_fetcher,
        interval=_day_interval(interval, now),
    )
    samples = week_series_with_fx(
        session,
        now=now,
        force=True,
        fetcher=fetcher,
        fx_fetcher=fx_fetcher,
        fx_fallback_fetcher=fx_fallback_fetcher,
        interval=interval,
    )
    backfill_holding_intraday_prices(
        session, now=now, force=False, fetcher=fetcher, interval=interval
    )
    try:
        today = exchange_today()
        snapshots_service.warm_range(session, today - timedelta(days=7), today, force=True)
    except Exception:
        log.warning("Snapshot warm in reload_graphs failed", exc_info=True)
    return {"day": day_pts, "week": len(samples)}


# -- late NAVs: ETF twins + the 1D fund estimate ------------------------------------
#
# A mutual fund's NAV is its 16:00 close, published late. On the 1D (and the last
# session of the 1W) line a fund is shown as ``prev_NAV x twin_now / twin_prev_close``
# while the session runs (flat at the previous NAV without a twin); once the
# official NAV lands the gap is spread linearly across the session so the line
# starts at the previous close and ends at the official close
# (:mod:`investment_dashboard.domain.late_data`). Built at read time from the stored
# twin prices (``intraday_twin_prices``), so nothing estimated is ever stored and
# history / KPIs never see an estimate. :func:`twin_estimates` exposes the same
# per-fund plan as an estimate per fund (the hero's estimated total, the tick, the
# holdings' twin rows); the official total itself stays official.

#: ``app_config`` key prefix: ``{prefix}{symbol}`` -> session date of the last
#: intraday backfill of that twin, so a missing session is fetched once, not every tick.
_TWIN_BACKFILLED_PREFIX = "intraday_twin_backfilled:"

#: How many recent closes to read per fund (enough to find the previous session's
#: NAV across a long weekend).
_NAV_LOOKBACK = 6


@dataclass(frozen=True)
class LateNavSleeve:
    """The day-drifting NAV funds' value on the 1D line, per sample instant.

    ``components`` maps each instant to ``(nav_eur, nav_fx)``: the EUR value of
    the fund sleeve and the per-instant EUR/USD rate it was converted at (USD
    funds stay FX-free in USD: ``nav_eur x nav_fx`` gives their native USD back).
    ``estimated`` lists the funds currently drawn from their ETF twin because the
    session's NAV has not posted yet.
    """

    components: dict[datetime, tuple[Decimal, Decimal | None]]
    estimated: tuple[str, ...] = ()
    #: The same sleeve in native USD per instant (USD funds at their own amount, no
    #: FX); an instant is absent when a non-USD fund needs a missing rate.
    usd: dict[datetime, Decimal] = field(default_factory=dict)


def _twin_of(position: Position) -> str | None:
    effective = position.effective
    twin = getattr(effective, "intraday_twin", None) if effective is not None else None
    return twin.upper() if twin else None


def twin_symbol_of(position: Position) -> str | None:
    """The ETF twin set for ``position``'s fund (upper case), if any."""
    return _twin_of(position)


def twin_symbols(positions: list[Position]) -> list[str]:
    """ETF twins of the held day-drifting NAV funds (auxiliary symbols, not holdings)."""
    return sorted(
        {
            twin
            for p in positions
            if p.shares > _MIN_SHARES and is_drifting_nav(p) and (twin := _twin_of(p))
        }
    )


def _latest_at_or_before(rows: dict[datetime, Decimal], at: datetime) -> Decimal | None:
    """Price of the newest row at or before ``at`` (``None`` when all are later)."""
    return _stepper(rows)(at)


def _stepper(rows: dict[datetime, Decimal]) -> Callable[[datetime], Decimal | None]:
    """Sorted-once lookup: the newest price at or before an instant, else ``None``."""
    times = sorted(rows)
    values = [rows[t] for t in times]

    def lookup(at: datetime) -> Decimal | None:
        idx = bisect_right(times, at)
        return values[idx - 1] if idx else None

    return lookup


@dataclass(frozen=True)
class _FundPlan:
    position: Position
    prev_nav: Decimal
    official: Decimal | None
    twin_at: Callable[[datetime], Decimal | None]
    twin_prev_close: Decimal | None
    twin_close: Decimal | None
    #: The twin's own symbol and its rows after the previous close (naive UTC).
    twin: str | None = None
    session_rows: dict[datetime, Decimal] = field(default_factory=dict)

    @property
    def pending(self) -> bool:
        """The session's NAV has not posted and the twin has data to estimate from."""
        return (
            self.official is None and self.twin_prev_close is not None and bool(self.session_rows)
        )


@dataclass(frozen=True)
class _Plans:
    funds: list[_FundPlan]
    has_twin_data: bool


def _fund_plans(session: Session, *, session_date: date, strict: bool) -> _Plans | None:
    """The per-fund plan shared by the 1D sleeve and :func:`twin_estimates`.

    ``None`` when no sleeve can be drawn: no drifting funds are held, or (``strict``)
    a held fund lacks the session's official NAV or a previous NAV. Reads only
    cached closes and twin prices (no network).
    """
    from investment_dashboard.db import cache_read_session  # noqa: PLC0415
    from investment_dashboard.repositories import symbol_prices_repo  # noqa: PLC0415
    from investment_dashboard.services import positions_service, prices_service  # noqa: PLC0415

    positions = positions_service.compute_positions(session, as_of=session_date)
    funds = [p for p in positions if p.shares > _MIN_SHARES and is_drifting_nav(p)]
    if not funds:
        return None
    prev_date = previous_trading_session(session_date)
    prev_close_at = _session_close_utc(prev_date)
    close_at = _session_close_utc(session_date)
    recent = prices_service.recent_closes_by_instrument(
        session,
        sorted({p.instrument.id for p in funds}),
        on_or_before=session_date,
        limit=_NAV_LOOKBACK,
    )
    twins = sorted({t for p in funds if (t := _twin_of(p))})
    with cache_read_session(session) as cache:
        twin_rows = symbol_prices_repo.prices_in_range(
            cache, twins, _session_start_utc(prev_date), close_at
        )

    plan: list[_FundPlan] = []
    has_twin_data = False
    for p in funds:
        closes = dict(recent.get(p.instrument.id, []))
        official = closes.get(session_date)
        earlier = [d for d in closes if d < session_date]
        prev_nav = closes[max(earlier)] if earlier else (official or p.current_price_native)
        if prev_nav is None or prev_nav <= 0:
            if strict:
                return None
            continue
        twin = _twin_of(p)
        rows = twin_rows.get(twin, {}) if twin else {}
        twin_prev = _latest_at_or_before(rows, prev_close_at)
        session_rows = {t: v for t, v in rows.items() if t > prev_close_at}
        twin_close = _latest_at_or_before(session_rows, close_at)
        if strict and (official is None or not earlier):
            return None
        has_twin_data |= twin_prev is not None and bool(session_rows)
        plan.append(
            _FundPlan(
                p,
                prev_nav,
                official,
                _stepper(session_rows),
                twin_prev,
                twin_close,
                twin=twin,
                session_rows=session_rows,
            )
        )
    return _Plans(plan, has_twin_data)


def _effective_fund_plan(session: Session, plans: _Plans, *, strict: bool) -> list[_FundPlan]:
    if not strict and not estimates_enabled(session):
        # Estimates off (``twin.estimates_enabled``): a fund whose NAV has not posted
        # stays flat at its previous NAV, exactly like the headline (official only).
        return [
            replace(
                f,
                twin_prev_close=None,
                twin_close=None,
                twin_at=lambda _at: None,
                session_rows={},
            )
            if f.pending
            else f
            for f in plans.funds
        ]
    return plans.funds


def fund_prices_at(session: Session, *, session_date: date, at: datetime) -> dict[int, Decimal]:
    """Per-instrument native price of drifting NAV funds at ``at``.

    Uses the same :func:`_fund_plans` + :func:`domain.late_data.fund_value_at`
    model as :func:`late_nav_sleeve` (respecting :func:`estimates_enabled`) so
    the Daily Brief's window movers match the 1D graph's start value. Read-only.
    """
    from investment_dashboard.domain.late_data import (  # noqa: PLC0415
        fund_value_at,
        session_fraction,
    )

    plans = _fund_plans(session, session_date=session_date, strict=False)
    if plans is None:
        return {}
    plan = _effective_fund_plan(session, plans, strict=False)
    at_naive = _to_naive_utc(at)
    open_at = _session_open_utc(session_date)
    close_at = _session_close_utc(session_date)
    fraction = session_fraction(at_naive, open_at, close_at)
    out: dict[int, Decimal] = {}
    for f in plan:
        price = fund_value_at(
            prev_value=f.prev_nav,
            official_value=f.official,
            twin_at=f.twin_at(at_naive) or f.twin_prev_close,
            twin_close=f.twin_close,
            twin_prev_close=f.twin_prev_close,
            fraction=fraction,
        )
        if price > 0:
            out[f.position.instrument.id] = price
    return out


def late_nav_sleeve(
    session: Session,
    *,
    session_date: date,
    times: list[datetime],
    rate: Decimal | None,
    sample_fx: dict[datetime, Decimal | None] | None = None,
    strict: bool = False,
) -> LateNavSleeve:
    """The NAV-fund sleeve of the 1D line at each of ``times`` (see the section note).

    ``session_date`` is the session drawn; ``rate`` today's EUR/USD (fallback for a
    sample without its own rate); ``sample_fx`` the per-instant rate stored beside
    each sample. Shares are those held on ``session_date``. Reads only cached
    closes and twin prices (no network). Empty when no drifting funds are held.

    ``strict`` is for an *earlier* session of the 1W: the sleeve is returned only
    when every held fund has this session's official NAV and a previous NAV (a
    complete day) and at least one fund has its twin's bars for the session.
    Otherwise it is empty and the caller keeps the per-day NAV (with its
    gap-fill), so a half-cached day, or a week with no twin, is never redrawn.
    """
    from investment_dashboard.domain.late_data import (  # noqa: PLC0415
        fund_value_at,
        session_fraction,
    )

    plans = _fund_plans(session, session_date=session_date, strict=strict)
    if plans is None:
        return LateNavSleeve(components={})
    if strict and not plans.has_twin_data:
        return LateNavSleeve(components={})
    plan = _effective_fund_plan(session, plans, strict=strict)
    estimated = {f.position.instrument.symbol for f in plan if f.pending}
    open_at = _session_open_utc(session_date)
    close_at = _session_close_utc(session_date)
    components: dict[datetime, tuple[Decimal, Decimal | None]] = {}
    usd_components: dict[datetime, Decimal] = {}
    for at in times:
        fx_t = (sample_fx or {}).get(at) or rate
        fraction = session_fraction(at, open_at, close_at)
        nav_eur = Decimal(0)
        nav_usd: Decimal | None = Decimal(0)
        for f in plan:
            price = fund_value_at(
                prev_value=f.prev_nav,
                official_value=f.official,
                twin_at=f.twin_at(at) or f.twin_prev_close,
                twin_close=f.twin_close,
                twin_prev_close=f.twin_prev_close,
                fraction=fraction,
            )
            native = f.position.shares * price
            if _is_usd_native(f.position) and fx_t:
                nav_eur += native / fx_t
            elif f.position.current_value_native:
                # EUR (or another currency): scale the holding's own EUR value.
                nav_eur += f.position.current_value_eur * native / f.position.current_value_native
            # Native USD: a USD fund at its own amount, anything else through EUR.
            if nav_usd is not None:
                if _is_usd_native(f.position):
                    nav_usd += native
                elif f.position.current_value_native and fx_t:
                    nav_usd += (
                        f.position.current_value_eur * native / f.position.current_value_native
                    ) * fx_t
                elif f.position.current_value_native:
                    nav_usd = None
        components[at] = (nav_eur, fx_t)
        if nav_usd is not None:
            usd_components[at] = nav_usd
    return LateNavSleeve(
        components=components, estimated=tuple(sorted(estimated)), usd=usd_components
    )


def estimated_funds(session: Session, *, now: datetime | None = None) -> tuple[str, ...]:
    """Funds the 1D line currently draws from their ETF twin (NAV not posted yet)."""
    now = now or datetime.now(UTC)
    try:
        return late_nav_sleeve(
            session, session_date=last_session_date(now), times=[], rate=None
        ).estimated
    except Exception:  # pragma: no cover - best-effort flag, never break a graph
        log.warning("late-NAV estimate check failed", exc_info=True)
        return ()


@dataclass(frozen=True)
class EstimateLeg:
    """One account's holding of an estimated fund (a fund can sit in several accounts)."""

    currency: str  # the account's native currency (what ``shares x price`` is booked in)
    shares: Decimal
    #: EUR per native unit of this holding NOW, used only for currencies other than
    #: EUR / USD (an EUR/USD leg is converted through ``fx_eur_usd`` instead).
    eur_per_native: Decimal
    #: EUR per native unit of this holding at the PREVIOUS session's close, for the
    #: same non-EUR/USD currencies — :func:`estimate_day_move`'s previous-close mark
    #: must use that close's own rate, never today's (the currency rule: a past
    #: valuation is never re-struck at a later rate). ``None`` falls back to
    #: ``eur_per_native`` (no historical rate available) rather than failing.
    eur_per_native_prev_close: Decimal | None = None


@dataclass(frozen=True)
class TwinEstimate:
    """A fund whose official NAV for the last session has not posted, valued from its twin.

    ``est_px = prev_nav x twin_now / twin_prev_close`` (native, per share). The
    estimate exists only for funds that have a twin *with data* and no official
    NAV for ``session_date`` yet; once the NAV posts the fund drops out (its
    adjustment is 0 and the divergence is reported instead).
    """

    instrument_id: int
    symbol: str
    twin_symbol: str
    tier: str  # "same_index" | "close" | "manual"
    currency: str  # the instrument's native (price) currency
    session_date: date
    prev_nav: Decimal
    est_px: Decimal
    twin_now: Decimal
    twin_prev_close: Decimal
    at: datetime  # aware UTC: when the twin price used was struck
    legs: tuple[EstimateLeg, ...]

    @property
    def shares(self) -> Decimal:
        return sum((leg.shares for leg in self.legs), start=Decimal(0))

    def delta_holdings(self) -> list[Holding]:
        """``shares x (est_px - prev_nav)`` per leg, as holdings to value at one rate."""
        step = self.est_px - self.prev_nav
        return [
            Holding(leg.currency, leg.shares * step, leg.shares * step * leg.eur_per_native)
            for leg in self.legs
        ]


def twin_tier(fund_symbol: str, twin_symbol: str) -> str:
    from investment_dashboard.domain.index_twins import suggest_twin  # noqa: PLC0415

    suggestion = suggest_twin(fund_symbol)
    if suggestion is not None and suggestion.etf.upper() == twin_symbol.upper():
        return suggestion.tier
    return "manual"


def twin_estimates(session: Session, now: datetime | None = None) -> dict[int, TwinEstimate]:
    """Funds estimated from their ETF twin right now, by instrument id.

    Only funds whose official NAV for the last session has NOT posted and that
    have twin data (a previous close and at least one price since). Built from the
    same per-fund plan as the 1D line (:func:`late_nav_sleeve`) and memoised on the
    session, so one request / tick computes it once whatever number of readers
    (overview in both currencies, holdings, tick, graph) ask. Read-only.
    """
    now = now or datetime.now(UTC)
    return memo_twin_estimates_at(session, last_session_date(now), now)


def eur_per_native_at(session: Session, day: date, currency: str) -> Decimal | None:
    """EUR value of one unit of ``currency`` on ``day`` — for a leg not in EUR/USD.

    We only capture *intraday* EUR/USD bars, so a non-EUR/USD leg's previous-close
    mark (:func:`estimate_day_move`) can only use that day's settled (EOD)
    EUR-> ``currency`` reference rate, inverted to native-per-EUR. ``None`` when no
    rate is available at all.
    """
    from investment_dashboard.services import fx_service  # noqa: PLC0415

    if currency == "EUR":
        return Decimal(1)
    rate = fx_service.get_rate_eur_to_quote(session, day, quote=currency)
    return Decimal(1) / rate if rate else None


def _twin_estimates(session: Session, session_date: date, at: datetime) -> dict[int, TwinEstimate]:
    from investment_dashboard.domain.late_data import estimate_value  # noqa: PLC0415

    if not estimates_enabled(session):
        # The master switch: no estimates at all, so every caller derived from
        # this (``kpis.estimate``, the holdings rows' ``TwinView``, the group
        # ``est_*`` fields, the scheduler tick) is empty/None and the official
        # figures carry the page unchanged. The twin-accuracy/divergence stats
        # are untouched — they do not come from here (see ``fund_divergence``).
        return {}
    plans = _fund_plans(session, session_date=session_date, strict=False)
    if plans is None:
        return {}
    prev_date = previous_trading_session(session_date)
    prev_close_at = _session_close_utc(prev_date)
    out: dict[int, TwinEstimate] = {}
    for f in plans.funds:
        if not f.pending or f.twin is None or f.twin_prev_close is None:
            continue
        p = f.position
        seen = [t for t in f.session_rows if t <= at]
        twin_now = f.twin_at(at) or f.twin_prev_close
        est_px = estimate_value(f.prev_nav, twin_now, f.twin_prev_close)
        currency = p.account.native_currency.upper()
        eur_per_native = (
            p.current_value_eur / p.current_value_native if p.current_value_native else Decimal(0)
        )
        eur_per_native_prev = (
            eur_per_native_at(session, prev_date, currency)
            if currency not in {"EUR", "USD"}
            else None
        )
        leg = EstimateLeg(currency, p.shares, eur_per_native, eur_per_native_prev)
        iid = p.instrument.id
        previous = out.get(iid)
        if previous is not None:
            out[iid] = replace(previous, legs=(*previous.legs, leg))
            continue
        out[iid] = TwinEstimate(
            instrument_id=iid,
            symbol=p.instrument.symbol,
            twin_symbol=f.twin,
            tier=twin_tier(p.instrument.symbol, f.twin),
            currency=p.instrument.native_currency.upper(),
            session_date=session_date,
            prev_nav=f.prev_nav,
            est_px=est_px,
            twin_now=twin_now,
            twin_prev_close=f.twin_prev_close,
            at=(max(seen) if seen else prev_close_at).replace(tzinfo=UTC),
            legs=(leg,),
        )
    return out


def estimate_adjustment(
    estimates: Iterable[TwinEstimate], fx_eur_usd: Decimal | None
) -> tuple[Decimal | None, Decimal | None]:
    """``(eur, usd)`` to add to the official total: ``sum(shares x (est_px - prev_nav))``.

    Valued at ONE EUR/USD rate (USD per 1 EUR), never converting a return: USD
    legs are FX-free in USD and divided by the rate for EUR, EUR legs the reverse.
    Without a usable rate only an all-EUR book has a EUR figure (the USD one, and
    the EUR one of a USD fund, is ``None``). Exactly ``(0, 0)`` for no estimates
    (a posted NAV).
    """
    holdings: list[Holding] = []
    for est in estimates:
        holdings.extend(est.delta_holdings())
    if not holdings:
        return Decimal(0), Decimal(0)
    if fx_eur_usd is None or fx_eur_usd <= 0:
        if all(h.currency.upper() == "EUR" for h in holdings):
            return sum((h.native_value for h in holdings), start=Decimal(0)), None
        return None, None
    return value_at_rate(holdings, fx_eur_usd)


def _leg_value(
    leg: EstimateLeg,
    price: Decimal,
    fx_eur_usd: Decimal | None,
    ccy: str,
    *,
    eur_per_native: Decimal | None = None,
) -> Decimal | None:
    """``shares x price`` of one leg in ``ccy`` at ONE EUR/USD rate (``None``: rate needed, missing).

    ``eur_per_native`` overrides ``leg.eur_per_native`` for a non-EUR/USD leg: the
    previous-close mark (:func:`estimate_day_move`) must use THAT close's own
    rate, not ``leg.eur_per_native`` (today's valuation ratio) — see
    :class:`EstimateLeg`.
    """
    amount = leg.shares * price
    if leg.currency == ccy:
        return amount
    if leg.currency not in {"EUR", "USD"}:
        rate = eur_per_native if eur_per_native is not None else leg.eur_per_native
        eur = amount * rate
        if ccy == "EUR":
            return eur
        return eur * fx_eur_usd if fx_eur_usd and fx_eur_usd > 0 else None
    if not fx_eur_usd or fx_eur_usd <= 0:
        return None
    return amount / fx_eur_usd if leg.currency == "USD" else amount * fx_eur_usd


def previous_close_fx(session: Session, session_date: date) -> Decimal | None:
    """EUR/USD (USD per EUR) the previous session's valuation uses: the rate beside that
    session's last intraday sample, falling back to its daily rate.

    This must stay ``session_close_rate`` of the previous trading day, because that is
    what ``metrics_service`` values the previous close at. Using the daily rate here
    instead made the Holdings rows' ``est_today_move`` and the hero's ``move_est``
    disagree by the gap between the two marks whenever intraday samples existed — that
    is, always in production, and never in a fixture that has no intraday FX.
    """
    return day_baseline_rate(session, previous_trading_session(session_date))


def day_baseline_rate(session: Session, prev_date: date) -> Decimal | None:
    """The EUR/USD rate the day's baseline (``prev_date``'s closing book) is valued at.

    THE ONE-LINE SWITCH for the open question "which rate does the new day's baseline
    use at the 09:30 rollover?". Today: the previous session's 16:00 ET close rate
    (``session_close_rate``). The alternative (previous close prices x the rate at the
    09:30 open) would change only this return. Every baseline (hero, holdings, twins,
    scheduler tick, graph reference, overnight/currency box) goes through here.
    """
    return session_close_rate(session, prev_date)


def daily_growth_leg_fx(
    session: Session,
    on: date,
    *,
    now: datetime,
    live_rate: Decimal | None,
    now_leg: bool = False,
) -> Decimal | None:
    """The EUR/USD rate for one leg (``on``) of a single-day growth mark.

    The day-move rule (see :func:`metrics_service.fx_revaluation`): the baseline
    (previous) leg uses ``on``'s 16:00 ET session-close rate; the ``now_leg`` uses the
    LIVE rate (``live_rate``) only while the US market is open, and ``on``'s close rate
    once it has shut (the day figure is FROZEN at the close, 2026-11-16). ``now_leg``
    falls back to the live rate only when no close rate is known.
    The older description below is kept for the baseline leg.

    Ported from the web companion's ``graphAnchorFx`` chain
    (``marketOpen ? liveFx : (sessionCloseFx ?? settledPrevFx ?? liveFx)``),
    adapted to resolve *per leg date* rather than always "the current session",
    because a daily-growth figure has two legs (the prior close and "now") that
    can each be a different date:

    * ``on`` is **today and the US market is open right now** — that session
      hasn't settled yet, so its own live rate *is* the correct anchor (no
      freeze: in-session FX movement belongs in the growth figure).
    * **otherwise** — ``on``'s session has settled (it is a past session, or it
      is today but the market has since closed), so the figure must not keep
      drifting with the after-hours EUR/USD tick (forex trades on past the
      16:00 ET close). Resolved via :func:`session_close_rate`, which already
      implements the completeness-gated ``sessionCloseFx ?? settledPrevFx``
      half of the chain (a captured intraday sample that actually reached the
      close, else that date's settled ECB/Frankfurter rate); ``live_rate`` is
      used only as the final resort when even that yields nothing (no FX
      history at all for ``on``).

    Used for the **growth** legs only — :func:`metrics_service._compute_daily_growth`
    and ``readmodels.queries.overview_query._instrument_daily_growth`` — never for a
    holding's *current value*, which must keep re-marking at the live rate even
    after the close (💱 AGENTS.md: this resolver governs the growth/move figures,
    not valuations, and never substitutes a different date's rate — it only
    changes which *source* supplies ``on``'s own rate).
    """
    if now_leg and live_rate is not None and is_us_market_open(now):
        return live_rate
    if not now_leg and on == exchange_today(now) and is_us_market_open(now):
        # Legacy callers (no ``now_leg``) marking today's open session.
        return live_rate
    resolved = day_baseline_rate(session, on)
    return resolved if resolved is not None else live_rate


def day_figure_fx(session: Session, *, now: datetime, live_rate: Decimal | None) -> Decimal | None:
    """The EUR/USD rate a DAY figure's "now" mark uses (day rule of 2026-11-16).

    The live rate while the US market is open; once it has shut the day figure is frozen
    at the session's 16:00 close rate (``session_close_rate`` of the last session), so
    it stops moving with the evening's FX. Falls back to the live rate without a close
    rate. Values (totals, holdings' current value) are NOT day figures and stay live.
    """
    if is_us_market_open(now):
        return live_rate
    close = session_close_rate(session, last_session_date(now))
    return close if close is not None and close > 0 else live_rate


def estimate_day_move(
    est: TwinEstimate,
    fx_now: Decimal | None,
    fx_prev_close: Decimal | None,
    ccy: str,
) -> tuple[Decimal | None, Decimal | None]:
    """``(money, fraction)``: a pending fund's estimated day move since its last official NAV.

    The ONE definition used by the holdings row, the group, and the tick. It follows
    the convention of a live-priced holding's day move: today's value (at ``est_px``)
    valued at the rate now, minus yesterday's value (at ``prev_nav``) valued at the
    previous close's rate, in ``ccy``. So in the other currency the FX move since the
    previous close is part of the day move, exactly as for a stock, and no return is
    ever converted. The fraction is that value ratio minus 1. The holding's stale
    last-session move is never involved. ``(None, None)`` when a needed rate is missing.

    A leg booked in a third currency (not EUR/USD) is marked "now" at
    ``leg.eur_per_native`` and at the previous close with
    ``leg.eur_per_native_prev_close`` — two different rates, so the overnight move
    in that currency is not dropped (see :class:`EstimateLeg`).
    """
    now_value = Decimal(0)
    prev_value = Decimal(0)
    for leg in est.legs:
        now = _leg_value(leg, est.est_px, fx_now, ccy)
        prev = _leg_value(
            leg, est.prev_nav, fx_prev_close, ccy, eur_per_native=leg.eur_per_native_prev_close
        )
        if now is None or prev is None:
            return None, None
        now_value += now
        prev_value += prev
    money = now_value - prev_value
    return money, (money / prev_value if prev_value > 0 else None)


def estimate_day_split(
    est: TwinEstimate,
    *,
    fx_now: Decimal | None,
    fx_prev_close: Decimal | None,
    fx_open: Decimal | None,
) -> HoldingDaySplit | None:
    """A pending fund's ☀/☾ cut of its ESTIMATED day move while the market trades.

    The same marks as :func:`estimate_day_move` (today at ``est_px`` and the rate now,
    the previous close at ``prev_nav`` and that close's rate) plus the previous close
    at the rate of today's open, cut by :func:`domain.day_move.open_day_split`: the
    night part is last night's currency move A on the fund's previous NAV, the day
    part B+C is the rest, including the whole estimated price move. So session +
    overnight == the row's estimated day move, and the portfolio's estimated session
    (``metrics_service.open_session_split`` with ``estimates``) is the sum of these.
    A third-currency leg keeps its previous-close rate at the open (no open rate is
    known for it). ``None`` without a needed rate.
    """
    from investment_dashboard.domain.day_move import open_day_split  # noqa: PLC0415

    if fx_open is None or fx_open <= 0:
        return None
    marks: dict[str, tuple[Decimal | None, Decimal | None, Decimal | None]] = {}
    for ccy in ("EUR", "USD"):
        now_v: Decimal | None = Decimal(0)
        open_v: Decimal | None = Decimal(0)
        prev_v: Decimal | None = Decimal(0)
        for leg in est.legs:
            prev_rate = leg.eur_per_native_prev_close
            n = _leg_value(leg, est.est_px, fx_now, ccy)
            o = _leg_value(leg, est.prev_nav, fx_open, ccy, eur_per_native=prev_rate)
            p = _leg_value(leg, est.prev_nav, fx_prev_close, ccy, eur_per_native=prev_rate)
            now_v = None if n is None or now_v is None else now_v + n
            open_v = None if o is None or open_v is None else open_v + o
            prev_v = None if p is None or prev_v is None else prev_v + p
        marks[ccy] = (now_v, open_v, prev_v)
    return open_day_split(
        now=(marks["EUR"][0], marks["USD"][0]),
        at_open=(marks["EUR"][1], marks["USD"][1]),
        prev=(marks["EUR"][2], marks["USD"][2]),
    )


def estimate_move_pct(
    est: TwinEstimate, fx_now: Decimal | None, fx_prev_close: Decimal | None
) -> dict[str, Decimal | None]:
    """:func:`estimate_day_move`'s fraction for both currencies (the tick's ``pct``)."""
    return {c: estimate_day_move(est, fx_now, fx_prev_close, c)[1] for c in ("EUR", "USD")}


@dataclass(frozen=True)
class FundDivergence:
    """A fund's twin divergence (see :func:`investment_dashboard.domain.late_data.divergences`).

    ``last_prev_nav`` is the fund's NAV before ``stats.last_date``, to turn the last
    gap (a fraction) into money: ``shares x last_prev_nav x stats.last_gap``.
    """

    stats: Divergence
    last_prev_nav: Decimal


#: A twin price this close to the session's TRUE close (or earlier in the last
#: 5-minute bar) counts as that session's close when no exact close row was stored.
_CLOSE_TOLERANCE = timedelta(minutes=10)

#: Clock time (ET) of an NYSE "half day" close — 13:00 instead of the regular
#: 16:00 — observed the Friday after Thanksgiving and, when they fall on a
#: weekday, July 3rd and December 24th (see :func:`_is_early_close_day`). Not
#: exhaustive — the NYSE occasionally adds an ad hoc half day — but it covers the
#: recurring ones that would otherwise silently drop a whole session from the
#: twin-divergence stats: no stored twin row ever lands near the (wrong) 16:00
#: instant (:func:`twin_session_closes`).
_EARLY_CLOSE = time(13, 0)


def _nth_weekday_of_month(year: int, month: int, weekday: int, nth: int) -> date:
    """The ``nth`` ``weekday`` (Mon=0 … Sun=6) of ``month`` in ``year``."""
    first = date(year, month, 1)
    offset = (weekday - first.weekday()) % 7
    return first + timedelta(days=offset + (nth - 1) * 7)


def _is_early_close_day(day: date) -> bool:
    """Whether NYSE trades a shortened (13:00 ET close) session on ``day``.

    Covers the recurring half days: the Friday after Thanksgiving, and — when
    they fall on a weekday and are not themselves a full holiday — July 3rd and
    December 24th. An ad hoc half day the NYSE occasionally adds outside these is
    not modelled.

    The explicit table in ``domain/market_hours`` is authoritative for the years it
    lists; the derived rule below only answers for other years.
    """
    table_years = {d.year for d in market_hours.EARLY_CLOSE_DAYS}
    if table_years and min(table_years) <= day.year <= max(table_years):
        return market_hours.is_early_close_day(day)
    if day.weekday() >= _SATURDAY:
        return False
    thanksgiving = _nth_weekday_of_month(day.year, 11, 3, 4)  # 4th Thursday of November
    if day == thanksgiving + timedelta(days=1):
        return True
    return day in (date(day.year, 7, 3), date(day.year, 12, 24)) and not is_us_market_holiday(day)


def _session_actual_close_utc(session_date: date) -> datetime:
    """Naive-UTC instant of ``session_date``'s TRUE close.

    13:00 ET on an early-close day (see :func:`_is_early_close_day`), else the
    regular 16:00 ET close (:func:`_session_close_utc`). Used only where the
    session's genuine close instant matters — the twin-divergence stats
    (:func:`twin_session_closes`) and the retention that must keep exactly what
    they accept (:func:`prune_twin_prices`) — the rest of this module's 16:00
    assumption (live capture, reconstruction, curve bounds) is intentionally left
    as-is (see the market-hours module docstring).
    """
    if _is_early_close_day(session_date):
        close_local = datetime.combine(session_date, _EARLY_CLOSE, tzinfo=_MARKET_TZ)
        return close_local.astimezone(UTC).replace(tzinfo=None)
    return _session_close_utc(session_date)


def _session_close_rows(rows: dict[datetime, Decimal]) -> dict[date, tuple[datetime, Decimal]]:
    """``{session date: (captured_at, price)}`` — the stored row nearest that
    session's TRUE close (early-close aware), within :data:`_CLOSE_TOLERANCE`.

    Shared by :func:`twin_session_closes` (the divergence stats) and
    :func:`prune_twin_prices` (retention must keep exactly what this would
    accept — never a row the reader would select as a close that pruning then
    discards because it wasn't at the nominal 16:00 instant).
    """
    best: dict[date, tuple[datetime, Decimal]] = {}
    for at, price in rows.items():
        if price <= 0:
            continue
        day = session_date_of(at)
        close_at = _session_actual_close_utc(day)
        if close_at - _CLOSE_TOLERANCE <= at <= close_at and (day not in best or at > best[day][0]):
            best[day] = (at, price)
    return best


def twin_session_closes(rows: dict[datetime, Decimal]) -> dict[date, Decimal]:
    """``{session date: twin close}`` from stored twin rows (naive UTC instants).

    A session's close is its newest row within :data:`_CLOSE_TOLERANCE` of that
    session's TRUE close — the regular 16:00 ET close, or 13:00 ET on a half day
    (:func:`_is_early_close_day`) — else the last 5-minute bar; sessions the
    server never watched have none.
    """
    return {day: price for day, (_at, price) in _session_close_rows(rows).items()}


def divergence_window() -> int:
    """Setting ``twin.divergence_window`` (Settings > Data refresh), in sessions."""
    from investment_dashboard.domain.late_data import DEFAULT_DIVERGENCE_WINDOW  # noqa: PLC0415
    from investment_dashboard.services import settings_service  # noqa: PLC0415

    try:
        configured = settings_service.get_or("twin.divergence_window", DEFAULT_DIVERGENCE_WINDOW)
        return max(1, int(configured))
    except (TypeError, ValueError):  # pragma: no cover - settings unreadable
        return DEFAULT_DIVERGENCE_WINDOW


#: Registry default (and fallback) for ``twin.estimates_enabled``: the estimate
#: replaces the headline total by default; the owner opts out, not in.
DEFAULT_ESTIMATES_ENABLED = True


def estimates_enabled(session: Session) -> bool:
    """Setting ``twin.estimates_enabled`` (Settings > Data refresh).

    The single master switch for every ETF-twin *estimate* (as opposed to the
    twin-accuracy / divergence figures, which keep tracking regardless): checked
    once here, at the source :func:`_twin_estimates` reads from, rather than at
    each of its callers (the overview's ``kpis.estimate``, the holdings rows'
    ``TwinView``, the group ``est_*`` fields, and the scheduler tick all derive
    from the same empty-when-off result). Takes ``session`` (rather than reading
    through the process-wide settings cache like :func:`divergence_window`) so a
    change is visible immediately within the same request/session that made it.
    """
    from investment_dashboard.services import settings_service  # noqa: PLC0415

    try:
        return bool(
            settings_service.get_or(
                "twin.estimates_enabled", DEFAULT_ESTIMATES_ENABLED, session=session
            )
        )
    except (TypeError, ValueError):  # pragma: no cover - settings unreadable
        return DEFAULT_ESTIMATES_ENABLED


def fund_divergence(
    session: Session, *, instrument_id: int, twin_symbol: str, now: datetime | None = None
) -> FundDivergence | None:
    """How far ``twin_symbol`` strayed from the fund's official NAV over recent sessions.

    Fund NAVs come from the stored daily closes, twin closes from the stored twin
    rows (kept 400 days, backfilled once for a year); sessions with a dividend or
    distribution in the ledger are left out. ``None`` without a shared return.
    """
    from investment_dashboard.db import cache_read_session, memo  # noqa: PLC0415
    from investment_dashboard.domain.late_data import divergences  # noqa: PLC0415
    from investment_dashboard.repositories import (  # noqa: PLC0415
        symbol_prices_repo,
        transactions_repo,
    )
    from investment_dashboard.services import prices_service  # noqa: PLC0415

    now = now or datetime.now(UTC)
    session_date = last_session_date(now)
    window = divergence_window()

    def compute() -> FundDivergence | None:
        fund_closes = {
            d: v
            for d, v in prices_service.closes_for_instrument(session, instrument_id).items()
            if d <= session_date
        }
        start = _session_start_utc(session_date - TWIN_CLOSE_RETENTION)
        with cache_read_session(session) as cache:
            rows = symbol_prices_repo.prices_in_range(
                cache, [twin_symbol], start, _session_close_utc(session_date)
            )
        twin_closes = twin_session_closes(rows.get(twin_symbol, {}))
        excluded = {
            t.date
            for t in transactions_repo.list_transactions(
                session,
                instrument_id=instrument_id,
                kinds=("dividend_cash", "dividend_reinvest"),
            )
        }
        stats = divergences(fund_closes, twin_closes, window=window, excluded=excluded)
        if stats is None:
            return None
        return FundDivergence(stats, fund_closes[stats.last_prev_date])

    return memo(
        session, ("fund_divergence", instrument_id, twin_symbol, session_date, window), compute
    )


def is_estimating(session: Session, instrument_id: int, now: datetime | None = None) -> bool:
    """Whether ``instrument_id``'s fund is being estimated from its twin right now.

    ``False`` when the fund is not currently held, its NAV for the session has
    already posted, or :func:`estimates_enabled` is off (the same source every
    other estimate consumer reads).
    """
    now = now or datetime.now(UTC)
    return instrument_id in twin_estimates(session, now)


def year_backfill_done(session: Session, symbol: str) -> bool:
    """Whether the one-year daily-close backfill has completed for ``symbol``'s twin."""
    return bool(app_config_service.get(session, f"{_TWIN_YEAR_PREFIX}{symbol}"))


def twin_price_coverage(
    session: Session, symbol: str, *, now: datetime | None = None
) -> dict[str, object]:
    """Stored-history summary for one twin: session-close coverage + newest raw instant.

    Reads the same window :func:`fund_divergence` reads (intraday bars plus the
    :data:`TWIN_CLOSE_RETENTION` window of session closes), so the counts here
    agree with what the divergence stats actually see. ``last_price_at`` is the
    newest stored instant of any kind (a live intraday bar counts, not only a
    recognised session close), for "is this twin being fetched at all".
    """
    from investment_dashboard.db import cache_read_session  # noqa: PLC0415
    from investment_dashboard.repositories import symbol_prices_repo  # noqa: PLC0415

    today = last_session_date(now or datetime.now(UTC))
    start = _session_start_utc(today - TWIN_CLOSE_RETENTION)
    end = _session_close_utc(today)
    with cache_read_session(session) as cache:
        rows = symbol_prices_repo.prices_in_range(cache, [symbol], start, end).get(symbol, {})
    closes = twin_session_closes(rows)
    return {
        "stored_sessions": len(closes),
        "first_session": min(closes) if closes else None,
        "last_session": max(closes) if closes else None,
        "last_price_at": max(rows) if rows else None,
    }


def live_point_adjustment_eur(
    session: Session, *, at: datetime, fx: Decimal | None, now: datetime | None = None
) -> Decimal:
    """1D-line value minus the official total at instant ``at`` (the fund estimate).

    The scheduler's live graph point is the official total; adding this gives
    the point on the 1D line itself. While the session runs no fund's NAV has
    posted, so this equals the hero's estimate adjustment at the same instant.
    """
    return live_point_adjustment(session, at=at, fx=fx, now=now)[0] or Decimal(0)


def live_point_adjustment(
    session: Session, *, at: datetime, fx: Decimal | None, now: datetime | None = None
) -> tuple[Decimal | None, Decimal | None]:
    """``(eur, usd)`` of :func:`live_point_adjustment_eur`; the USD one is FX-free."""
    now = now or datetime.now(UTC)
    aware_at = at if at.tzinfo is not None else at.replace(tzinfo=UTC)
    # The session comes from ``now``, the twin price from the sample instant ``at``.
    session_date = last_session_date(now)
    estimates = memo_twin_estimates_at(session, session_date, aware_at)
    return estimate_adjustment(estimates.values(), fx)


def memo_twin_estimates_at(
    session: Session, session_date: date, at: datetime
) -> dict[int, TwinEstimate]:
    """:func:`twin_estimates` for an explicit session and twin-price instant (memoised)."""
    from investment_dashboard.db import memo  # noqa: PLC0415

    naive = _to_naive_utc(at)
    return memo(
        session,
        ("twin_estimates", session_date, naive.replace(microsecond=0)),
        lambda: _twin_estimates(session, session_date, naive),
    )


def _store_twin_closes(
    cache: Session,
    closes: dict[str, dict[date, Decimal]],
    *,
    prev_date: date,
    session_date: date,
    live_at: datetime,
) -> int:
    """Store each twin's previous close (at that close's instant) and today's price at ``live_at``.

    ``live_at`` is the live sample instant while the session runs, or the
    session's TRUE close instant once the market has shut and the caller is
    capturing the settled print (see the "missing_close" branch in
    :func:`refresh_twin_prices`).
    """
    from investment_dashboard.repositories import symbol_prices_repo  # noqa: PLC0415

    written = 0
    for symbol, by_day in closes.items():
        rows: dict[datetime, Decimal] = {}
        if (prev := by_day.get(prev_date)) is not None and prev > 0:
            rows[_session_close_utc(prev_date)] = prev
        if (cur := by_day.get(session_date)) is not None and cur > 0:
            rows[live_at] = cur
        written += symbol_prices_repo.upsert_prices(cache, symbol, _regular_only(rows))
    return written


#: ``app_config`` key prefix: ``{prefix}{symbol}:{session date}`` -> "1" once that
#: earlier week session's twin bars are stored (a past session never changes).
_TWIN_WEEK_PREFIX = "intraday_twin_week:"

#: Minimum gap between two backfill attempts of one twin that returned nothing
#: (a provider hiccup must not turn into a request every tick).
_WEEK_RETRY = timedelta(minutes=30)
_week_attempts: dict[str, datetime] = {}


def backfill_week_twin_prices(
    session: Session,
    twins: list[str],
    *,
    now: datetime,
    range_fetcher: object | None = None,
) -> int:
    """Store the twins' intraday bars for the *earlier* sessions of the 1W window.

    The 1W graph draws every session's funds from their twin; the last session is
    filled by :func:`refresh_twin_prices`, the others (plus the session before the
    window, whose close is the first session's reference) are fetched here in one
    multi-day download per tick, and only for twin/session pairs not yet stored.
    A pair is marked done once bars came back; one that returned nothing is retried
    at most every :data:`_WEEK_RETRY`. Returns rows written.
    """
    from investment_dashboard.adapters import yfinance_client  # noqa: PLC0415
    from investment_dashboard.db import cache_read_session, cache_write_session  # noqa: PLC0415
    from investment_dashboard.repositories import symbol_prices_repo  # noqa: PLC0415

    window = recent_trading_sessions(now)
    sessions = [previous_trading_session(window[0]), *window[:-1]]
    with cache_read_session(session) as cache:
        stored = symbol_prices_repo.prices_in_range(
            cache, twins, _session_start_utc(sessions[0]), _session_close_utc(sessions[-1])
        )
    keys = {(s, d): f"{_TWIN_WEEK_PREFIX}{s}:{d.isoformat()}" for s in twins for d in sessions}
    done = app_config_service.get_many(session, list(keys.values()))
    missing: dict[str, list[date]] = {}
    for symbol in twins:
        for day in sessions:
            lo, hi = _session_start_utc(day), _session_close_utc(day)
            have = sum(1 for t in stored.get(symbol, {}) if lo <= t <= hi)
            if have < 2 and not done.get(keys[(symbol, day)]):
                missing.setdefault(symbol, []).append(day)
    due = [
        s
        for s in missing
        if now - _week_attempts.get(s, datetime.min.replace(tzinfo=UTC)) >= _WEEK_RETRY
    ]
    if not due:
        return 0
    for symbol in due:
        _week_attempts[symbol] = now
    first = min(d for s in due for d in missing[s])
    last = max(d for s in due for d in missing[s])
    fetch_bars = range_fetcher or yfinance_client.fetch_intraday_closes_range
    bars = fetch_bars(due, first, last, interval=RECONSTRUCT_INTERVAL)  # type: ignore[operator]
    written = 0
    got: list[tuple[str, date]] = []
    with cache_write_session(session) as cache:
        for symbol in due:
            wanted = set(missing[symbol])
            rows: dict[datetime, Decimal] = {}
            days_seen: dict[date, int] = {}
            for at, price in (bars.get(symbol) or {}).items():
                day = session_date_of(at)
                if (
                    price > 0
                    and day in wanted
                    and at <= _session_close_utc(day)
                    and is_regular_session_quote(at)
                ):
                    rows[at] = price
                    days_seen[day] = days_seen.get(day, 0) + 1
            written += symbol_prices_repo.upsert_prices(cache, symbol, rows)
            got += [(symbol, d) for d, n in days_seen.items() if n >= 2]
    for symbol, day in got:
        app_config_service.set_value(session, keys[(symbol, day)], "1")
    if written:
        log.info("twin prices: backfilled %d earlier-session row(s) for the 1W", written)
    return written


#: How long a twin's session-close rows are kept (the divergence statistics read them);
#: the intraday bars around them are pruned to the 1W window as before.
TWIN_CLOSE_RETENTION = timedelta(days=400)

#: ``app_config`` key prefix: ``{prefix}{symbol}`` -> "1" once that twin's one-year
#: daily-close backfill stored rows (a one-time job per twin).
_TWIN_YEAR_PREFIX = "intraday_twin_year_closes:"

#: Days of daily closes fetched once per twin for the divergence statistics.
_TWIN_YEAR_DAYS = 365

_YEAR_RETRY = timedelta(minutes=30)
_year_attempts: dict[str, datetime] = {}

#: After this many attempts that returned no rows, a twin's one-year backfill is
#: abandoned (its "done" marker is set anyway) instead of being retried every 30
#: minutes forever — a twin the provider can never serve (delisted, wrong ticker,
#: a persistent outage) would otherwise burn 48 calls/day indefinitely.
_YEAR_MAX_ATTEMPTS = 8

#: ``app_config`` key prefix: ``{prefix}{symbol}`` -> failed-attempt count so far
#: (cleared once a backfill succeeds or the twin is given up on).
_TWIN_YEAR_ATTEMPTS_PREFIX = "intraday_twin_year_attempts:"

#: ``app_config`` key prefix: ``{prefix}{symbol}`` -> "1" once a twin has been
#: given up on (see :data:`_YEAR_MAX_ATTEMPTS`). Deliberately separate from the
#: "done" marker (:data:`_TWIN_YEAR_PREFIX`), which means "has real data": a
#: twin that never got any data would otherwise read as having a hole (its
#: newest close is always "missing") and the staleness re-check
#: (:func:`_stale_year_backfills`) would mark it due again forever, undoing the
#: give-up.
_TWIN_YEAR_ABANDONED_PREFIX = "intraday_twin_year_abandoned:"

#: A "done" twin is re-backfilled once its newest stored session-close has fallen
#: this many trading sessions behind the last completed session: downtime (the
#: app off for a stretch) can leave a hole in the divergence history that the
#: one-shot "done" marker would otherwise hide forever. Re-running is a plain
#: re-fetch of the whole year (``upsert_prices`` safely overwrites any instant
#: already stored), not a special gap-targeting path.
_YEAR_STALE_TRADING_DAYS = 5


def _trading_days_before(day: date, n: int) -> date:
    """``n`` trading sessions (holiday-aware) strictly before ``day``."""
    for _ in range(n):
        day = previous_trading_session(day)
    return day


def _stale_year_backfills(
    session: Session, done_symbols: list[str], *, last_done: date
) -> set[str]:
    """``done_symbols`` whose newest stored session-close has fallen behind ``last_done``.

    Reads only the small recent window needed to judge staleness (see
    :data:`_YEAR_STALE_TRADING_DAYS`), not the whole year.
    """
    from investment_dashboard.db import cache_read_session  # noqa: PLC0415
    from investment_dashboard.repositories import symbol_prices_repo  # noqa: PLC0415

    if not done_symbols:
        return set()
    cutoff = _trading_days_before(last_done, _YEAR_STALE_TRADING_DAYS)
    with cache_read_session(session) as cache:
        recent = symbol_prices_repo.prices_in_range(
            cache, done_symbols, _session_start_utc(cutoff), _session_close_utc(last_done)
        )
    return {
        symbol
        for symbol in done_symbols
        if (newest := max(_session_close_rows(recent.get(symbol, {})), default=None)) is None
        or newest < cutoff
    }


def backfill_twin_year_closes(
    session: Session,
    twins: list[str],
    *,
    now: datetime,
    fetcher: object | None = None,
) -> int:
    """Store one year of each twin's daily closes (at the session-close instant), once.

    The twin-divergence statistics compare the fund's official NAV return with the
    twin's close-to-close return; the twin's close rows otherwise exist only for
    days the server was running. One daily-closes call per tick covers every twin
    not done yet (plus any "done" twin whose stored history has fallen stale, see
    :func:`_stale_year_backfills`); a twin is marked done (``app_config``) once
    rows came back. One that returns nothing is retried at most every 30 minutes,
    up to :data:`_YEAR_MAX_ATTEMPTS` before it is abandoned. Every attempt — rows
    stored, nothing came back, or giving up — leaves an activity line. Returns
    rows written.
    """
    from investment_dashboard.activity_log import activity  # noqa: PLC0415
    from investment_dashboard.adapters import yfinance_client  # noqa: PLC0415
    from investment_dashboard.db import cache_write_session  # noqa: PLC0415
    from investment_dashboard.repositories import symbol_prices_repo  # noqa: PLC0415

    keys = {s: f"{_TWIN_YEAR_PREFIX}{s}" for s in twins}
    abandoned_keys = {s: f"{_TWIN_YEAR_ABANDONED_PREFIX}{s}" for s in twins}
    done = app_config_service.get_many(session, list(keys.values()))
    abandoned = app_config_service.get_many(session, list(abandoned_keys.values()))
    never = datetime.min.replace(tzinfo=UTC)
    session_date = last_session_date(now)
    # A daily bar of a session still running is its price now, not its close.
    last_done = session_date - timedelta(days=1) if is_us_market_open(now) else session_date
    stale = _stale_year_backfills(
        session, [s for s in twins if done.get(keys[s])], last_done=last_done
    )
    due = [
        s
        for s in twins
        if not abandoned.get(abandoned_keys[s])
        and (not done.get(keys[s]) or s in stale)
        and now - _year_attempts.get(s, never) >= _YEAR_RETRY
    ]
    if not due:
        return 0
    for symbol in due:
        _year_attempts[symbol] = now
    fetch_closes = fetcher or yfinance_client.fetch_closes
    closes = fetch_closes(
        due, session_date - timedelta(days=_TWIN_YEAR_DAYS), session_date + timedelta(days=1)
    )  # type: ignore[operator]
    written = 0
    stored: dict[str, int] = {}
    with cache_write_session(session) as cache:
        for symbol in due:
            rows = {
                _session_close_utc(day): price
                for day, price in (closes.get(symbol) or {}).items()
                if price > 0 and day <= last_done and _is_trading_day(day)
            }
            if rows:
                written += symbol_prices_repo.upsert_prices(cache, symbol, rows)
                stored[symbol] = len(rows)
    attempt_keys = {s: f"{_TWIN_YEAR_ATTEMPTS_PREFIX}{s}" for s in due}
    for symbol, count in stored.items():
        app_config_service.set_value(session, keys[symbol], "1")
        app_config_service.delete_key(session, attempt_keys[symbol])
        activity("market_data").info(
            "twin prices: stored %d daily close(s) of the last year for %s (divergence history)",
            count,
            symbol,
        )
    failed = [s for s in due if s not in stored]
    if failed:
        counts = app_config_service.get_many(session, [attempt_keys[s] for s in failed])
        for symbol in failed:
            attempts = int(counts.get(attempt_keys[symbol]) or 0) + 1
            if attempts >= _YEAR_MAX_ATTEMPTS:
                # Give up for good: the divergence stats simply run without that
                # twin's history. NOT the "done" marker (that means "has real
                # data" and would make the staleness re-check revive the retry).
                app_config_service.set_value(session, abandoned_keys[symbol], "1")
                app_config_service.delete_key(session, attempt_keys[symbol])
                activity("market_data").warning(
                    "twin prices: giving up on %s's 1-year close backfill after %d attempt(s) "
                    "with no data",
                    symbol,
                    attempts,
                )
            else:
                app_config_service.set_value(session, attempt_keys[symbol], str(attempts))
                activity("market_data").info(
                    "twin prices: 1-year close backfill for %s returned no rows "
                    "(attempt %d/%d, retrying)",
                    symbol,
                    attempts,
                    _YEAR_MAX_ATTEMPTS,
                )
    return written


def prune_twin_prices(session: Session, *, now: datetime) -> None:
    """Drop twin rows past retention.

    Intraday bars go once older than the 1W window (plus 7 days); the session-close
    rows stay for :data:`TWIN_CLOSE_RETENTION`. The rows kept in that older window
    are exactly the ones :func:`twin_session_closes` would accept as a session's
    close (same tolerance, early-close aware) — read from what is actually
    stored, never a synthetic "exact 16:00" instant — so a close row the
    provider landed a few minutes off the nominal close (or on a half day) is
    never pruned out from under the divergence stats.
    """
    from investment_dashboard.activity_log import activity  # noqa: PLC0415
    from investment_dashboard.db import cache_read_session, cache_write_session  # noqa: PLC0415
    from investment_dashboard.repositories import symbol_prices_repo  # noqa: PLC0415

    bars_cutoff = week_window_start_utc(now) - timedelta(days=7)
    oldest = _to_naive_utc(now) - TWIN_CLOSE_RETENTION
    with cache_read_session(session) as cache:
        symbols = symbol_prices_repo.distinct_symbols(cache)
        stored = symbol_prices_repo.prices_in_range(cache, symbols, oldest, bars_cutoff)
    keep = {at for rows in stored.values() for at, _price in _session_close_rows(rows).values()}
    with cache_write_session(session) as cache:
        dropped = symbol_prices_repo.delete_before(cache, bars_cutoff, keep=list(keep))
        dropped += symbol_prices_repo.delete_before(cache, oldest)
    if dropped:
        activity("market_data").info(
            "twin prices: pruned %d row(s) past retention (kept %d session-close row(s))",
            dropped,
            len(keep),
        )


#: ``app_config`` key recording the exchange date twin-price retention last ran,
#: so the ~400-day scan + two full-table deletes happen at most once a day
#: rather than on every refresh tick.
_TWIN_PRUNE_KEY = "intraday_twin_pruned_day"


def _maybe_prune_twin_prices(session: Session, *, now: datetime) -> None:
    """Run :func:`prune_twin_prices` at most once per exchange day.

    Called unconditionally from :func:`refresh_twin_prices` (even with no twins
    currently held) so removing the last twin does not strand its rows forever —
    the table still decays on its usual retention schedule.
    """
    today = exchange_today(now)
    if app_config_service.get(session, _TWIN_PRUNE_KEY) == today.isoformat():
        return
    prune_twin_prices(session, now=now)
    app_config_service.set_value(session, _TWIN_PRUNE_KEY, today.isoformat())


def _twin_closes_wanted(
    twins: list[str], stored: dict[str, dict[datetime, Decimal]], now: datetime
) -> list[str]:
    """The twins whose daily closes :func:`refresh_twin_prices` must fetch now.

    While the market is open: every twin (the price now). Once it shuts: only the
    twins still missing the previous close or this session's TRUE close.
    """
    session_date = last_session_date(now)
    prev_date = previous_trading_session(session_date)
    prev_close_at = _session_close_utc(prev_date)
    true_close_at = _session_actual_close_utc(session_date)
    market_open = is_us_market_open(now)
    missing_prev = [
        s for s in twins if _latest_at_or_before(stored.get(s, {}), prev_close_at) is None
    ]
    # A twin whose session just ended needs its TRUE close captured once: the
    # live capture above only ever writes a sample stamped *before* the bell
    # (`is_us_market_open` is strictly `t < 16:00`, and the loop stops the
    # moment it flips false), so without this `twin_now` would stay pinned to
    # that stale pre-close sample forever once the market shuts — the next
    # write to this twin isn't until tomorrow's session, by which point this
    # session is no longer the one any estimate is built from. Checked against
    # a genuine post-bell print (`>= true_close_at`), not the lenient
    # close-tolerance window :func:`_session_close_rows` accepts elsewhere —
    # that window is wide enough to count the very pre-close sample this is
    # meant to replace.
    missing_close = (
        []
        if market_open
        else [
            s
            for s in twins
            if not any(t >= true_close_at for t in stored.get(s, {}) if t > prev_close_at)
        ]
    )
    if market_open:
        return list(twins)
    return sorted(set(missing_prev) | set(missing_close))


def _stored_twin_rows(
    session: Session, twins: list[str], now: datetime
) -> dict[str, dict[datetime, Decimal]]:
    from investment_dashboard.db import cache_read_session  # noqa: PLC0415
    from investment_dashboard.repositories import symbol_prices_repo  # noqa: PLC0415

    session_date = last_session_date(now)
    prev_date = previous_trading_session(session_date)
    with cache_read_session(session) as cache:
        return symbol_prices_repo.prices_in_range(
            cache, twins, _session_start_utc(prev_date), _session_close_utc(session_date)
        )


def twin_closes_request(
    session: Session,
    *,
    now: datetime | None = None,
    positions: list[Position] | None = None,
) -> tuple[list[str], date, date] | None:
    """``(symbols, start, end)`` of the daily-closes call :func:`refresh_twin_prices` will make.

    ``None`` when it makes none. Lets the refresh tick start that download while
    the holdings' own prices are still in flight (network only; the rows are
    written later by :func:`refresh_twin_prices` on the tick's thread). Reads only.
    """
    from investment_dashboard.services import positions_service  # noqa: PLC0415

    now = now or datetime.now(UTC)
    held = positions if positions is not None else positions_service.compute_positions(session)
    twins = twin_symbols(held)
    if not twins:
        return None
    wanted = _twin_closes_wanted(twins, _stored_twin_rows(session, twins, now), now)
    if not wanted:
        return None
    session_date = last_session_date(now)
    return wanted, previous_trading_session(session_date), session_date + timedelta(days=1)


def refresh_twin_prices(
    session: Session,
    *,
    now: datetime | None = None,
    fetcher: object | None = None,
    intraday_fetcher: object | None = None,
    range_fetcher: object | None = None,
    positions: list[Position] | None = None,
) -> int:
    """Fetch and store the twins' prices for the current / last session.

    While the market is open: one daily-closes call for all twins gives the
    previous close and the price now. Once it shuts, the first refresh of the
    new "closed" state makes one more daily-closes call to capture each twin's
    TRUE settled close for the session that just ended (a genuine post-bell
    print, not the last pre-close sample the live capture above was left
    with) — the same "once after the bell" guarantee
    :func:`prices_service.refresh_prices` already gives a directly-held
    holding. A session without intraday twin rows yet (twin just set, a
    restart) is backfilled once from 5-minute bars, also after the close; the
    earlier sessions of the 1W window are backfilled likewise
    (:func:`backfill_week_twin_prices`). Returns rows written. ``fetcher`` /
    ``intraday_fetcher`` / ``range_fetcher`` replace the yfinance calls in tests.
    ``positions`` (the tick's own, already computed) saves a recomputation.
    A no-op (no network) without twins.
    """
    from investment_dashboard.adapters import yfinance_client  # noqa: PLC0415
    from investment_dashboard.db import cache_write_session  # noqa: PLC0415
    from investment_dashboard.repositories import symbol_prices_repo  # noqa: PLC0415
    from investment_dashboard.services import positions_service  # noqa: PLC0415

    now = now or datetime.now(UTC)
    # Unconditional: must still run with no twins held (otherwise removing the
    # last one strands its rows forever), and is cheap to call every tick since
    # it self-limits to once per exchange day.
    _maybe_prune_twin_prices(session, now=now)
    held = positions if positions is not None else positions_service.compute_positions(session)
    twins = twin_symbols(held)
    if not twins:
        return 0
    session_date = last_session_date(now)
    prev_date = previous_trading_session(session_date)
    prev_close_at = _session_close_utc(prev_date)
    close_at = _session_close_utc(session_date)
    true_close_at = _session_actual_close_utc(session_date)
    market_open = is_us_market_open(now)
    stored = _stored_twin_rows(session, twins, now)
    written = 0
    fetch_closes = fetcher or yfinance_client.fetch_closes
    wanted = _twin_closes_wanted(twins, stored, now)
    if wanted:
        closes = fetch_closes(wanted, prev_date, session_date + timedelta(days=1))  # type: ignore[operator]
        with cache_write_session(session) as cache:
            written += _store_twin_closes(
                cache,
                closes,
                prev_date=prev_date,
                session_date=session_date,
                live_at=min(_to_naive_utc(now), close_at) if market_open else true_close_at,
            )
    keys = {s: f"{_TWIN_BACKFILLED_PREFIX}{s}" for s in twins}
    done = app_config_service.get_many(session, list(keys.values()))
    sparse = [
        s
        for s in twins
        if sum(1 for t in stored.get(s, {}) if t > prev_close_at) < 2
        and done.get(keys[s]) != session_date.isoformat()
    ]
    if sparse:
        fetch_bars = intraday_fetcher or yfinance_client.fetch_intraday_closes
        bars = fetch_bars(sparse, session_date, interval=RECONSTRUCT_INTERVAL)  # type: ignore[operator]
        with cache_write_session(session) as cache:
            for symbol in sparse:
                rows = {
                    t: v
                    for t, v in (bars.get(symbol) or {}).items()
                    if v > 0 and t <= close_at and is_regular_session_quote(t)
                }
                written += symbol_prices_repo.upsert_prices(cache, symbol, rows)
        for symbol in sparse:
            app_config_service.set_value(session, keys[symbol], session_date.isoformat())
        log.info(
            "twin prices: backfilled %s for %s from 5-minute bars", ", ".join(sparse), session_date
        )
    try:
        written += backfill_week_twin_prices(session, twins, now=now, range_fetcher=range_fetcher)
    except Exception:  # best-effort: the 1W then keeps its per-day NAV steps
        log.warning("twin prices: 1W backfill failed", exc_info=True)
    try:
        written += backfill_twin_year_closes(session, twins, now=now, fetcher=fetcher)
    except Exception:  # best-effort: the divergence stats then use what is stored
        log.warning("twin prices: 1-year close backfill failed", exc_info=True)
    if written:
        log.info(
            "twin prices: %d row(s) stored for %s (%s)", written, session_date, ", ".join(twins)
        )
    return written


def record_twin_prices(
    *,
    now: datetime | None = None,
    positions: list[Position] | None = None,
    fetcher: object | None = None,
) -> int:
    """:func:`refresh_twin_prices` in its own session, for the refresh tick. Never raises.

    ``positions`` and ``fetcher`` (e.g. a download the tick already started) pass
    straight through.
    """
    from investment_dashboard.db import ledger_session_scope  # noqa: PLC0415

    try:
        with ledger_session_scope() as session:
            return refresh_twin_prices(session, now=now, positions=positions, fetcher=fetcher)
    except Exception:  # pragma: no cover - defensive: twin prices are best-effort
        log.warning("twin price capture failed", exc_info=True)
        return 0


def force_twin_year_backfill(
    session: Session, *, now: datetime | None = None, fetcher: object | None = None
) -> dict[str, object]:
    """Manually re-run the one-year close backfill for every currently-held twin.

    The manual escape hatch behind the "Re-download ETF twin history" repair job:
    clears the "done", "abandoned" and attempt-count markers for each twin
    currently held, bypasses the inter-attempt throttle, then runs
    :func:`backfill_twin_year_closes` again. The automatic staleness re-check
    (:func:`_stale_year_backfills`) handles an ordinary gap on its own; this is
    for a twin that was abandoned (see :data:`_YEAR_MAX_ATTEMPTS`), or when the
    owner wants a clean re-pull right now rather than waiting for the next tick.
    Returns ``{"twins": [...], "written": n}``.
    """
    from investment_dashboard.services import positions_service  # noqa: PLC0415

    now = now or datetime.now(UTC)
    twins = twin_symbols(positions_service.compute_positions(session))
    if not twins:
        return {"twins": [], "written": 0}
    for symbol in twins:
        app_config_service.delete_key(session, f"{_TWIN_YEAR_PREFIX}{symbol}")
        app_config_service.delete_key(session, f"{_TWIN_YEAR_ABANDONED_PREFIX}{symbol}")
        app_config_service.delete_key(session, f"{_TWIN_YEAR_ATTEMPTS_PREFIX}{symbol}")
        _year_attempts.pop(symbol, None)
    written = backfill_twin_year_closes(session, twins, now=now, fetcher=fetcher)
    return {"twins": twins, "written": written}


def clear_twin_prices(session: Session) -> int:
    """Wipe every stored ETF-twin price (intraday bars and session closes).

    Resets every backfill/retention marker too (week, year, abandoned, attempts,
    prune) so a bad twin mapping — the wrong ETF set, or fixed after a typo —
    starts clean: the next refresh re-fetches everything from scratch instead of
    mixing in stale prices for a mapping that no longer applies. Returns rows
    deleted.
    """
    from investment_dashboard.activity_log import activity  # noqa: PLC0415
    from investment_dashboard.db import cache_write_session  # noqa: PLC0415
    from investment_dashboard.repositories import symbol_prices_repo  # noqa: PLC0415

    with cache_write_session(session) as cache:
        deleted = symbol_prices_repo.delete_all(cache)
    for prefix in (
        _TWIN_BACKFILLED_PREFIX,
        _TWIN_WEEK_PREFIX,
        _TWIN_YEAR_PREFIX,
        _TWIN_YEAR_ATTEMPTS_PREFIX,
        _TWIN_YEAR_ABANDONED_PREFIX,
    ):
        app_config_service.delete_by_prefix(session, prefix)
    app_config_service.delete_key(session, _TWIN_PRUNE_KEY)
    _year_attempts.clear()
    _week_attempts.clear()
    activity("market_data").info(
        "twin prices: cleared %d stored row(s) and reset every backfill marker", deleted
    )
    return deleted


#: Tolerance (seconds) before a session's 16:00 ET close within which the newest
#: stored intraday sample still counts as "having reached the close", for
#: :func:`session_close_rate`'s completeness gate. Ported from the web
#: companion's ``sessionTrackReachedClose`` completeness check
#: (``web/src/session-fx.ts``), which exists precisely so a track last fetched
#: *mid-session* can't masquerade as the settle. The web uses **zero**
#: tolerance for FX, because EUR/USD trades on past the equity close and so a
#: track that really was captured through the close always carries a bar at or
#: after it. A v6 intraday sample is different: it is captured only *while the
#: US market is open* (:func:`record_if_market_open` gates on
#: :func:`domain.market_hours.is_us_market_open`, which flips at 16:00 ET
#: sharp) or reconstructed on the 5-minute (:data:`RECONSTRUCT_INTERVAL`) grid,
#: so a genuinely complete session's *last* bar lands within one bar width
#: *before* the close rather than exactly at it — mirroring the web's
#: *price*-bar tolerance (``sessionBarsComplete``), not its zero-tolerance FX
#: one.
_SESSION_CLOSE_REACHED_TOLERANCE_SECONDS = 5 * 60


def session_close_rate(session: Session, session_date: date) -> Decimal | None:
    """EUR/USD (USD per 1 EUR) at ``session_date``'s 16:00 close.

    The rate stored beside the session's last intraday sample, **but only when
    that session's samples actually reached the close** — the completeness gate
    ported from the web companion's ``sessionCloseFxFromBars`` (see module
    :data:`_SESSION_CLOSE_REACHED_TOLERANCE_SECONDS`). A track last captured
    *mid-session* (the app wasn't open, or wasn't reconstructed, through to
    16:00 ET for this particular date) ends short of the close, so its newest
    sample is a stale mid-session rate, not the settle; handing that back would
    silently short-circuit the fallback below with a wrong, frozen value. So
    unless a sample actually reached the close, this falls straight through to
    that date's settled ECB/Frankfurter rate (:func:`fx_service.get_settled_rate`,
    forward-filled) — a real, always-available dated anchor, mirroring the web's
    ``settledPrevFx`` fallback. Deliberately **not** :func:`fx_service.get_rate_eur_to_quote`:
    that function overlays the still-ticking live intraday spot onto *today's*
    date, which would silently re-admit the live rate (and defeat the freeze)
    whenever ``session_date`` is today and no intraday sample exists yet.

    Memoised per request: a Holdings build asks for the same session's rate once per
    fund row (``_divergence_view``), and each miss scans a whole session of samples.

    **Legacy-schema degrade.** This can run against a
    v5.3.1-era ledger copy whose ``intraday_value`` table predates the
    ``fx_eur_usd`` column (added well after migration 0014, the v5 head) — the
    read below then raises ``OperationalError: no such column:
    intraday_value.fx_eur_usd`` instead of returning rows. That is just a
    stronger form of "no sample reached the close": the column simply cannot
    answer the question on that schema, so it is treated the same as an empty
    result and falls through to the settled rate. Any *other* operational
    error (a locked database, a corrupt file, a genuinely missing table) is not
    this situation and still propagates.
    """
    from investment_dashboard.db import cache_read_session, memo  # noqa: PLC0415
    from investment_dashboard.services import fx_service  # noqa: PLC0415

    def compute() -> Decimal | None:
        try:
            with cache_read_session(session) as cache:
                rows = intraday_repo.list_in_range(
                    cache, _session_open_utc(session_date), _session_close_utc(session_date)
                )
        except OperationalError as exc:
            if "no such column" not in str(exc):
                raise
            rows = []
        close_floor = _session_close_utc(session_date) - timedelta(
            seconds=_SESSION_CLOSE_REACHED_TOLERANCE_SECONDS
        )
        reached_close = any(
            r.captured_at >= close_floor and r.fx_eur_usd is not None and r.fx_eur_usd > 0
            for r in rows
        )
        if reached_close:
            for row in reversed(rows):
                if row.fx_eur_usd is not None and row.fx_eur_usd > 0:
                    return row.fx_eur_usd
        return fx_service.get_settled_rate(session, session_date, quote="USD")

    return memo(session, ("session_close_rate", session_date), compute)
