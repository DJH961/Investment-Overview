"""Extended-hours data probe (7.5.0, sources 7.5.1): who serves prices outside 9:30-16:00?

Every N minutes (setting ``diagnostics.extended_probe_minutes``) on weekdays and from
Sunday evening, one run asks about every symbol the ledger holds today, the extra
tickers typed in Settings, and the SPY / QQQ references:

* **Yahoo bars**: 5-minute bars with ``prepost=True`` (Yahoo has no overnight bars).
* **Yahoo quote**: the v7 quote asked with ``overnightPrice=true``, the only Yahoo
  answer that carries the overnight (Blue Ocean) price; ``marketState`` is recorded.
* **Tiingo**: one batched request to Tiingo's consolidated real-time feed for all
  probed symbols, only in the pre / post / break / overnight phases, only when a token
  is configured, at most every :data:`TIINGO_MIN_GAP` and inside the probe's own
  Tiingo cap (:data:`TIINGO_HOURLY_CAP` an hour, the daily-cap setting a day). Once
  per night (the first run after 04:00 ET) one more request fetches Tiingo's
  historical 5-minute bars for SPY to learn whether they cover the overnight session.

In the overnight phase a light run (setting ``diagnostics.extended_probe_overnight_minutes``)
between full runs makes ONE batched Yahoo quote request to sample the overnight
quote; the samples of the last two nights form a self-recorded overnight line (a test
of a 7.7 idea), summarized in the log after each night.

Per symbol, provider and phase (pre / regular / post / break / overnight / weekend) the
service remembers the newest sighting for 8 days. The Health tab shows the matrix.

Diagnostics only: nothing here feeds portfolio maths, prices or snapshots. The history is
a small JSON value in ``app_config`` (the convention of ``feed_stall_service``), written
with the backup-dirty marker off so a probe every few minutes never triggers a backup.
Each run leaves its findings in the ``market_data`` activity log (never a token).
"""

from __future__ import annotations

import asyncio
import json
import logging
import threading
from collections import Counter
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

from investment_dashboard.activity_log import activity
from investment_dashboard.adapters import tiingo_client, yfinance_probe
from investment_dashboard.domain import extended_hours_probe as eh
from investment_dashboard.domain.instruments import is_nav_priced
from investment_dashboard.domain.market_hours import MARKET_TZ, session_at
from investment_dashboard.errors import ConflictError, DomainError

log = logging.getLogger(__name__)

SETTING_ENABLED = "diagnostics.extended_probe_enabled"
SETTING_MINUTES = "diagnostics.extended_probe_minutes"
SETTING_OVERNIGHT_MINUTES = "diagnostics.extended_probe_overnight_minutes"
SETTING_EXTRA = "diagnostics.extended_probe_symbols"
SETTING_TIINGO_DAILY_CAP = "diagnostics.extended_probe_tiingo_daily_cap"
DEFAULT_MINUTES = 15
DEFAULT_OVERNIGHT_MINUTES = 5

#: Public reference tickers always probed (the only symbols committed to the repo).
REFERENCES: tuple[str, ...] = ("SPY", "QQQ")
#: The symbol whose Tiingo historical bars are fetched once a night.
NIGHT_BARS_SYMBOL = "SPY"
#: ``app_config`` key holding the probe's JSON store (latest run, matrix, night line...).
STORE_KEY = "extended_hours_probe"
KEEP_DAYS = 8
#: "Run now" is refused when a run started less than this ago.
MIN_RUN_GAP = timedelta(seconds=60)
#: Yahoo calls in flight at once (each symbol makes four).
WORKERS = 4
#: Sunday evening (ET hour) from which the probe starts to run.
_SUNDAY_FROM_HOUR = 18

# -- Tiingo budget. Every probe call is charged to the one shared Tiingo budget (the
# Settings caps the price fallback, FX and repairs also draw on, shown on the Tiingo
# usage card): the account allowance is real, whoever spends it (owner 2026-12-13).
# On top, the probe keeps to its own small slice so it never eats the whole budget.
#: The probe's own Tiingo requests per clock hour.
TIINGO_HOURLY_CAP = 6
#: Default of the daily-cap setting (0 switches the Tiingo checks off).
DEFAULT_TIINGO_DAILY_CAP = 100
#: Least time between two consolidated-quote requests (Tiingo is sampled less
#: often than Yahoo's 5-minute overnight sampling): 4 an hour at most.
TIINGO_MIN_GAP = timedelta(minutes=15) - timedelta(seconds=30)
#: Our recorded point counts as matching a Tiingo bar within this fraction (0.1 %).
MATCH_TOLERANCE = Decimal("0.001")

Fetcher = Callable[[str], yfinance_probe.RawProbe]
QuoteFetcher = Callable[[list[str], str], dict[str, tiingo_client.TiingoQuote]]
BarsFetcher = Callable[[str, date, date, str], dict[datetime, Decimal]]
TokenResolver = Callable[[], str | None]
ManyQuotes = Callable[[list[str]], dict[str, yfinance_probe.RawProbe]]


