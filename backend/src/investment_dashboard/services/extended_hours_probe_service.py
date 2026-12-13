"""Extended-hours data probe (7.5.0): what does Yahoo actually serve outside 9:30-16:00?

Every N minutes (setting ``diagnostics.extended_probe_minutes``) on weekdays and from
Sunday evening, one run asks Yahoo about every symbol the ledger holds today, the extra
tickers typed in Settings, and the SPY / QQQ references: 5-minute bars with
``prepost=True``, ``fast_info`` and the ``info`` fields about pre / post / overnight
quotes. Per symbol and phase (pre / regular / post / break / overnight / weekend) the
service remembers whether data was seen, the newest bar or quote time and its price, for
8 days. The Health tab shows the result so the owner can see from the app what the night
session really delivers.

Diagnostics only: nothing here feeds portfolio maths, prices or snapshots. The history is
a small JSON value in ``app_config`` (the convention of ``feed_stall_service``), written
with the backup-dirty marker off so a probe every 15 minutes never triggers a backup.
Each run leaves a line in the ``market_data`` activity log.
"""

from __future__ import annotations

import asyncio
import json
import logging
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from investment_dashboard.activity_log import activity
from investment_dashboard.adapters import yfinance_probe
from investment_dashboard.domain import extended_hours_probe as eh
from investment_dashboard.domain.instruments import is_nav_priced
from investment_dashboard.domain.market_hours import MARKET_TZ, session_at
from investment_dashboard.errors import ConflictError, DomainError

log = logging.getLogger(__name__)

SETTING_ENABLED = "diagnostics.extended_probe_enabled"
SETTING_MINUTES = "diagnostics.extended_probe_minutes"
SETTING_EXTRA = "diagnostics.extended_probe_symbols"
DEFAULT_MINUTES = 15

#: Public reference tickers always probed (the only symbols committed to the repo).
REFERENCES: tuple[str, ...] = ("SPY", "QQQ")
#: ``app_config`` key holding ``{"latest": run, "matrix": {symbol: {phase: seen}}}``.
STORE_KEY = "extended_hours_probe"
KEEP_DAYS = 8
#: "Run now" is refused when a run started less than this ago.
MIN_RUN_GAP = timedelta(seconds=60)
#: Yahoo calls in flight at once (each symbol makes four).
WORKERS = 4
#: Sunday evening (ET hour) from which the probe starts to run.
_SUNDAY_FROM_HOUR = 18

Fetcher = Callable[[str], yfinance_probe.RawProbe]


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
_state: dict[str, Any] = {"running": False, "last_started": None}


def _now() -> datetime:
    return datetime.now(UTC)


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
        "newest_daily": raw.newest_daily.isoformat() if raw.newest_daily else None,
        "daily_after_today": (None if raw.newest_daily is None else raw.newest_daily > today_et),
    }


def _sightings(raw: yfinance_probe.RawProbe) -> dict[str, tuple[datetime, Any, str]]:
    """Phase -> (time, price, source): the newest bar per phase plus quote fields."""
    seen: dict[str, tuple[datetime, Any, str]] = {}
    for phase, pb in eh.bars_by_phase(raw.bars).items():
        if pb.last_time is not None and pb.last_close is not None:
            seen[phase] = (pb.last_time, pb.last_close, "bar")
    quotes = list(raw.sightings)
    phases = eh.classify_times([q.time for q in quotes])
    for quote, phase in zip(quotes, phases, strict=True):
        old = seen.get(phase)
        if old is None or quote.time > old[0]:
            seen[phase] = (quote.time, quote.price, "quote")
    return seen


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


# -- a run --------------------------------------------------------------------------


def run_once(
    *,
    trigger: str = "schedule",
    fetch: Fetcher | None = None,
    now: datetime | None = None,
) -> dict[str, Any] | None:
    """Probe every target once and store the result; ``None`` when a run is in progress."""
    if not _lock.acquire(blocking=False):
        return None
    started = now or _now()
    try:
        _state["running"] = True
        _state["last_started"] = started
        return _run(trigger=trigger, fetch=fetch or yfinance_probe.probe_symbol, now=started)
    finally:
        _state["running"] = False
        _lock.release()


