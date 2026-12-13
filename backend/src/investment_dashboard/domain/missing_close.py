"""Spot a requested price that silently came back with nothing.

Every pull asks the providers (yfinance, then the Tiingo fallback) for the due
instruments. When one of them gets nothing (a bad provider mapping, a delisted
ticker, a provider that dropped the symbol), the pull narrative used to say only
"no new closes", and the problem surfaced days later as the Data Health "Stale
prices" card. This module decides, from what a pull already knows, which symbols
are missing the close they should hold by now, so the service can log one
WARNING the first time and one INFO line when the close lands.

Pure: no clock, no database, no provider. The caller passes the facts of one
pull; :func:`review` returns the new dedupe state plus the lines to log.

When a symbol counts as missing its close:

* **Market symbols** (ETFs, stocks): it should hold the latest settled US session,
  judged :data:`MARKET_CLOSE_GRACE` after the bell so the minutes in which the
  provider settles the day's bar stay quiet. Weekends and NYSE holidays never
  move that date, so they never warn. A non-USD instrument trades on another
  exchange's calendar, which this module does not model: it gets one session of
  slack so a local holiday stays quiet.
* **NAV funds** (mutual funds): they publish hours after the close, so a missing
  NAV is only a fault once its window has passed: the Tiingo canary reported its
  daily cap without finding the NAV (:data:`CANARY_CAP_REASON`), or the calendar
  morning after the session has reached :data:`NAV_DEADLINE` (Eastern).

Instruments that are never fetched (money-market funds, manual/delisted pricing,
inactive, synthetic cash) never reach this module: they are not due.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from investment_dashboard.domain.market_hours import latest_settled_session_date
from investment_dashboard.domain.tiingo_fallback import CANARY_CAP_REASON

__all__ = [
    "CANARY_CAP_REASON",
    "MARKET_CLOSE_GRACE",
    "NAV_DEADLINE",
    "CloseCheck",
    "Recovered",
    "Warned",
    "expected_session",
    "nav_overdue",
    "recovery_line",
    "review",
    "warning_line",
]

_EASTERN = ZoneInfo("America/New_York")

#: How long after the bell a market symbol may still be missing the day's close
#: before that counts as a fault (the provider settles the bar in the meantime).
MARKET_CLOSE_GRACE = timedelta(minutes=30)
#: Eastern wall-clock time on the calendar day after a session by which a fund's
#: NAV for that session is overdue, whatever the Tiingo canary said.
NAV_DEADLINE = time(9, 30)


def _aware(at: datetime) -> datetime:
    return at.replace(tzinfo=UTC) if at.tzinfo is None else at


def expected_session(now_utc: datetime, *, is_nav: bool, native_currency: str | None) -> date:
    """The session whose close an instrument should hold at ``now_utc``.

    NAV funds: the latest settled session (whether its NAV is overdue yet is
    :func:`nav_overdue`'s call). Market symbols: the latest session settled at
    least :data:`MARKET_CLOSE_GRACE` ago; one session earlier for a non-USD
    instrument (another exchange's holidays).
    """
    at = _aware(now_utc)
    if is_nav:
        return latest_settled_session_date(at)
    session = latest_settled_session_date(at - MARKET_CLOSE_GRACE)
    if (native_currency or "USD").upper() != "USD":
        # The session settled before ``session``: at its midnight ``session`` is not
        # settled yet, so this rolls back over weekends and holidays.
        session = latest_settled_session_date(datetime.combine(session, time(0), tzinfo=_EASTERN))
    return session


def nav_overdue(session: date, now_utc: datetime, *, nav_wait: str | None) -> bool:
    """Whether a fund's NAV for ``session`` should have posted by ``now_utc``.

    ``nav_wait`` is the Tiingo fallback's NAV wait reason this pull, if any.
    """
    if nav_wait == CANARY_CAP_REASON:
        return True
    deadline = datetime.combine(session + timedelta(days=1), NAV_DEADLINE, tzinfo=_EASTERN)
    return _aware(now_utc) >= deadline


@dataclass(frozen=True)
class CloseCheck:
    """One due instrument after a pull: what it should hold and what it holds."""

    instrument_id: int
    #: Ledger symbol, plus the provider symbol when it differs ("X (asked as Y)").
    label: str
    is_nav: bool
    #: The session whose close it should hold (:func:`expected_session`).
    session: date
    #: Its newest stored close after the pull (``None``: nothing stored).
    held: date | None
    #: Whether missing ``session`` is a fault yet (always for market symbols).
    overdue: bool
    #: What each provider did this pull, e.g. "yfinance empty, Tiingo not tried".
    providers: str

    @property
    def missing(self) -> bool:
        return self.held is None or self.held < self.session


@dataclass(frozen=True)
class Warned:
    """A symbol already warned about, and the session it was missing."""

    label: str
    is_nav: bool
    session: date


@dataclass(frozen=True)
class Recovered:
    """A warned symbol whose missing close has landed."""

    warned: Warned
    held: date


def review(
    state: Mapping[int, Warned],
    checks: Sequence[CloseCheck],
    held: Mapping[int, date],
) -> tuple[dict[int, Warned], list[CloseCheck], list[Recovered]]:
    """Fold one pull into the dedupe state.

    ``held`` is the newest stored close per instrument id, for every checked id
    and every id in ``state``. Returns ``(new_state, to_warn, recovered)``: a
    symbol warns once per missing session date, and a warned symbol recovers
    once it holds that session (whether or not it was due this pull).
    """
    new_state = dict(state)
    recovered: list[Recovered] = []
    for iid, warned in state.items():
        newest = held.get(iid)
        if newest is not None and newest >= warned.session:
            recovered.append(Recovered(warned, newest))
            del new_state[iid]
    to_warn: list[CloseCheck] = []
    for check in checks:
        if not (check.missing and check.overdue):
            continue
        previous = new_state.get(check.instrument_id)
        if previous is not None and previous.session >= check.session:
            continue
        new_state[check.instrument_id] = Warned(check.label, check.is_nav, check.session)
        to_warn.append(check)
    return new_state, to_warn, recovered


def warning_line(check: CloseCheck) -> str:
    """The WARNING line for a symbol missing its close."""
    what = "NAV" if check.is_nav else "close"
    last = check.held.isoformat() if check.held is not None else "none stored"
    return (
        f"no {what} for {check.label} on {check.session.isoformat()}: "
        f"{check.providers}; last close {last}"
    )


def recovery_line(item: Recovered) -> str:
    """The INFO line for a symbol whose missing close has landed."""
    what = "NAV" if item.warned.is_nav else "close"
    return (
        f"{what} recovered for {item.warned.label}: {item.warned.session.isoformat()} "
        f"is in (last close {item.held.isoformat()})"
    )