class RunTooSoonError(DomainError):
    """A manual run was asked for less than a minute after the last one -> 429."""

    http_status = 429


@dataclass(frozen=True)
class Target:
    """One symbol to probe (or to list as skipped)."""

    symbol: str
    source: str  # held | extra | reference
    fetch_symbol: str
    skipped: str | None = None


_lock = threading.Lock()
_state: dict[str, Any] = {"running": False, "last_started": None, "last_sampled": None}

Seen = dict[str, dict[str, tuple[datetime, Any, str]]]


def _now() -> datetime:
    return datetime.now(UTC)


def _phase(now: datetime) -> str:
    return eh.phase_key(session_at(now).phase)


def _et(at: datetime | None) -> str:
    return "-" if at is None else at.astimezone(MARKET_TZ).strftime("%H:%M")


# -- targets ------------------------------------------------------------------------


def targets(session: Any) -> list[Target]:
    """Held instruments, the extra symbols from Settings, then SPY / QQQ (deduplicated)."""
    from investment_dashboard.services import (  # noqa: PLC0415
        instruments_service,
        positions_service,
        prices_service,
        settings_service,
    )

    out: dict[str, Target] = {}
    held_ids = {p.instrument.id for p in positions_service.compute_positions(session) if p.shares}
    money_market = prices_service._money_market_ids(session)
    for view in instruments_service.list_instruments(session):
        if view.id not in held_ids:
            continue
        symbol = view.symbol.upper()
        skip: str | None = None
        if view.id in money_market:
            skip = "skipped: money-market fund"
        elif is_nav_priced(view.asset_class):
            skip = "skipped: mutual fund"
        elif view.asset_class in {"cash", "savings"}:
            skip = "skipped: cash"
        elif view.fetch_symbol is None:
            skip = "skipped: not priced from Yahoo"
        out.setdefault(symbol, Target(symbol, "held", (view.fetch_symbol or symbol).upper(), skip))
    extra = settings_service.get_or(SETTING_EXTRA, (), session)
    for raw in extra:
        symbol = str(raw).strip().upper()
        if symbol:
            out.setdefault(symbol, Target(symbol, "extra", symbol))
    for symbol in REFERENCES:
        out.setdefault(symbol, Target(symbol, "reference", symbol))
    return list(out.values())


# -- one symbol ---------------------------------------------------------------------


def summarize(target: Target, raw: yfinance_probe.RawProbe, *, now: datetime) -> dict[str, Any]:
    """The per-symbol record of one run (JSON-safe)."""
    by_phase = eh.bars_by_phase(raw.bars)
    newest = max(raw.bars, key=lambda b: b.time, default=None)
    newest_phase = eh.classify_times([newest.time])[0] if newest else None
    today_et = now.astimezone(MARKET_TZ).date()
    return {
        "symbol": target.symbol,
        "source": target.source,
        "skipped": None,
        "error": "; ".join(raw.errors) or None,
        "bar_counts": {p: by_phase[p].count for p in eh.PHASES},
        "newest_bar": (
            {
                "time": newest.time.isoformat(),
                "phase": newest_phase,
                "close": format(newest.close, "f"),
            }
            if newest and newest_phase
            else None
        ),
        "fast_price": None if raw.fast_price is None else format(raw.fast_price, "f"),
        "info": raw.info_fields,
        "quote_type": raw.quote_type,
        "market_state": raw.market_state,
        "tiingo": None,
        "newest_daily": raw.newest_daily.isoformat() if raw.newest_daily else None,
        "daily_after_today": (None if raw.newest_daily is None else raw.newest_daily > today_et),
    }


def _skipped_summary(target: Target) -> dict[str, Any]:
    return {
        "symbol": target.symbol,
        "source": target.source,
        "skipped": target.skipped,
        "error": None,
        "bar_counts": dict.fromkeys(eh.PHASES, 0),
        "newest_bar": None,
        "fast_price": None,
        "info": {},
        "quote_type": None,
        "market_state": None,
        "tiingo": None,
        "newest_daily": None,
        "daily_after_today": None,
    }


def _quote_seen(raw: yfinance_probe.RawProbe) -> dict[str, tuple[datetime, Any, str]]:
    """Phase -> newest Yahoo quote sighting, filed by the phase of the quote's time."""
    out: dict[str, tuple[datetime, Any, str]] = {}
    quotes = list(raw.sightings)
    for quote, phase in zip(quotes, eh.classify_times([q.time for q in quotes]), strict=True):
        old = out.get(phase)
        if old is None or quote.time > old[0]:
            out[phase] = (quote.time, quote.price, eh.PROVIDER_LABEL["yahoo_quote"])
    return out


