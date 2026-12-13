"""Orchestration for the desktop Tiingo fallback — glue, still I/O-light.

This ties the three pieces together for one refresh cycle: the pure gates
(:mod:`tiingo_fallback`), the persisted budget/canary/stale state
(:mod:`tiingo_state_repo`) and an injected ``fetch_closes`` (the Tiingo adapter
in production, a fake in tests). It decides which still-stale symbols are worth a
Tiingo call, spends the budget, runs the NAV two-tier (peer/canary with promote),
and returns the merged closes plus whether a provider switch happened (so the
caller can fire the loud desktop popup).

Keeping the network behind a callable means every branch — market gating, NAV
peer-confirmation, canary-then-promote, budget exhaustion — is unit-testable with
no HTTP and no clock.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal

from investment_dashboard.repositories import tiingo_state_repo as state_repo
from investment_dashboard.repositories.tiingo_state_repo import TiingoDesktopState
from investment_dashboard.services.tiingo_fallback import (
    MarketSymbolState,
    NavAction,
    decide_nav,
    market_symbol_eligible,
    next_retry_delay,
    now_eastern,
    select_within_budget,
)

log = logging.getLogger(__name__)

#: Injected close-fetcher: maps symbols to ``{date: close}`` (Tiingo daily).
FetchCloses = Callable[[Sequence[str]], Mapping[str, Mapping[date, Decimal]]]


@dataclass(frozen=True)
class FallbackCandidate:
    """A due instrument that is still stale/missing after the primary refresh."""

    symbol: str
    is_nav: bool
    held_date: date | None


@dataclass
class FallbackOutcome:
    """Result of one fallback cycle, ready for the caller to merge + persist."""

    closes: dict[str, dict[date, Decimal]] = field(default_factory=dict)
    used_symbols: list[str] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)
    #: Every symbol Tiingo was actually asked for this cycle (data or not), so the
    #: missing-close log can tell "Tiingo empty" from "Tiingo not tried".
    asked: list[str] = field(default_factory=list)
    #: Why the NAV path waited instead of calling Tiingo (``None``: it did not wait).
    nav_wait: str | None = None

    @property
    def switched(self) -> bool:
        """Whether any usable Tiingo data was merged (drives the loud popup)."""
        return bool(self.used_symbols)


def _latest(closes: Mapping[date, Decimal]) -> date | None:
    return max(closes) if closes else None


def _merge(outcome: FallbackOutcome, fetched: Mapping[str, Mapping[date, Decimal]]) -> list[str]:
    """Fold non-empty fetched closes into the outcome; return symbols used."""
    used: list[str] = []
    for sym, closes in fetched.items():
        if closes:
            outcome.closes[sym] = dict(closes)
            outcome.used_symbols.append(sym)
            used.append(sym)
    return used


def _call(
    state: TiingoDesktopState,
    keys: Sequence[str],
    now_utc: datetime,
    fetch_closes: FetchCloses,
    *,
    probe: bool = False,
) -> Mapping[str, Mapping[date, Decimal]]:
    """Call Tiingo once for ``keys``, charging the budget whatever the outcome.

    A failed call (timeout, 5xx, any exception) still spends the budget and
    advances each key's retry backoff (``next_retry_delay``); the exception is
    re-raised for the caller to persist. A success spends and resets the backoff.
    ``probe=True`` also stamps the canary (count + time) before re-raising.
    """
    try:
        fetched = fetch_closes(keys)
    except Exception:
        if probe:
            state_repo.record_canary(state, now_utc)
        else:
            state_repo.record_spend(state, len(keys))
        for key in keys:
            failures = state_repo.record_fetch_failure(state, key, now_utc)
            log.warning(
                "Tiingo call failed for %s (failure %d); next retry in %s",
                key,
                failures,
                next_retry_delay(failures),
            )
        raise
    if probe:
        state_repo.record_canary(state, now_utc)
    else:
        state_repo.record_spend(state, len(keys))
    for key in keys:
        state_repo.record_fetch_success(state, key)
    return fetched


def _run_market(
    market: Sequence[FallbackCandidate],
    *,
    expected_market_date: date,
    primary_failed_symbols: set[str],
    previously_stale: Mapping[str, datetime],
    state: TiingoDesktopState,
    now_utc: datetime,
    fetch_closes: FetchCloses,
    outcome: FallbackOutcome,
    manual: bool = False,
) -> None:
    eligible: list[str] = []
    for cand in market:
        stale_since = previously_stale.get(cand.symbol) or state.stale_since.get(cand.symbol)
        gate_state = MarketSymbolState(
            symbol=cand.symbol,
            held_date=cand.held_date,
            expected_date=expected_market_date,
            primary_failed=cand.symbol in primary_failed_symbols,
            stale_since=stale_since,
            # A *confirmed* repeat failure means it was already stale in a prior
            # cycle (not just this one) and is still failing now.
            repeat_failure_confirmed=cand.symbol in previously_stale,
            last_attempt_at=state.last_market_attempt_at.get(cand.symbol),
        )
        if market_symbol_eligible(gate_state, now_utc=now_utc, manual=manual) and (
            manual or not state_repo.in_backoff(state, cand.symbol, now_utc)
        ):
            eligible.append(cand.symbol)

    selected = select_within_budget(eligible, state.budget())
    if not selected:
        return
    # Stamp the attempt *before* calling out, so a failed/raised call still
    # starts the cooldown (see ``record_market_attempt``).
    for sym in selected:
        state_repo.record_market_attempt(state, sym, now_utc)
    outcome.asked.extend(selected)
    fetched = _call(state, selected, now_utc, fetch_closes)
    for sym in _merge(outcome, fetched):
        state_repo.clear_stale(state, sym)
    outcome.reasons.append(f"market fallback: {', '.join(selected)}")


def _run_nav(
    nav: Sequence[FallbackCandidate],
    *,
    expected_nav_date: date,
    peer_published: bool,
    peer_published_at: datetime | None,
    canary_pick: str | None,
    state: TiingoDesktopState,
    now_utc: datetime,
    fetch_closes: FetchCloses,
    outcome: FallbackOutcome,
    manual: bool = False,
) -> None:
    missing = [c.symbol for c in nav if c.held_date is None or c.held_date < expected_nav_date]
    decision = decide_nav(
        missing_funds=missing,
        peer_published=peer_published,
        peer_published_at=peer_published_at,
        canary_pick=canary_pick,
        earliest_habit=state.earliest_habit,
        last_canary_at=state.last_canary_at,
        canary_count_today=state.canary_count_today,
        now_utc=now_utc,
        budget=state.budget(),
        manual=manual,
    )
    if decision.action is NavAction.WAIT:
        outcome.nav_wait = decision.reason
        outcome.reasons.append(f"NAV wait: {decision.reason}")
        return

    if decision.action is NavAction.FETCH_LAGGARDS:
        laggards = [
            s for s in decision.symbols if manual or not state_repo.in_backoff(state, s, now_utc)
        ]
        if not laggards:
            outcome.nav_wait = "within failure backoff"
            outcome.reasons.append("NAV wait: within failure backoff")
            return
        outcome.asked.extend(laggards)
        fetched = _call(state, laggards, now_utc, fetch_closes)
        for sym in _merge(outcome, fetched):
            state_repo.clear_stale(state, sym)
        outcome.reasons.append(f"NAV laggards: {', '.join(laggards)}")
        return

    # CANARY: probe one fund; on a fresh NAV, promote to the remaining laggards.
    canary = decision.symbols[0]
    if not manual and state_repo.in_backoff(state, canary, now_utc):
        outcome.nav_wait = f"canary {canary} within failure backoff"
        outcome.reasons.append(f"NAV wait: canary {canary} within failure backoff")
        return
    outcome.asked.append(canary)
    fetched = _call(state, (canary,), now_utc, fetch_closes, probe=True)
    canary_fresh = _latest(fetched.get(canary, {})) == expected_nav_date
    if not canary_fresh:
        outcome.reasons.append(f"canary {canary}: NAV not yet published")
        return
    state_repo.note_publish_habit_for(state, canary, now_eastern(now_utc).time())
    for sym in _merge(outcome, {canary: fetched.get(canary, {})}):
        state_repo.clear_stale(state, sym)
    rest = select_within_budget(
        [
            s
            for s in missing
            if s != canary and (manual or not state_repo.in_backoff(state, s, now_utc))
        ],
        state.budget(),
    )
    if rest:
        outcome.asked.extend(rest)
        more = _call(state, rest, now_utc, fetch_closes)
        for sym in _merge(outcome, more):
            state_repo.clear_stale(state, sym)
    outcome.reasons.append(f"canary {canary} fresh; promoted: {', '.join(rest) or 'none'}")


def run_desktop_fallback(
    *,
    candidates: Sequence[FallbackCandidate],
    expected_market_date: date,
    expected_nav_date: date,
    primary_failed_symbols: set[str],
    peer_published: bool,
    peer_published_at: datetime | None,
    canary_pick: str | None,
    state: TiingoDesktopState,
    now_utc: datetime,
    fetch_closes: FetchCloses,
    manual: bool = False,
) -> FallbackOutcome:
    """Run one desktop fallback cycle and mutate ``state`` (caller persists it).

    ``candidates`` are the due instruments still stale after the yfinance merge.
    ``primary_failed_symbols`` are those yfinance errored/returned empty for this
    cycle; ``peer_published``/``peer_published_at`` describe whether a fresh
    ``expected_nav_date`` NAV arrived for some *other* fund via the primary;
    ``canary_pick`` is the single fund to probe when there's no peer evidence.
    ``manual=True`` is a user-initiated refresh that bypasses the *timing* gates
    only (grace/confirmed-repeat for market, first-probe/cooldown for NAV) while
    keeping the worth-it and budget gates.

    Returns a :class:`FallbackOutcome`; ``state`` carries the updated budget,
    canary and stale-since stamps to persist via ``tiingo_state_repo.save``.
    """
    outcome = FallbackOutcome()
    if not candidates:
        return outcome

    previously_stale = dict(state.stale_since)
    for cand in candidates:
        state_repo.mark_stale(state, cand.symbol, now_utc)

    market = [c for c in candidates if not c.is_nav]
    nav = [c for c in candidates if c.is_nav]

    _run_market(
        market,
        expected_market_date=expected_market_date,
        primary_failed_symbols=primary_failed_symbols,
        previously_stale=previously_stale,
        state=state,
        now_utc=now_utc,
        fetch_closes=fetch_closes,
        outcome=outcome,
        manual=manual,
    )
    _run_nav(
        nav,
        expected_nav_date=expected_nav_date,
        peer_published=peer_published,
        peer_published_at=peer_published_at,
        canary_pick=canary_pick,
        state=state,
        now_utc=now_utc,
        fetch_closes=fetch_closes,
        outcome=outcome,
        manual=manual,
    )
    return outcome
