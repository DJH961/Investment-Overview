"""yfinance calls for the extended-hours data probe (7.5.0, quote request 7.5.1).

One :func:`probe_symbol` call asks Yahoo what it serves outside the regular session for
a ticker: 5-minute bars with ``prepost=True``, ``fast_info``, the newest daily bar and
the v7 quote with ``overnightPrice=true``. Yahoo serves the overnight session (Blue
Ocean, 20:00-04:00 ET) only through that quote request; yfinance's ``Ticker.info``
never sends the flag, so it cannot carry ``overnightMarket*`` fields, and chart bars
have no overnight bars at all. The quote goes through yfinance's own session
(:class:`yfinance.data.YfData`) so its cookie and crumb are reused. Every part is
guarded on its own (a failing quote must not hide the bars) and failures are returned
as text, never raised. Nothing here feeds portfolio maths.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from investment_dashboard.domain.extended_hours_probe import Bar

log = logging.getLogger(__name__)

#: Quote keys always reported (when present), on top of every key that mentions
#: pre / post / overnight.
_ALWAYS_INFO = ("regularMarketTime", "regularMarketPrice", "marketState", "quoteType")
_WORDS = ("pre", "post", "overnight")
#: Quote key prefix -> session the quote claims to describe. The probe files a
#: sighting under the phase of its *time*, not this claim.
_QUOTE_KINDS = (
    ("preMarket", "pre"),
    ("postMarket", "post"),
    ("overnightMarket", "overnight"),
)

#: Yahoo's v7 quote endpoint and what the probe asks it for (``overnightPrice=true``
#: is what finance.yahoo.com's own quote page sends to get the Blue Ocean price).
QUOTE_URL = "https://query1.finance.yahoo.com/v7/finance/quote"
QUOTE_FIELDS = (
    "regularMarketPrice,regularMarketTime,marketState,quoteType,"
    "preMarketPrice,preMarketTime,postMarketPrice,postMarketTime,"
    "overnightMarketPrice,overnightMarketTime,overnightMarketChange,"
    "overnightMarketChangePercent"
)


def quote_params(symbol: str) -> dict[str, str]:
    """Query parameters of the probe's quote request for ``symbol``."""
    return {
        "symbols": symbol,
        "formatted": "false",
        "overnightPrice": "true",
        "fields": QUOTE_FIELDS,
    }


@dataclass(frozen=True)
class QuoteSighting:
    """A pre / post / overnight quote from the v7 quote: the session it claims, when, price."""

    phase: str
    time: datetime
    price: Decimal


@dataclass
class RawProbe:
    """What Yahoo returned for one symbol (parts that failed are empty plus an error)."""

    bars: tuple[Bar, ...] = ()
    fast_price: Decimal | None = None
    info_fields: dict[str, str] = field(default_factory=dict)
    quote_type: str | None = None
    sightings: tuple[QuoteSighting, ...] = ()
    #: Yahoo's ``marketState`` from the quote (PRE, REGULAR, POST, POSTPOST, CLOSED...).
    market_state: str | None = None
    newest_daily: date | None = None
    errors: list[str] = field(default_factory=list)


def _dec(value: Any) -> Decimal | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        out = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None
    return out if out.is_finite() else None


def _epoch(value: Any) -> datetime | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    if not math.isfinite(value) or value <= 0:
        return None
    try:
        return datetime.fromtimestamp(float(value), tz=UTC)
    except (OverflowError, OSError, ValueError):
        return None


def _bars(frame: Any) -> tuple[Bar, ...]:
    if frame is None or getattr(frame, "empty", True):
        return ()
    out: list[Bar] = []
    for ts, close in zip(frame.index, frame["Close"], strict=False):
        price = _dec(close)
        if price is None:
            continue
        stamp = ts.to_pydatetime()
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=UTC)
        out.append(Bar(time=stamp.astimezone(UTC), close=price))
    return tuple(out)


