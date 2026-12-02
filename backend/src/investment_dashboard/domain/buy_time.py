"""When in the trading day a recurring buy usually executes (7.5.0, pure maths).

A broker's auto-invest fills at one time of day, not at the close. Given the price a
confirmed fill really got and that day's one-minute bars, :func:`best_minute` finds the
minute the price matches best; :func:`learn_time` turns several such minutes (one per
confirmed fill) into the plan's usual time. Times are wall-clock minutes in
``America/New_York``; nothing here does I/O.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import time
from decimal import Decimal

#: Fills needed before a time is learned (one fill is noise, three is a pattern).
MIN_FILLS = 3
#: The learned time is rounded to this many minutes (a broker's batch window, not a minute).
ROUND_MINUTES = 5
#: Regular session in minutes after midnight ET.
SESSION_OPEN = 9 * 60 + 30
SESSION_CLOSE = 16 * 60


def parse_hhmm(value: str) -> time:
    """``"10:30"`` to a time; raises ``ValueError`` for anything else (and for 24:00+)."""
    parts = value.split(":")
    if len(parts) != 2 or not all(p.isdigit() and len(p) == 2 for p in parts):
        raise ValueError("time must look like HH:MM")
    hour, minute = int(parts[0]), int(parts[1])
    if hour > 23 or minute > 59:
        raise ValueError("time must look like HH:MM")
    return time(hour, minute)


def format_hhmm(value: time) -> str:
    return f"{value.hour:02d}:{value.minute:02d}"


def in_session(value: time) -> bool:
    minutes = value.hour * 60 + value.minute
    return SESSION_OPEN <= minutes < SESSION_CLOSE


def best_minute(bars: Sequence[tuple[time, Decimal]], fill_price: Decimal) -> time | None:
    """The bar time (ET) whose price is closest to ``fill_price``; ties go to the earliest.

    Only regular-session bars count. ``None`` without a usable bar.
    """
    best: tuple[Decimal, time] | None = None
    for at, price in bars:
        if not in_session(at):
            continue
        key = (abs(price - fill_price), at)
        if best is None or key < best:
            best = key
    return None if best is None else best[1]


def _round_minutes(total: int) -> int:
    rounded = round(total / ROUND_MINUTES) * ROUND_MINUTES
    return min(max(rounded, SESSION_OPEN), SESSION_CLOSE - ROUND_MINUTES)


def learn_time(times: Sequence[time]) -> time | None:
    """The plan's usual time: the median of the fills' minutes, rounded to 5 minutes.

    ``None`` with fewer than :data:`MIN_FILLS` fills. The result always lies inside the
    regular session and between the rounded earliest and latest fill.
    """
    if len(times) < MIN_FILLS:
        return None
    minutes = sorted(t.hour * 60 + t.minute for t in times)
    n = len(minutes)
    median = minutes[n // 2] if n % 2 else (minutes[n // 2 - 1] + minutes[n // 2]) / 2
    total = _round_minutes(int(median))
    return time(total // 60, total % 60)
