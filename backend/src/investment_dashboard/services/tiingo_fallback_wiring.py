"""DB-facing glue that runs the desktop Tiingo fallback inside a refresh cycle.

:mod:`tiingo_fallback_runner` is the I/O-light orchestrator; this module supplies
the database plumbing around it: it derives the expected settled session, works
out which due instruments are still behind after the yfinance merge, detects
peer-published NAVs, loads/saves the persisted budget state, binds the Tiingo
adapter (with the resolved token) into the runner's injected fetcher, writes the
recovered closes back through the cache tier, and records the provider switch.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping, Sequence
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy.orm import Session

from investment_dashboard.adapters import tiingo_client
from investment_dashboard.adapters._retry import RateLimitedError
from investment_dashboard.domain.instruments import NAV_ASSET_CLASSES, fetch_symbol
from investment_dashboard.domain.market_hours import guard_daily_closes, is_us_market_holiday
from investment_dashboard.repositories import (
    instrument_overrides_repo,
    price_cache_repo,
    prices_repo,
)
from investment_dashboard.repositories import tiingo_state_repo as state_repo
from investment_dashboard.services import fetch_report, provider_status, pull_log
from investment_dashboard.services.tiingo_fallback import (
    choose_canary,
    now_eastern,
)
from investment_dashboard.services.tiingo_fallback_runner import (
    FallbackCandidate,
    FallbackOutcome,
    run_desktop_fallback,
)

if TYPE_CHECKING:
    from investment_dashboard.models import Instrument

log = logging.getLogger(__name__)

#: Asset classes priced off a once-a-day NAV rather than a live market quote.
_NAV_ASSET_CLASSES = NAV_ASSET_CLASSES
#: Exchange close (Eastern) after which the day's session has settled.
_CLOSE_ET = time(16, 0)
#: How far back to ask Tiingo's daily endpoint so the expected session is covered
#: even across a long weekend/holiday gap.
_FETCH_LOOKBACK_DAYS = 7
#: Don't write closes older than this before the expected session (cache hygiene).
_WRITE_LOOKBACK_DAYS = 14

#: Injected Tiingo daily fetcher (the adapter in production, a fake in tests).
TiingoFetchCloses = Callable[..., dict[str, dict[date, Decimal]]]


def _is_trading_day(day: date) -> bool:
    return day.weekday() < 5 and not is_us_market_holiday(day)


def expected_session_date(now_utc: datetime) -> date:
    """The most recent *settled* US session as of ``now_utc`` (holiday-aware).

    Today counts only once its 16:00 ET close has passed; otherwise we roll back
    to the previous trading day, skipping weekends and NYSE holidays. This is the
    date a fully up-to-date close/NAV should carry, so "held older than this"
    means genuinely behind.
    """
    et = now_eastern(now_utc)
    day = et.date()
    if _is_trading_day(day) and et.time() >= _CLOSE_ET:
        return day
    cursor = day - timedelta(days=1)
    while not _is_trading_day(cursor):
        cursor -= timedelta(days=1)
    return cursor


def pick_canary(
    missing_funds: Sequence[str],
    *,
    publish_habits: Mapping[str, Sequence[time]] | None = None,
    holding_values: Mapping[str, Decimal] | None = None,
) -> str | None:
    """Choose the single fund to probe when there's no peer NAV evidence.

    Delegates to the pure :func:`tiingo_fallback.choose_canary`: prefer the fund
    with the earliest + most consistent learned publish habit (most likely
    already out, so the best probe), and fall back to the **largest holding** on
    a cold start or to break ties. The runner promotes to the full missing set
    the moment the canary confirms a fresh NAV, so any held fund is valid.
    """
    return choose_canary(
        missing_funds,
        holding_values=holding_values,
        publish_habits=publish_habits,
    )


def _nav_holding_values(session: Session, symbols: Sequence[str]) -> dict[str, Decimal]:
    """Current native market value per NAV symbol (summed across accounts).

    Used only to size the canary; a missing/zero price simply yields 0, which
    sorts last — acceptable for a tiebreak/cold-start heuristic. Imported lazily
    to keep the module import graph acyclic (mirrors the rest of the wiring).
    """
    if not symbols:
        return {}
    from investment_dashboard.services.positions_service import (  # noqa: PLC0415
        compute_positions,
    )

    wanted = set(symbols)
    totals: dict[str, Decimal] = {}
    for pos in compute_positions(session):
        sym = pos.instrument.symbol
        if sym in wanted:
            totals[sym] = totals.get(sym, Decimal(0)) + pos.current_value_native
    return totals


def _provider_symbols(session: Session, due: Sequence[Instrument]) -> dict[str, str]:
    """``{ledger symbol: provider symbol}`` for due instruments with a mapping."""
    try:
        mapped = instrument_overrides_repo.provider_symbol_map(session)
    except Exception:  # pragma: no cover - defensive: an unreadable map = no mapping
        log.debug("provider symbol map unreadable", exc_info=True)
        return {}
    out: dict[str, str] = {}
    for instr in due:
        provider = fetch_symbol(instr.symbol, mapped.get(instr.id))
        if provider != instr.symbol:
            out[instr.symbol] = provider
    return out


def _mapped_fetch(
    fetch_impl: TiingoFetchCloses,
    to_provider: Mapping[str, str],
    start: date,
    end: date,
    token: str,
) -> Callable[[Sequence[str]], dict[str, dict[date, Decimal]]]:
    """Tiingo is asked for the provider ticker (Instruments → provider symbol)
    when one is mapped; results come back keyed by the ledger symbol."""
    to_ledger = {v: k for k, v in to_provider.items()}

    def _fetch(symbols: Sequence[str]) -> dict[str, dict[date, Decimal]]:
        sent = [to_provider.get(s, s) for s in symbols]
        got = fetch_impl(sent, start, end, token=token)
        return {to_ledger.get(k, k): v for k, v in got.items()}

    return _fetch


def _build_candidates(
    due: Sequence[Instrument],
    held_dates: Mapping[int, date],
    expected: date,
) -> list[FallbackCandidate]:
    candidates: list[FallbackCandidate] = []
    for instr in due:
        held = held_dates.get(instr.id)
        if held is not None and held >= expected:
            continue  # already up to date after the primary merge
        candidates.append(
            FallbackCandidate(
                symbol=instr.symbol,
                is_nav=instr.asset_class in _NAV_ASSET_CLASSES,
                held_date=held,
            )
        )
    return candidates


def _peer_published(
    due: Sequence[Instrument],
    held_dates: Mapping[int, date],
    expected: date,
) -> bool:
    """Whether the primary delivered a fresh ``expected`` NAV for *some* fund."""
    return any(
        instr.asset_class in _NAV_ASSET_CLASSES and held_dates.get(instr.id) == expected
        for instr in due
    )


def _save_state_best_effort(state: state_repo.TiingoDesktopState) -> None:
    """Persist the budget/stamp blob without letting a lock abort the whole refresh.

    Opens its **own** short-lived ledger session rather than reusing the
    caller's long-lived pull session (the scheduler's tick holds a ledger
    session open alongside a sibling ``cache`` session, on the same physical
    SQLite file, for the whole refresh cycle — see
    ``services/auto_refresh.tick_refresh``). A dedicated session that opens,
    writes one row and commits immediately can neither be blocked by a
    long-running step elsewhere in the cycle (the Tiingo HTTP call can take
    tens of seconds) nor, symmetrically, hold a lock open that would block one.

    It can still lose a race to a genuinely concurrent writer and fail with
    ``OperationalError: database is locked`` — that used to propagate out of
    this call, get caught by the caller's broad ``except Exception``
    (``prices_service._maybe_run_tiingo_fallback``) and be logged, but
    *without* a rollback, leaving the (then shared) session in SQLAlchemy's
    "pending rollback" state. The next operation against that same session
    then blew up too: in production, the scheduler's own ambient
    ``session.commit()`` when its ``with ledger_session_scope()`` block
    exited, surfacing as a top-level ``PendingRollbackError`` that aborted the
    *entire* refresh (zero prices written) — see the Nov 2026 "Scheduled live
    refresh: PendingRollbackError" incident. Using a throwaway session here
    means a failed save can never poison anything else; ``ledger_session_scope``
    rolls *it* back on the way out regardless.

    A failed save here is harmless on its own: the counters self-heal on the
    next successful load via :meth:`TiingoDesktopState.normalize`. So: catch
    the failure, log it, and let the refresh continue.
    """
    from investment_dashboard.db import ledger_session_scope  # noqa: PLC0415

    try:
        with ledger_session_scope() as session:
            state_repo.save(session, state)
    except Exception:
        log.warning(
            "Tiingo quota-state save failed (likely a transient DB lock); "
            "continuing — budget counters self-heal next load",
            exc_info=True,
        )


def _note_failure(state: state_repo.TiingoDesktopState, exc: Exception, now_utc: datetime) -> None:
    """Persist the state after a failed fallback call (a 429 also exhausts the hour)."""
    if isinstance(exc, RateLimitedError):
        state_repo.exhaust_hour(state, now_utc)
    _save_state_best_effort(state)


def apply_desktop_fallback(  # noqa: PLR0915 - one narrated fallback round
    session: Session,
    cache: Session,
    *,
    due: Sequence[Instrument],
    now_utc: datetime,
    today: date,
    primary_closes: Mapping[str, Mapping[date, Decimal]],
    token: str,
    fetch_closes_impl: TiingoFetchCloses | None = None,
    manual: bool = False,
) -> tuple[dict[str, int], FallbackOutcome]:
    """Run the fallback for one refresh cycle; write recovered closes + stamps.

    ``primary_closes`` is what yfinance returned this cycle (``{}`` on a hard
    failure). ``manual=True`` is a user-initiated "Refresh via Tiingo now": it
    bypasses the timing gates only (worth-it + budget still enforced). Returns
    ``({symbol: rows_written}, outcome)``; ``outcome.switched`` tells the caller a
    provider switch happened (drives the loud popup).
    """
    fetch_impl = fetch_closes_impl or tiingo_client.fetch_closes
    expected = expected_session_date(now_utc)
    by_symbol = {instr.symbol: instr for instr in due}
    held_dates = prices_repo.latest_price_dates(cache, [instr.id for instr in due])

    candidates = _build_candidates(due, held_dates, expected)
    outcome = FallbackOutcome()
    if not candidates:
        return {}, outcome

    primary_failed = {instr.symbol for instr in due if not primary_closes.get(instr.symbol)}
    nav_missing = [c.symbol for c in candidates if c.is_nav]

    state = state_repo.load(session, now_utc)
    peer_published = _peer_published(due, held_dates, expected)
    peer_at = state_repo.note_peer_nav(state, now_utc) if peer_published else None

    # Only price the canary candidates (the missing NAV funds) when we might
    # actually need a probe — i.e. no peer evidence and funds are missing.
    holding_values = (
        _nav_holding_values(session, nav_missing) if nav_missing and not peer_published else {}
    )
    canary_pick = pick_canary(
        nav_missing,
        publish_habits=state.publish_habits,
        holding_values=holding_values,
    )

    from investment_dashboard.services import settings_service  # noqa: PLC0415

    fetch_days = settings_service.get_or("tiingo.fetch_lookback_days", _FETCH_LOOKBACK_DAYS)
    write_days = settings_service.get_or("tiingo.write_lookback_days", _WRITE_LOOKBACK_DAYS)
    fetch_start = expected - timedelta(days=int(fetch_days))
    fetch_end = today + timedelta(days=1)

    _fetch = _mapped_fetch(
        fetch_impl, _provider_symbols(session, due), fetch_start, fetch_end, token
    )

    try:
        outcome = run_desktop_fallback(
            candidates=candidates,
            expected_market_date=expected,
            expected_nav_date=expected,
            primary_failed_symbols=primary_failed,
            peer_published=peer_published,
            peer_published_at=peer_at,
            canary_pick=canary_pick,
            state=state,
            now_utc=now_utc,
            fetch_closes=_fetch,
            manual=manual,
        )
    except Exception as exc:
        # Tiingo answered HTTP 429: the account's hourly allowance is spent (no
        # matter what our own counter said). Pin the hourly bucket to its cap so no
        # further call fires until the next :00 reset and Settings can show the budget
        # as maxed/rate-limited. Any other failure (timeout, 5xx) still counts as an
        # attempt: the runner stamped the cooldown before calling out, but only a
        # saved state keeps it (otherwise an outage was retried on every cycle).
        _note_failure(state, exc, now_utc)
        raise

    write_cutoff = expected - timedelta(days=int(write_days))
    result: dict[str, int] = {}
    for symbol in outcome.used_symbols:
        instr = by_symbol.get(symbol)
        if instr is None:
            continue
        filtered = {d: c for d, c in outcome.closes[symbol].items() if d >= write_cutoff}
        # 23/5: a US market bar dated after the settled session is never a close (a NAV
        # fund keeps its after-close publish; other currencies follow their own clock).
        if (
            instr.asset_class not in NAV_ASSET_CLASSES
            and (instr.native_currency or "").upper() == "USD"
        ):
            filtered = guard_daily_closes(filtered, now=now_utc)
        result[symbol] = prices_repo.upsert_closes(cache, instr.id, filtered, source="tiingo")
        price_cache_repo.upsert_last_refreshed_at(cache, instr.id, now_utc)

    # Commit the recovered closes before anything else writes. On the server every
    # tier is one SQLite file, so these uncommitted rows held its single writer lock
    # and the quota save below (its own session) -- and the late-close snapshot
    # rebuild after it -- waited out busy_timeout and failed with "database is
    # locked" whenever Tiingo actually covered a symbol (Nov 2026 Recent problems).
    cache.commit()
    _save_state_best_effort(state)

    round_ = pull_log.current()
    if outcome.switched:
        joined = ", ".join(outcome.used_symbols)
        provider_status.record(
            "tiingo",
            "ok",
            f"Tiingo refresh covered: {joined}"
            if manual
            else f"yfinance gap covered via Tiingo: {joined}",
        )
        fetch_report.record("tiingo", outcome.used_symbols)
        # Loud desktop surface: a warning-level runtime notice pops a toast so the
        # user knows the primary feed failed and Tiingo stepped in (deduped, so a
        # repeatedly-failing tick won't spam). For a *manual* refresh the caller
        # owns the result UX (it knows the user just clicked the button), so skip
        # the automatic "yfinance couldn't deliver" toast here.
        if not manual:
            _announce_cover(outcome.used_symbols, by_symbol, joined)
        if round_ is not None:
            round_.fallback("tiingo", result, outcome.reasons)
            round_.budget(
                "tiingo",
                hour_remaining=max(0, state.hourly_cap - state.hour_used),
                hourly_cap=state.hourly_cap,
                day_remaining=max(0, state.daily_cap - state.day_used),
                daily_cap=state.daily_cap,
            )
        else:
            log.info("Tiingo fallback recovered %s", joined)
    elif round_ is not None and outcome.reasons:
        # No usable data, but the fallback still *did* something worth recording
        # (waited for a peer NAV, probed a canary, found the budget spent, …).
        round_.note("tiingo fallback: " + "; ".join(outcome.reasons))

    return result, outcome


def _announce_cover(used: Sequence[str], by_symbol: Mapping[str, Instrument], joined: str) -> None:
    """Pop the notice only when a stock/ETF needed rescuing.

    A fund NAV that yfinance hasn't posted yet (it lags hours after the close) is
    the fallback's routine job, not a feed failure, so it must not land in Recent
    problems. Settings' provider status still lists every cover.
    """
    if all(
        (i := by_symbol.get(s)) is not None and i.asset_class in _NAV_ASSET_CLASSES for s in used
    ):
        log.info("Tiingo covered late fund NAVs: %s", joined)
    else:
        provider_status_runtime_warning(joined)


def provider_status_runtime_warning(symbols: str) -> None:
    """Raise the loud desktop notice that yfinance fell back to Tiingo."""
    from investment_dashboard.services import runtime_status  # noqa: PLC0415

    runtime_status.record_warning(
        "Price provider fallback",
        f"yfinance couldn't deliver fresh data, so Tiingo covered: {symbols}.",
    )
