"""Probe whether yfinance serves overnight (night session) data for US ETFs.

Public symbols only (SPY, QQQ); it never opens the ledger, the config or the cache
database and sends nothing but those two tickers. Run it where yfinance is installed:

    uv run --project backend python scripts/probe_overnight.py

The night sessions start Sun 2026-12-06 21:00 ET. Run it once during the day (a dry
run: no bars after 20:00 ET yet) and again Sunday after 21:00 ET or Monday 04:00-09:30
ET. It prints, per symbol:

* how many 5-minute bars (prepost=True) fall in the break (20:00-21:00 ET) and the
  night session (21:00-04:00 ET), and the newest bar's time;
* the last date of the daily bars and whether today's row already exists (a row dated
  "tomorrow" before the regular open would be an overnight daily bar: the thing the
  close guard in ``market_hours.guard_daily_closes`` protects against);
* ``fast_info`` last price and the ``info`` keys that mention pre / post / overnight, so
  you can see whether any price field moves overnight.

The app itself stores none of this: extended prices are labels only (see the 7.5.0
session model). This script only answers "does the data exist, and does the official
daily bar stay put".
"""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

SYMBOLS = ("SPY", "QQQ")
NY = ZoneInfo("America/New_York")


def _phase(ts: datetime) -> str:
    """Name the 23/5 phase of a bar time (exchange time), ignoring holidays."""
    minutes = ts.hour * 60 + ts.minute
    if minutes >= 21 * 60 or minutes < 4 * 60:
        return "overnight"
    if minutes < 9 * 60 + 30:
        return "pre"
    if minutes < 16 * 60:
        return "regular"
    if minutes < 20 * 60:
        return "post"
    return "break"


def probe(symbol: str) -> None:
    import yfinance as yf  # noqa: PLC0415 - optional at import time, required to run

    print(f"== {symbol}")
    ticker = yf.Ticker(symbol)
    bars = ticker.history(period="2d", interval="5m", prepost=True)
    if bars is None or bars.empty:
        print("  5m bars (prepost=True): none returned")
    else:
        counts: dict[str, int] = {}
        for ts in bars.index:
            phase = _phase(ts.tz_convert(NY))
            counts[phase] = counts.get(phase, 0) + 1
        newest = bars.index[-1].tz_convert(NY)
        print(f"  5m bars by phase: {dict(sorted(counts.items()))}")
        print(f"  newest bar: {newest:%Y-%m-%d %H:%M %Z} ({_phase(newest)}), close {bars['Close'].iloc[-1]:.2f}")
    daily = ticker.history(period="5d", interval="1d")
    if daily is None or daily.empty:
        print("  daily bars: none returned")
    else:
        last = daily.index[-1]
        today = datetime.now(NY).date()
        print(f"  daily bars: last row {last:%Y-%m-%d}, close {daily['Close'].iloc[-1]:.2f}")
        print(f"  a daily row dated after today's date ET ({today})? {last.date() > today}")
    try:
        fast = ticker.fast_info
        print(f"  fast_info last_price: {fast.last_price}")
    except Exception as exc:  # noqa: BLE001 - a probe reports, it does not raise
        print(f"  fast_info failed: {type(exc).__name__}")
    try:
        info = ticker.info
        keys = sorted(k for k in info if any(w in k.lower() for w in ("pre", "post", "overnight")))
        print(f"  info keys about pre/post/overnight: {keys}")
        for key in keys:
            print(f"    {key} = {info[key]}")
        print(f"  regularMarketTime: {info.get('regularMarketTime')}")
    except Exception as exc:  # noqa: BLE001
        print(f"  info failed: {type(exc).__name__}")


def main() -> None:
    now = datetime.now(NY)
    print(f"Probe at {now:%Y-%m-%d %H:%M %Z}; public symbols only: {', '.join(SYMBOLS)}")
    for symbol in SYMBOLS:
        probe(symbol)


if __name__ == "__main__":
    main()
