"""Pure helpers for the extended-hours data probe (7.5.0): which session phase a bar is in.

The probe asks Yahoo for 5-minute bars with ``prepost=True`` and needs to say, per
bar, whether it was struck in the pre-market, the regular session, the late session,
the break, the night session or while the market was dark. This module only
classifies instants and merges "last seen" records; it does no I/O and feeds no
portfolio maths (extended prices are labels, never a price source).
"""

from __future__ import annotations

from bisect import bisect_right
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from investment_dashboard.domain.market_hours import SessionPhase, phase_spans

#: The phases the probe reports, in display order. ``holiday`` and ``closed`` (a dark
#: weekday before the night sessions existed) are folded into ``weekend``: "the market
#: was dark".
PHASES: tuple[str, ...] = ("pre", "regular", "post", "break", "overnight", "weekend")

_FOLD: dict[SessionPhase, str] = {
    SessionPhase.PRE: "pre",
    SessionPhase.REGULAR: "regular",
    SessionPhase.POST: "post",
    SessionPhase.BREAK: "break",
    SessionPhase.OVERNIGHT: "overnight",
    SessionPhase.WEEKEND: "weekend",
    SessionPhase.HOLIDAY: "weekend",
    SessionPhase.CLOSED: "weekend",
}


def phase_key(phase: SessionPhase) -> str:
    """The probe phase name for a session phase."""
    return _FOLD[phase]


def _aware(at: datetime) -> datetime:
    return at.replace(tzinfo=UTC) if at.tzinfo is None else at.astimezone(UTC)


def classify_times(times: Sequence[datetime]) -> list[str]:
    """The probe phase of each instant, in input order (exactly one phase per instant)."""
    if not times:
        return []
    aware = [_aware(t) for t in times]
    spans = phase_spans(min(aware), max(aware) + timedelta(seconds=1))
    starts = [s for _p, s, _e in spans]
    out: list[str] = []
    for t in aware:
        i = bisect_right(starts, t) - 1
        out.append(phase_key(spans[i][0]))
    return out


@dataclass(frozen=True)
class Bar:
    """One 5-minute bar: its start time (UTC) and close."""

    time: datetime
    close: Decimal


@dataclass(frozen=True)
class PhaseBars:
    """Bars seen in one phase: how many, and the newest one."""

    count: int
    last_time: datetime | None
    last_close: Decimal | None


def bars_by_phase(bars: Sequence[Bar]) -> dict[str, PhaseBars]:
    """Count the bars per probe phase and keep each phase's newest bar (all phases listed)."""
    phases = classify_times([b.time for b in bars])
    counts = dict.fromkeys(PHASES, 0)
    newest: dict[str, Bar] = {}
    for bar, phase in zip(bars, phases, strict=True):
        counts[phase] += 1
        best = newest.get(phase)
        if best is None or _aware(bar.time) > _aware(best.time):
            newest[phase] = bar
    return {
        p: PhaseBars(
            count=counts[p],
            last_time=_aware(newest[p].time) if p in newest else None,
            last_close=newest[p].close if p in newest else None,
        )
        for p in PHASES
    }


def merge_seen(
    previous: Mapping[str, Mapping[str, str]] | None,
    seen: Mapping[str, tuple[datetime, Decimal, str]],
    *,
    now: datetime,
    keep_days: int,
) -> dict[str, dict[str, str]]:
    """Fold one run into a symbol's per-phase "last seen" record, dropping stale entries.

    ``seen`` maps a phase to ``(time, price, source)``; ``previous`` and the result map a
    phase to ``{"time": iso, "price": str, "source": str}``. A newer sighting replaces an
    older one; anything last seen more than ``keep_days`` before ``now`` is forgotten.
    """
    cutoff = _aware(now) - timedelta(days=keep_days)
    merged: dict[str, dict[str, str]] = {}
    for phase, entry in (previous or {}).items():
        if phase not in PHASES:
            continue
        try:
            when = _aware(datetime.fromisoformat(entry["time"]))
        except (KeyError, ValueError):
            continue
        if when >= cutoff:
            merged[phase] = dict(entry)
    for phase, (when, price, source) in seen.items():
        if phase not in PHASES or _aware(when) < cutoff:
            continue
        old = merged.get(phase)
        if old is None or _aware(datetime.fromisoformat(old["time"])) <= _aware(when):
            merged[phase] = {
                "time": _aware(when).isoformat(),
                "price": format(price, "f"),
                "source": source,
            }
    return merged