def _run(*, trigger: str, fetch: Fetcher, now: datetime) -> dict[str, Any]:
    from investment_dashboard.db import ledger_session_scope  # noqa: PLC0415

    t0 = datetime.now(UTC)
    with ledger_session_scope() as session:
        wanted = targets(session)
        store = _load(session)
    live = [t for t in wanted if t.skipped is None]

    def one(target: Target) -> tuple[dict[str, Any], dict[str, tuple[datetime, Any, str]]]:
        try:
            raw = fetch(target.fetch_symbol)
        except Exception as exc:  # a probe reports, it never raises
            raw = yfinance_probe.RawProbe(errors=[f"probe: {type(exc).__name__}"])
        return summarize(target, raw, now=now), _sightings(raw)

    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        done = list(pool.map(one, live))
    results = {t.symbol: d for t, d in zip(live, done, strict=True)}
    symbols: list[dict[str, Any]] = []
    matrix: dict[str, Any] = dict(store.get("matrix") or {})
    for target in wanted:
        if target.skipped is not None:
            symbols.append(
                {
                    "symbol": target.symbol,
                    "source": target.source,
                    "skipped": target.skipped,
                    "error": None,
                    "bar_counts": dict.fromkeys(eh.PHASES, 0),
                    "newest_bar": None,
                    "fast_price": None,
                    "info": {},
                    "quote_type": None,
                    "newest_daily": None,
                    "daily_after_today": None,
                }
            )
            continue
        summary, seen = results[target.symbol]
        symbols.append(summary)
        matrix[target.symbol] = eh.merge_seen(
            matrix.get(target.symbol), seen, now=now, keep_days=KEEP_DAYS
        )
    cutoff_keys = {t.symbol for t in wanted}
    # Symbols no longer probed keep their record until it ages out (8 days), then go.
    matrix = {
        s: m
        for s, m in (
            (s, eh.merge_seen(m, {}, now=now, keep_days=KEEP_DAYS)) for s, m in matrix.items()
        )
        if m or s in cutoff_keys
    }
    duration_ms = int((datetime.now(UTC) - t0).total_seconds() * 1000)
    errors = sum(1 for s in symbols if s["error"])
    run = {
        "at": now.isoformat(),
        "phase": session_at(now).phase.value,
        "trigger": trigger,
        "duration_ms": duration_ms,
        "symbols": symbols,
    }
    _save({"latest": run, "matrix": matrix})
    activity("market_data").info(
        "extended-hours probe (%s): %d symbols probed, %d skipped, %d with errors, phase=%s, ms=%d",
        trigger,
        len(live),
        len(wanted) - len(live),
        errors,
        run["phase"],
        duration_ms,
    )
    activity("market_data").info("%s", verdict_line(run["phase"], live, results, now=now))
    return run


#: A sighting counts as "fresh" for the verdict when it is at most this old.
FRESH_FOR = timedelta(minutes=30)


def verdict_line(
    phase: str,
    live: list[Target],
    results: dict[str, tuple[dict[str, Any], dict[str, tuple[datetime, Any, str]]]],
    *,
    now: datetime,
) -> str:
    """The run's findings in one log line, so they can be read from the server log.

    The Health tab shows the full matrix, but it lives in the config store; the log
    line is what someone with only log access sees. Per symbol: the newest price
    seen in the current phase within ``FRESH_FOR`` ("SPY 683.40@02:15 bar"), else "-".
    """
    parts: list[str] = []
    fresh = 0
    for target in live:
        summary, seen = results[target.symbol]
        hit = seen.get(phase)
        if hit is not None and now - hit[0] <= FRESH_FOR:
            fresh += 1
            at = hit[0].astimezone(MARKET_TZ).strftime("%H:%M")
            parts.append(f"{target.symbol} {hit[1]}@{at} {hit[2]}")
        else:
            parts.append(f"{target.symbol} -" + (" (error)" if summary["error"] else ""))
    ahead = sum(1 for t in live if results[t.symbol][0]["daily_after_today"])
    return (
        f"extended-hours verdict: phase={phase}, {fresh}/{len(live)} symbols with a price "
        f"in the last {int(FRESH_FOR.total_seconds() // 60)} min, daily rows dated after "
        f"today: {ahead} | " + ", ".join(parts)
    )


# -- read side ----------------------------------------------------------------------


def view(session: Any, *, now: datetime | None = None) -> dict[str, Any]:
    """The latest run plus the per-symbol x per-phase matrix, for the Health tab."""
    from investment_dashboard.services import settings_service  # noqa: PLC0415

    at = now or _now()
    store = _load(session)
    latest = store.get("latest")
    matrix = store.get("matrix") or {}
    rows: list[dict[str, Any]] = []
    summary = {p: {"seen": 0, "probed": 0} for p in eh.PHASES}
    for sym in (latest or {}).get("symbols", []):
        seen = matrix.get(sym["symbol"]) or {}
        cells = {
            p: {
                "seen": p in seen,
                "last_time": seen[p]["time"] if p in seen else None,
                "price": seen[p]["price"] if p in seen else None,
                "source": seen[p]["source"] if p in seen else None,
                "bars_latest": sym["bar_counts"].get(p, 0),
            }
            for p in eh.PHASES
        }
        if sym["skipped"] is None:
            for p in eh.PHASES:
                summary[p]["probed"] += 1
                summary[p]["seen"] += int(cells[p]["seen"])
        rows.append({**sym, "cells": cells})
    return {
        "enabled": bool(settings_service.get_or(SETTING_ENABLED, True, session)),
        "interval_minutes": int(settings_service.get_or(SETTING_MINUTES, DEFAULT_MINUTES, session)),
        "running": bool(_state["running"]),
        "current_phase": session_at(at).phase.value,
        "phases": list(eh.PHASES),
        "last_run_at": (latest or {}).get("at"),
        "last_run_phase": (latest or {}).get("phase"),
        "last_run_trigger": (latest or {}).get("trigger"),
        "last_run_ms": (latest or {}).get("duration_ms"),
        "keep_days": KEEP_DAYS,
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


async def run_loop(*, poll_seconds: float = 60.0) -> None:
    """Background task: run the probe when due. Never raises."""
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
                if is_due(now, interval_minutes=interval, last=_state["last_started"]):
                    await asyncio.to_thread(run_once, trigger="schedule")
        except asyncio.CancelledError:
            raise
        except Exception:
            log.warning("extended-hours probe loop failed", exc_info=True)
        await asyncio.sleep(poll_seconds)


def reset_for_tests() -> None:
    _state["running"] = False
    _state["last_started"] = None