def _sightings(raw: yfinance_probe.RawProbe) -> Seen:
    """Provider -> phase -> (time, price, source): the newest bar and quote per phase."""
    bars: dict[str, tuple[datetime, Any, str]] = {}
    for phase, pb in eh.bars_by_phase(raw.bars).items():
        if pb.last_time is not None and pb.last_close is not None:
            bars[phase] = (pb.last_time, pb.last_close, eh.PROVIDER_LABEL["yahoo_bars"])
    return {"yahoo_bars": bars, "yahoo_quote": _quote_seen(raw)}


# -- storage ------------------------------------------------------------------------


def _load(session: Any) -> dict[str, Any]:
    from investment_dashboard.services import app_config_service  # noqa: PLC0415

    raw = app_config_service.get(session, STORE_KEY)
    if not raw:
        return {}
    try:
        data = json.loads(raw)
    except ValueError:
        log.warning("ignoring unreadable %s value", STORE_KEY)
        return {}
    return data if isinstance(data, dict) else {}


def _save(store: dict[str, Any]) -> None:
    from investment_dashboard.db import SKIP_DIRTY_INFO, config_session_scope  # noqa: PLC0415
    from investment_dashboard.services import app_config_service  # noqa: PLC0415

    with config_session_scope() as cfg:
        cfg.info[SKIP_DIRTY_INFO] = True  # diagnostics: never worth a backup
        app_config_service.set_value(cfg, STORE_KEY, json.dumps(store, separators=(",", ":")))


def _merge_symbol(
    record: Any, seen: Seen, *, now: datetime
) -> dict[str, dict[str, dict[str, str]]]:
    """Fold one run's per-provider sightings into a symbol's stored record."""
    split = eh.split_by_provider(record)
    out: dict[str, dict[str, dict[str, str]]] = {}
    for provider in eh.PROVIDERS:
        merged = eh.merge_seen(
            split.get(provider), seen.get(provider, {}), now=now, keep_days=KEEP_DAYS
        )
        if merged:
            out[provider] = merged
    return out


def _record_night_points(store: dict[str, Any], provider: str, symbol: str, seen: Any) -> bool:
    """Add an overnight sighting to the night line; ``True`` when it is a new point."""
    hit = seen.get("overnight") if isinstance(seen, dict) else None
    if hit is None:
        return False
    line = store.setdefault("night_line", {}).setdefault(provider, {})
    return eh.add_point(line.setdefault(symbol, []), hit[0], Decimal(str(hit[1])))


def _prune_night_line(store: dict[str, Any], now: datetime) -> None:
    lines = store.get("night_line") or {}
    for provider in list(lines):
        for symbol in list(lines[provider]):
            kept = eh.prune_points(lines[provider][symbol], now=now)
            if kept:
                lines[provider][symbol] = kept
            else:
                del lines[provider][symbol]
        if not lines[provider]:
            del lines[provider]


# -- Tiingo -------------------------------------------------------------------------


def _default_token() -> str | None:
    from investment_dashboard.services.prices_service import (  # noqa: PLC0415
        _resolve_tiingo_token,
    )

    return _resolve_tiingo_token()


def _default_quotes(symbols: list[str], token: str) -> dict[str, tiingo_client.TiingoQuote]:
    return tiingo_client.fetch_consolidated_quotes(symbols, token=token)


def _default_bars(symbol: str, start: date, end: date, token: str) -> dict[datetime, Decimal]:
    return tiingo_client.fetch_consolidated_intraday(symbol, start, end, token=token)


def _shared_usage(now: datetime) -> tuple[int, int, bool]:
    """``(hour_used, day_used, rate_limited)`` of the shared Tiingo fallback budget."""
    try:
        from investment_dashboard.db import ledger_session_scope  # noqa: PLC0415
        from investment_dashboard.repositories import tiingo_state_repo  # noqa: PLC0415

        with ledger_session_scope() as session:
            state = tiingo_state_repo.load(session, now.astimezone(UTC).replace(tzinfo=None))
        return state.hour_used, state.day_used, state.rate_limited_at is not None
    except Exception:  # a probe never fails on a budget read; assume nothing used
        log.debug("could not read the shared Tiingo budget", exc_info=True)
        return 0, 0, False


def _charge_shared(calls: int, now: datetime) -> tuple[bool, int]:
    """Charge ``calls`` to the shared Tiingo budget; ``(granted, left_before)``."""
    from investment_dashboard.services import tiingo_usage_service  # noqa: PLC0415

    try:
        return tiingo_usage_service.reserve(calls, now=now)
    except Exception:  # a budget we cannot read is a budget we must not spend
        log.warning("could not charge the shared Tiingo budget; probe skips Tiingo", exc_info=True)
        return False, 0


def _budget(store: dict[str, Any], now: datetime) -> dict[str, Any]:
    """The probe's own Tiingo counters, reset on a new clock hour / New York day."""
    budget: dict[str, Any] = store.setdefault("tiingo_budget", {})
    day = now.astimezone(MARKET_TZ).date().isoformat()
    hour = now.astimezone(UTC).strftime("%Y-%m-%dT%H")
    if budget.get("day") != day:
        budget.update(day=day, day_used=0, cap_logged=[])
    if budget.get("hour") != hour:
        budget.update(hour=hour, hour_used=0)
    return budget


