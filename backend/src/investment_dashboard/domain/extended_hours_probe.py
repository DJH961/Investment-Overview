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
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from itertools import pairwise
from typing import Any

from investment_dashboard.domain.market_hours import MARKET_TZ, SessionPhase, phase_spans

#: The phases the probe reports, in display order. ``holiday`` and ``closed`` (a dark
#: weekday before the night sessions existed) are folded into ``weekend``: "the market
#: was dark".
PHASES: tuple[str, ...] = ("pre", "regular", "post", "break", "overnight", "weekend")

#: Where a sighting came from (7.5.1): Yahoo 5-minute bars, Yahoo's v7 quote asked with
#: ``overnightPrice=true``, Tiingo's consolidated real-time feed. Kept apart in the
#: stored matrix so the owner can see which source delivered in which phase.
PROVIDERS: tuple[str, ...] = ("yahoo_bars", "yahoo_quote", "tiingo")
#: Plain label per provider (the ``source`` text of a sighting and in the log line).
PROVIDER_LABEL: dict[str, str] = {
    "yahoo_bars": "yahoo bars",
    "yahoo_quote": "yahoo quote",
    "tiingo": "tiingo",
}
#: Phases outside the regular session in which the market can trade.
EXTENDED_PHASES: frozenset[str] = frozenset({"pre", "post", "break", "overnight"})
_LEGACY_SOURCE = {"bar": "yahoo_bars", "quote": "yahoo_quote"}


def split_by_provider(
    record: Mapping[str, Any] | None,
) -> dict[str, dict[str, dict[str, str]]]:
    """A symbol's stored record as ``{provider: {phase: seen}}``.

    7.5.0 stored ``{phase: {"time", "price", "source": "bar" | "quote"}}``; those
    entries are filed under ``yahoo_bars`` / ``yahoo_quote`` so the history survives
    the upgrade. Unknown keys are dropped.
    """
    out: dict[str, dict[str, dict[str, str]]] = {}
    for key, value in (record or {}).items():
        if not isinstance(value, Mapping):
            continue
        if key in PROVIDERS:
            out[key] = {
                p: dict(e) for p, e in value.items() if p in PHASES and isinstance(e, Mapping)
            }
        elif key in PHASES:
            provider = _LEGACY_SOURCE.get(str(value.get("source")), "yahoo_bars")
            out.setdefault(provider, {})[key] = {
                **dict(value),
                "source": PROVIDER_LABEL[provider],
            }
    return out


def count_bars(times: Sequence[datetime]) -> dict[str, int]:
    """How many instants fall in each probe phase (all phases listed)."""
    counts = dict.fromkeys(PHASES, 0)
    for phase in classify_times(times):
        counts[phase] += 1
    return counts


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


# -- the self-recorded overnight line (7.5.1 test of a 7.7 idea) ---------------------
#
# Yahoo serves no overnight bars, only the latest overnight quote. The probe samples
# that quote (and Tiingo's) every run and keeps the points of the last two nights to
# learn whether a line recorded that way would be usable. Diagnostics only.

#: A night line point: ``[iso time (UTC), price, times seen]``.
Point = list[Any]


def night_of(at: datetime) -> date:
    """The New York date on which the night session holding ``at`` ends."""
    local = _aware(at).astimezone(MARKET_TZ)
    return local.date() + timedelta(days=1) if local.hour >= 12 else local.date()


def add_point(points: list[Point], when: datetime, price: Decimal) -> bool:
    """Add a sample; an unchanged quote time only bumps its count. ``True`` when new."""
    iso = _aware(when).isoformat()
    for point in points:
        if point[0] == iso:
            point[2] = int(point[2]) + 1
            return False
    points.append([iso, format(price, "f"), 1])
    points.sort(key=lambda p: str(p[0]))
    return True


def prune_points(points: list[Point], *, now: datetime) -> list[Point]:
    """Keep only the points of the current (or just ended) night and the one before."""
    oldest = night_of(now) - timedelta(days=1)
    return [p for p in points if night_of(datetime.fromisoformat(str(p[0]))) >= oldest]


@dataclass(frozen=True)
class LineStats:
    """What a recorded night line looks like."""

    samples: int  # every run that saw a quote, repeats included
    distinct: int  # distinct quote times = points of the line
    first: datetime | None
    last: datetime | None
    max_gap_minutes: int | None
    low: Decimal | None
    high: Decimal | None

    @property
    def moved(self) -> bool:
        return self.low is not None and self.high is not None and self.low != self.high


def line_stats(points: Sequence[Point]) -> LineStats:
    """Samples, distinct points, first / last time, the largest gap and the price range."""
    times = sorted(_aware(datetime.fromisoformat(str(p[0]))) for p in points)
    prices = [Decimal(str(p[1])) for p in points]
    gaps = [int((b - a).total_seconds() // 60) for a, b in pairwise(times)]
    return LineStats(
        samples=sum(int(p[2]) for p in points),
        distinct=len(points),
        first=times[0] if times else None,
        last=times[-1] if times else None,
        max_gap_minutes=max(gaps) if gaps else None,
        low=min(prices) if prices else None,
        high=max(prices) if prices else None,
    )


def _slot(at: datetime) -> datetime:
    at = _aware(at)
    return at.replace(minute=at.minute - at.minute % 5, second=0, microsecond=0)


def match_bars(
    points: Sequence[Point], bars: Mapping[datetime, Decimal], *, tolerance: Decimal
) -> tuple[int, int]:
    """``(within, with_bar)``: points whose 5-minute slot has a bar, and those within
    ``tolerance`` (a fraction, 0.001 = 0.1 %) of that bar's close."""
    by_slot = {_slot(t): c for t, c in bars.items() if c}
    within = with_bar = 0
    for point in points:
        bar = by_slot.get(_slot(datetime.fromisoformat(str(point[0]))))
        if bar is None:
            continue
        with_bar += 1
        if abs(Decimal(str(point[1])) - bar) / bar <= tolerance:
            within += 1
    return within, with_bar
