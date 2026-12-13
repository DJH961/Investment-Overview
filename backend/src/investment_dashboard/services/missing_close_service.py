"""Log a requested price that came back with nothing, the first time it happens.

Holds the per-process dedupe state for :mod:`domain.missing_close` and writes its
verdicts into the pull narrative (logger ``investment_dashboard.pull``, so the
``market_data`` activity log): one WARNING per symbol per missing session date,
then one INFO line when that close lands.

The state lives in memory only. After a restart a symbol that is still missing
its close warns once more (one extra line per restart), and a close that lands
after a restart has no "recovered" line, because the process no longer knows it
had warned; the pull's "settled" line still names the symbol.
"""

from __future__ import annotations

import threading
from collections.abc import Mapping, Sequence
from datetime import date

from investment_dashboard.adapters import pull_log
from investment_dashboard.domain import missing_close

_lock = threading.Lock()
_state: dict[int, missing_close.Warned] = {}


def warned_ids() -> set[int]:
    """Instrument ids currently warned about (their recovery is still pending)."""
    with _lock:
        return set(_state)


def report(
    checks: Sequence[missing_close.CloseCheck],
    held: Mapping[int, date],
    round_: pull_log.PullRound,
) -> None:
    """Fold one pull's checks into the state and log what changed."""
    global _state
    with _lock:
        _state, to_warn, recovered = missing_close.review(_state, checks, held)
    for item in recovered:
        round_.close_recovered(missing_close.recovery_line(item))
    for check in to_warn:
        round_.missing_close(missing_close.warning_line(check))


def reset() -> None:
    """Forget every warning. Test-only helper."""
    with _lock:
        _state.clear()