def _reserve(calls: int, store: dict[str, Any], *, now: datetime, daily_cap: int) -> str | None:
    """Charge ``calls`` to the probe's Tiingo budget; ``None`` when granted, else why not."""
    budget = _budget(store, now)
    reason: str | None = None
    if budget["day_used"] + calls > daily_cap:
        reason = f"probe cap reached ({budget['day_used']}/{daily_cap} today)"
    elif budget["hour_used"] + calls > TIINGO_HOURLY_CAP:
        reason = f"probe cap reached ({budget['hour_used']}/{TIINGO_HOURLY_CAP} this hour)"
    else:
        _hour_used, _day_used, limited = _shared_usage(now)
        if limited:
            reason = "Tiingo rate limit hit this hour"
        else:
            granted, left = _charge_shared(calls, now)
            if not granted:
                reason = f"shared Tiingo budget used up ({left} left)"
    if reason is not None:
        key = reason.split(" (")[0]
        if key not in budget["cap_logged"]:  # log once per day per kind of stop
            budget["cap_logged"].append(key)
            activity("market_data").info("extended-hours probe: Tiingo check stopped: %s", reason)
        return reason
    budget["day_used"] += calls
    budget["hour_used"] += calls
    return None


def _note_rate_limit(now: datetime) -> None:
    try:
        from investment_dashboard.db import ledger_session_scope  # noqa: PLC0415
        from investment_dashboard.repositories import tiingo_state_repo  # noqa: PLC0415

        with ledger_session_scope() as session:
            tiingo_state_repo.mark_rate_limited(session, now.astimezone(UTC).replace(tzinfo=None))
    except Exception:
        log.debug("could not record the Tiingo rate limit", exc_info=True)


def _call_error(exc: Exception, now: datetime) -> str:
    from investment_dashboard.adapters._retry import RateLimitedError  # noqa: PLC0415

    if isinstance(exc, RateLimitedError):
        _note_rate_limit(now)
        return "error: rate limited (HTTP 429)"
    return f"error: {type(exc).__name__}"


def _tiingo_quotes(  # noqa: PLR0911 - one early return per reason to skip
    live: list[Target],
    store: dict[str, Any],
    *,
    now: datetime,
    phase: str,
    token: str | None,
    daily_cap: int,
    fetch: QuoteFetcher,
) -> tuple[str, dict[str, dict[str, Any]]]:
    """One batched consolidated-feed request; ``(status, {symbol: record})``."""
    if phase not in eh.EXTENDED_PHASES:
        return f"skipped: {phase} phase", {}
    if not token:
        return "skipped: no Tiingo token", {}
    if daily_cap <= 0:
        return "skipped: switched off in Settings", {}
    last = store.get("tiingo_last_quote_at")
    if last and now - datetime.fromisoformat(last) < TIINGO_MIN_GAP:
        return "skipped: asked less than 15 minutes ago", {}
    why = _reserve(1, store, now=now, daily_cap=daily_cap)
    if why is not None:
        return f"skipped: {why}", {}
    store["tiingo_last_quote_at"] = now.isoformat()
    by_fetch = {t.fetch_symbol: t.symbol for t in live}
    try:
        quotes = fetch(sorted(by_fetch), token)
    except Exception as exc:
        return _call_error(exc, now), {}
    prev: dict[str, Any] = store.setdefault("tiingo_prev", {})
    out: dict[str, dict[str, Any]] = {}
    for fetch_symbol, symbol in by_fetch.items():
        quote = quotes.get(fetch_symbol.upper())
        if quote is None or quote.as_of is None:
            continue
        at = quote.as_of.replace(tzinfo=UTC)
        before = prev.get(symbol) or {}
        out[symbol] = {
            "price": format(quote.price, "f"),
            "time": at.isoformat(),
            "phase": eh.classify_times([at])[0],
            "moved": None if not before else before.get("price") != format(quote.price, "f"),
            "new_time": None if not before else before.get("time") != at.isoformat(),
        }
        prev[symbol] = {"price": out[symbol]["price"], "time": out[symbol]["time"]}
    for gone in set(prev) - set(by_fetch.values()):
        del prev[gone]
    return f"asked {len(by_fetch)} symbols, {len(out)} answered", out


def _night_due(store: dict[str, Any], now: datetime) -> date | None:
    """The night (New York date it ended) to review now, or ``None``.

    The first run after 04:00 ET on a weekday reviews the night that just ended.
    """
    local = now.astimezone(MARKET_TZ)
    if local.weekday() >= 5 or local.hour < 4 or local.hour >= 20:
        return None
    night = local.date()
    return None if store.get("night_reviewed") == night.isoformat() else night