def _sightings(info: dict[str, Any]) -> tuple[QuoteSighting, ...]:
    out: list[QuoteSighting] = []
    for prefix, phase in _QUOTE_KINDS:
        if any(q.phase == phase for q in out):
            continue
        price = _dec(info.get(f"{prefix}Price"))
        when = _epoch(info.get(f"{prefix}Time"))
        if price is not None and when is not None:
            out.append(QuoteSighting(phase=phase, time=when, price=price))
    return tuple(out)


def _info_fields(info: dict[str, Any]) -> dict[str, str]:
    keys = sorted(k for k in info if k in _ALWAYS_INFO or any(w in str(k).lower() for w in _WORDS))
    return {k: str(info[k]) for k in keys if info[k] is not None}


def _default_quote_json(url: str, params: dict[str, str]) -> Any:
    from yfinance.data import YfData  # noqa: PLC0415

    return YfData().get_raw_json(url, params=params, timeout=15)


def _quote_row(payload: Any, symbol: str) -> dict[str, Any]:
    result = (payload or {}).get("quoteResponse", {}).get("result") or []
    for row in result:
        if isinstance(row, dict) and str(row.get("symbol", "")).upper() == symbol.upper():
            return row
    return result[0] if result and isinstance(result[0], dict) else {}


def probe_symbol(symbol: str, *, ticker_factory: Any = None, quote_json: Any = None) -> RawProbe:
    """Ask Yahoo what it serves for ``symbol`` around the clock; never raises.

    ``quote_json(url, params)`` returns the decoded quote answer (tests pass a fake).
    """
    out = RawProbe()
    try:
        if ticker_factory is None:
            import yfinance as yf  # noqa: PLC0415

            ticker_factory = yf.Ticker
        ticker = ticker_factory(symbol)
    except Exception as exc:
        out.errors.append(f"ticker: {type(exc).__name__}")
        return out
    try:
        out.bars = _bars(ticker.history(period="2d", interval="5m", prepost=True))
    except Exception as exc:
        out.errors.append(f"5m bars: {type(exc).__name__}")
    try:
        out.newest_daily = _newest_daily(ticker.history(period="5d", interval="1d"))
    except Exception as exc:
        out.errors.append(f"daily bars: {type(exc).__name__}")
    try:
        out.fast_price = _dec(ticker.fast_info.last_price)
    except Exception as exc:
        out.errors.append(f"fast_info: {type(exc).__name__}")
    try:
        fetch_quote = quote_json or _default_quote_json
        _fill_quote(out, _quote_row(fetch_quote(QUOTE_URL, quote_params(symbol)), symbol))
    except Exception as exc:
        out.errors.append(f"quote: {type(exc).__name__}")
    return out


def _fill_quote(out: RawProbe, info: dict[str, Any]) -> None:
    out.info_fields = _info_fields(info)
    quote_type = info.get("quoteType")
    out.quote_type = str(quote_type) if quote_type else None
    state = info.get("marketState")
    out.market_state = str(state) if state else None
    out.sightings = _sightings(info)


def quote_many(symbols: list[str], *, quote_json: Any = None) -> dict[str, RawProbe]:
    """ONE batched quote request (``overnightPrice=true``) for ``symbols``.

    Returns ``{SYMBOL: RawProbe}`` with only the quote parts filled (no bars); a
    symbol Yahoo does not answer for is absent. Raises on a failed request (the
    caller logs it).
    """
    wanted = sorted({s.strip().upper() for s in symbols if s.strip()})
    if not wanted:
        return {}
    fetch_quote = quote_json or _default_quote_json
    payload = fetch_quote(QUOTE_URL, quote_params(",".join(wanted)))
    out: dict[str, RawProbe] = {}
    for row in (payload or {}).get("quoteResponse", {}).get("result") or []:
        if not isinstance(row, dict) or not row.get("symbol"):
            continue
        raw = RawProbe()
        _fill_quote(raw, row)
        out[str(row["symbol"]).upper()] = raw
    return out


def _newest_daily(frame: Any) -> date | None:
    if frame is None or getattr(frame, "empty", True):
        return None
    last = frame.index[-1]
    return last.date() if hasattr(last, "date") else None