def _night_bars(
    night: date,
    store: dict[str, Any],
    *,
    now: datetime,
    token: str | None,
    daily_cap: int,
    fetch: BarsFetcher,
) -> tuple[dict[str, Any], dict[datetime, Decimal]]:
    """Tiingo historical 5-minute bars of SPY for the day before ``night`` and the night."""
    record: dict[str, Any] = {"night": night.isoformat(), "symbol": NIGHT_BARS_SYMBOL}
    if not token:
        return {**record, "status": "skipped: no Tiingo token"}, {}
    if daily_cap <= 0:
        return {**record, "status": "skipped: switched off in Settings"}, {}
    why = _reserve(1, store, now=now, daily_cap=daily_cap)
    if why is not None:
        return {**record, "status": f"skipped: {why}"}, {}
    try:
        raw = fetch(NIGHT_BARS_SYMBOL, night - timedelta(days=1), night, token)
    except Exception as exc:
        return {**record, "status": _call_error(exc, now)}, {}
    bars = {(t if t.tzinfo else t.replace(tzinfo=UTC)): c for t, c in raw.items()}
    counts = eh.count_bars(list(bars))
    return {**record, "status": f"{len(bars)} bars", "counts": counts}, bars


def _line_text(stats: eh.LineStats) -> str:
    if stats.distinct == 0:
        return "no points"
    moved = f"moved {stats.low}..{stats.high}" if stats.moved else f"flat {stats.low}"
    gap = "-" if stats.max_gap_minutes is None else f"{stats.max_gap_minutes} min"
    return (
        f"{stats.distinct} points from {stats.samples} samples, "
        f"{_et(stats.first)}-{_et(stats.last)} ET, largest gap {gap}, {moved}"
    )


def _review_night(
    night: date, store: dict[str, Any], bars: dict[datetime, Decimal], bars_status: str
) -> list[str]:
    """One "recorded overnight line" line per provider for the night that ended."""
    lines: list[str] = []
    recorded = store.get("night_line") or {}
    for provider in ("yahoo_quote", "tiingo"):
        parts: list[str] = []
        for symbol, points in sorted((recorded.get(provider) or {}).items()):
            mine = [p for p in points if eh.night_of(datetime.fromisoformat(p[0])) == night]
            text = f"{symbol} {_line_text(eh.line_stats(mine))}"
            if symbol == NIGHT_BARS_SYMBOL and bars and mine:
                within, with_bar = eh.match_bars(mine, bars, tolerance=MATCH_TOLERANCE)
                text += f", {within}/{with_bar} within 0.1% of the Tiingo bar"
            parts.append(text)
        lines.append(
            f"recorded overnight line ({eh.PROVIDER_LABEL[provider]}) night to {night}: "
            + ("; ".join(parts) if parts else "no points recorded")
            + (f" | tiingo bars {NIGHT_BARS_SYMBOL}: {bars_status}" if provider == "tiingo" else "")
        )
    return lines


# -- a run --------------------------------------------------------------------------


def run_once(
    *,
    trigger: str = "schedule",
    fetch: Fetcher | None = None,
    now: datetime | None = None,
    tiingo_fetch: QuoteFetcher | None = None,
    tiingo_bars: BarsFetcher | None = None,
    resolve_token: TokenResolver | None = None,
) -> dict[str, Any] | None:
    """Probe every target once and store the result; ``None`` when a run is in progress."""
    if not _lock.acquire(blocking=False):
        return None
    started = now or _now()
    try:
        _state["running"] = True
        _state["last_started"] = started
        _state["last_sampled"] = started
        return _run(
            trigger=trigger,
            fetch=fetch or yfinance_probe.probe_symbol,
            now=started,
            tiingo_fetch=tiingo_fetch or _default_quotes,
            tiingo_bars=tiingo_bars or _default_bars,
            resolve_token=resolve_token or _default_token,
        )
    finally:
        _state["running"] = False
        _lock.release()


def _token(resolve: TokenResolver) -> str | None:
    try:
        return resolve() or None
    except Exception:
        log.debug("Tiingo token lookup failed", exc_info=True)
        return None


def _run(  # noqa: PLR0915 - one run, read top to bottom
    *,
    trigger: str,
    fetch: Fetcher,
    now: datetime,
    tiingo_fetch: QuoteFetcher,
    tiingo_bars: BarsFetcher,
    resolve_token: TokenResolver,
) -> dict[str, Any]:
    from investment_dashboard.db import ledger_session_scope  # noqa: PLC0415
    from investment_dashboard.services import settings_service  # noqa: PLC0415

    t0 = datetime.now(UTC)
    with ledger_session_scope() as session:
        wanted = targets(session)
        store = _load(session)
        daily_cap = int(
            settings_service.get_or(SETTING_TIINGO_DAILY_CAP, DEFAULT_TIINGO_DAILY_CAP, session)
        )
    live = [t for t in wanted if t.skipped is None]
    phase = _phase(now)

    def one(target: Target) -> tuple[dict[str, Any], Seen]:
        try:
            raw = fetch(target.fetch_symbol)
        except Exception as exc:  # a probe reports, it never raises
            raw = yfinance_probe.RawProbe(errors=[f"probe: {type(exc).__name__}"])
        return summarize(target, raw, now=now), _sightings(raw)

    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        done = list(pool.map(one, live))
    results = {t.symbol: d for t, d in zip(live, done, strict=True)}

    # Tiingo needs the token only in the phases (and nights) where it is asked.
    night = _night_due(store, now)
    wants_tiingo = phase in eh.EXTENDED_PHASES or night is not None
    token = _token(resolve_token) if wants_tiingo else None
    tiingo_status, tiingo = _tiingo_quotes(
        live, store, now=now, phase=phase, token=token, daily_cap=daily_cap, fetch=tiingo_fetch
    )
    for symbol, rec in tiingo.items():
        summary, seen = results[symbol]
        summary["tiingo"] = rec
        at = datetime.fromisoformat(rec["time"])
        seen["tiingo"] = {rec["phase"]: (at, Decimal(rec["price"]), eh.PROVIDER_LABEL["tiingo"])}

    symbols: list[dict[str, Any]] = []
    matrix: dict[str, Any] = dict(store.get("matrix") or {})
    for target in wanted:
        if target.skipped is not None:
            symbols.append(_skipped_summary(target))
            continue
        summary, seen = results[target.symbol]
        symbols.append(summary)
        matrix[target.symbol] = _merge_symbol(matrix.get(target.symbol), seen, now=now)
        for provider in ("yahoo_quote", "tiingo"):
            _record_night_points(store, provider, target.symbol, seen.get(provider))
    keep = {t.symbol for t in wanted}
    # Symbols no longer probed keep their record until it ages out (8 days), then go.
    matrix = {
        s: m
        for s, m in ((s, _merge_symbol(m, {}, now=now)) for s, m in matrix.items())
        if m or s in keep
    }

    review: list[str] = []
    night_record: dict[str, Any] | None = None
    if night is not None:
        night_record, bars = _night_bars(
            night, store, now=now, token=token, daily_cap=daily_cap, fetch=tiingo_bars
        )
        review = _review_night(night, store, bars, _bars_text(night_record))
        store["night_reviewed"] = night.isoformat()
        store["night_bars"] = night_record
    _prune_night_line(store, now)

    duration_ms = int((datetime.now(UTC) - t0).total_seconds() * 1000)
    errors = sum(1 for s in symbols if s["error"])
    budget = _budget(store, now)
    tiingo_info: dict[str, Any] = {
        "status": tiingo_status,
        "day_used": budget["day_used"],
        "daily_cap": daily_cap,
        "hour_used": budget["hour_used"],
        "hourly_cap": TIINGO_HOURLY_CAP,
    }
    run = {
        "at": now.isoformat(),
        "phase": session_at(now).phase.value,
        "trigger": trigger,
        "duration_ms": duration_ms,
        "symbols": symbols,
        "tiingo": tiingo_info,
    }
    store.update(latest=run, matrix=matrix)
    _save(store)
    act = activity("market_data")
    act.info(
        "extended-hours probe (%s): %d symbols probed, %d skipped, %d with errors, phase=%s, ms=%d",
        trigger,
        len(live),
        len(wanted) - len(live),
        errors,
        run["phase"],
        duration_ms,
    )
    for line in verdict_lines(phase, live, results, tiingo_info, now=now):
        act.info("%s", line)
    for line in review:
        act.info("%s", line)
    return run


def _bars_text(record: dict[str, Any] | None) -> str:
    if not record:
        return "-"
    counts = record.get("counts")
    if not counts:
        return str(record.get("status"))
    order = ("overnight", "break", "post", "pre", "regular")
    return f"night to {record['night']}: " + ", ".join(f"{p} {counts.get(p, 0)}" for p in order)


#: A sighting counts as "fresh" for the verdict when it is at most this old.
FRESH_FOR = timedelta(minutes=30)


def _fresh(hit: tuple[datetime, Any, str] | None, now: datetime) -> bool:
    return hit is not None and now - hit[0] <= FRESH_FOR


def verdict_lines(
    phase: str,
    live: list[Target],
    results: dict[str, tuple[dict[str, Any], Seen]],
    tiingo: dict[str, Any],
    *,
    now: datetime,
) -> list[str]:
    """The run's findings in two log lines (Yahoo, Tiingo), readable from the server log.

    The Health tab shows the full matrix, but it lives in the config store; these
    lines are what someone with only log access sees. Per provider: how many symbols
    had a price in the current phase within ``FRESH_FOR`` and the values
    ("SPY 683.40@02:15"), else "-".
    """
    mins = int(FRESH_FOR.total_seconds() // 60)
    states = Counter(results[t.symbol][0].get("market_state") or "-" for t in live)
    state_text = ", ".join(f"{s} ({n})" for s, n in sorted(states.items())) or "-"
    sections: list[str] = []
    for provider in ("yahoo_bars", "yahoo_quote"):
        parts: list[str] = []
        fresh = 0
        for target in live:
            summary, seen = results[target.symbol]
            hit = seen.get(provider, {}).get(phase)
            if _fresh(hit, now) and hit is not None:
                fresh += 1
                parts.append(f"{target.symbol} {hit[1]}@{_et(hit[0])}")
            else:
                parts.append(f"{target.symbol} -" + (" (error)" if summary["error"] else ""))
        sections.append(f"{eh.PROVIDER_LABEL[provider]} {fresh}/{len(live)}: " + ", ".join(parts))
    ahead = sum(1 for t in live if results[t.symbol][0]["daily_after_today"])
    yahoo = (
        f"extended-hours verdict: phase={phase}, fresh = a price from this phase in the "
        f"last {mins} min, marketState {state_text} | "
        + " | ".join(sections)
        + f" | daily rows dated after today: {ahead}"
    )
    parts = []
    fresh = 0
    for target in live:
        rec = results[target.symbol][0].get("tiingo")
        if rec is None:
            continue
        at = datetime.fromisoformat(rec["time"])
        if rec["phase"] == phase and now - at <= FRESH_FOR:
            fresh += 1
        moved = {True: "moved", False: "same price", None: "first"}[rec["moved"]]
        parts.append(f"{target.symbol} {rec['price']}@{_et(at)} {rec['phase']} {moved}")
    budget = f"probe calls {tiingo['day_used']}/{tiingo['daily_cap']} today"
    status = str(tiingo["status"])
    if status.startswith("asked"):
        body = f"{fresh}/{len(live)}: " + (", ".join(parts) or "no answer")
    else:
        body = status
    return [yahoo, f"extended-hours verdict tiingo: phase={phase}, {body} ({budget})"]


# -- the light overnight sample -----------------------------------------------------


def _default_many(symbols: list[str]) -> dict[str, yfinance_probe.RawProbe]:
    return yfinance_probe.quote_many(symbols)


def sample_overnight(
    *, now: datetime | None = None, quotes: ManyQuotes | None = None
) -> dict[str, Any] | None:
    """One batched Yahoo quote request for every probed symbol (overnight phase).

    Feeds the Yahoo quote cells and the self-recorded night line between full runs.
    ``None`` when a run is in progress.
    """
    if not _lock.acquire(blocking=False):
        return None
    at = now or _now()
    try:
        _state["last_sampled"] = at
        return _sample(at, quotes or _default_many)
    finally:
        _lock.release()


def _sample(now: datetime, quotes: ManyQuotes) -> dict[str, Any]:
    from investment_dashboard.db import ledger_session_scope  # noqa: PLC0415

    with ledger_session_scope() as session:
        wanted = targets(session)
        store = _load(session)
    live = [t for t in wanted if t.skipped is None]
    try:
        raws = quotes([t.fetch_symbol for t in live])
        error = None
    except Exception as exc:
        raws, error = {}, type(exc).__name__
    matrix: dict[str, Any] = dict(store.get("matrix") or {})
    parts: list[str] = []
    new = 0
    for target in live:
        raw = raws.get(target.fetch_symbol.upper())
        seen = {"yahoo_quote": _quote_seen(raw)} if raw is not None else {}
        matrix[target.symbol] = _merge_symbol(matrix.get(target.symbol), seen, now=now)
        hit = seen.get("yahoo_quote", {}).get("overnight")
        is_new = _record_night_points(store, "yahoo_quote", target.symbol, seen.get("yahoo_quote"))
        new += int(is_new)
        if hit is None:
            parts.append(f"{target.symbol} -")
        else:
            parts.append(f"{target.symbol} {hit[1]}@{_et(hit[0])} {'new' if is_new else 'same'}")
    _prune_night_line(store, now)
    store["matrix"] = matrix
    _save(store)
    activity("market_data").info(
        "extended-hours overnight sample (yahoo quote): %d new of %d%s | %s",
        new,
        len(live),
        f", error {error}" if error else "",
        ", ".join(parts),
    )
    return {"new": new, "symbols": len(live)}


# -- read side ----------------------------------------------------------------------


def view(session: Any, *, now: datetime | None = None) -> dict[str, Any]:
    """The latest run plus the per-symbol x per-phase x provider matrix, for the Health tab."""
    from investment_dashboard.services import settings_service  # noqa: PLC0415

    at = now or _now()
    store = _load(session)
    latest = store.get("latest")
    matrix = store.get("matrix") or {}
    rows: list[dict[str, Any]] = []
    summary: dict[str, dict[str, Any]] = {
        p: {"seen": 0, "probed": 0, "by_provider": dict.fromkeys(eh.PROVIDERS, 0)}
        for p in eh.PHASES
    }
    for sym in (latest or {}).get("symbols", []):
        split = eh.split_by_provider(matrix.get(sym["symbol"]))
        cells: dict[str, Any] = {}
        for p in eh.PHASES:
            providers = {
                prov: (
                    {"last_time": split[prov][p]["time"], "price": split[prov][p]["price"]}
                    if p in split.get(prov, {})
                    else None
                )
                for prov in eh.PROVIDERS
            }
            newest = max(
                (split[prov][p] for prov in eh.PROVIDERS if p in split.get(prov, {})),
                key=lambda e: datetime.fromisoformat(e["time"]),
                default=None,
            )
            cells[p] = {
                "seen": newest is not None,
                "last_time": newest["time"] if newest else None,
                "price": newest["price"] if newest else None,
                "source": newest["source"] if newest else None,
                "bars_latest": sym["bar_counts"].get(p, 0),
                "providers": providers,
            }
        if sym["skipped"] is None:
            for p in eh.PHASES:
                summary[p]["probed"] += 1
                summary[p]["seen"] += int(cells[p]["seen"])
                for prov in eh.PROVIDERS:
                    summary[p]["by_provider"][prov] += int(cells[p]["providers"][prov] is not None)
        rows.append(
            {
                **sym,
                "market_state": sym.get("market_state"),
                "tiingo": sym.get("tiingo"),
                "cells": cells,
            }
        )
    tiingo = (latest or {}).get("tiingo") or {}
    return {
        "enabled": bool(settings_service.get_or(SETTING_ENABLED, True, session)),
        "interval_minutes": int(settings_service.get_or(SETTING_MINUTES, DEFAULT_MINUTES, session)),
        "overnight_minutes": int(
            settings_service.get_or(SETTING_OVERNIGHT_MINUTES, DEFAULT_OVERNIGHT_MINUTES, session)
        ),
        "running": bool(_state["running"]),
        "current_phase": session_at(at).phase.value,
        "phases": list(eh.PHASES),
        "providers": list(eh.PROVIDERS),
        "last_run_at": (latest or {}).get("at"),
        "last_run_phase": (latest or {}).get("phase"),
        "last_run_trigger": (latest or {}).get("trigger"),
        "last_run_ms": (latest or {}).get("duration_ms"),
        "keep_days": KEEP_DAYS,
        "tiingo_status": tiingo.get("status"),
        "summary": summary,
        "rows": rows,
    }


# -- run now / schedule -------------------------------------------------------------


def start_manual_run(
    *, now: datetime | None = None, fetch: Fetcher | None = None
) -> threading.Thread:
    """Start a run in the background (the answer polls ``view``); rate limited to 1/minute."""
    at = now or _now()
    if _state["running"]:
        raise ConflictError("A probe run is already in progress.")
    last = _state["last_started"]
    if last is not None and at - last < MIN_RUN_GAP:
        raise RunTooSoonError("The probe ran less than a minute ago; try again shortly.")
    thread = threading.Thread(
        target=lambda: run_once(trigger="manual", fetch=fetch),
        name="inv-extended-probe",
        daemon=True,
    )
    _state["last_started"] = at
    _state["running"] = True
    thread.start()
    return thread


def in_window(now: datetime) -> bool:
    """Weekdays around the clock (ET) plus Sunday evening; Saturday is skipped."""
    local = now.astimezone(MARKET_TZ)
    weekday = local.weekday()
    if weekday < 5:
        return True
    return weekday == 6 and local.hour >= _SUNDAY_FROM_HOUR


def is_due(now: datetime, *, interval_minutes: int, last: datetime | None) -> bool:
    if not in_window(now):
        return False
    return last is None or now - last >= timedelta(minutes=interval_minutes)


def sample_due(now: datetime, *, overnight_minutes: int, last: datetime | None) -> bool:
    """A light overnight sample is due (overnight phase, ``overnight_minutes`` since any run)."""
    if _phase(now) != "overnight":
        return False
    return last is None or now - last >= timedelta(minutes=overnight_minutes)


async def run_loop(*, poll_seconds: float = 60.0) -> None:
    """Background task: run the probe (or a light overnight sample) when due. Never raises."""
    from investment_dashboard.db import ledger_session_scope  # noqa: PLC0415
    from investment_dashboard.services import settings_service  # noqa: PLC0415

    while True:
        try:
            now = _now()
            if settings_service.get_or(SETTING_ENABLED, True):
                if _state["last_started"] is None:
                    with ledger_session_scope() as session:
                        stored = (_load(session).get("latest") or {}).get("at")
                    if stored:
                        _state["last_started"] = datetime.fromisoformat(stored)
                interval = int(settings_service.get_or(SETTING_MINUTES, DEFAULT_MINUTES))
                overnight = int(
                    settings_service.get_or(SETTING_OVERNIGHT_MINUTES, DEFAULT_OVERNIGHT_MINUTES)
                )
                if is_due(now, interval_minutes=interval, last=_state["last_started"]):
                    await asyncio.to_thread(run_once, trigger="schedule")
                elif sample_due(now, overnight_minutes=overnight, last=_state["last_sampled"]):
                    await asyncio.to_thread(sample_overnight)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.warning("extended-hours probe loop failed", exc_info=True)
        await asyncio.sleep(poll_seconds)


def reset_for_tests() -> None:
    _state["running"] = False
    _state["last_started"] = None
    _state["last_sampled"] = None
