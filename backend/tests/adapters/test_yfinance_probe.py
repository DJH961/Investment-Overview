"""The extended-hours probe adapter, with yfinance and the quote request patched out."""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal
from types import SimpleNamespace
from typing import Any

import pandas as pd

from investment_dashboard.adapters import yfinance_probe
from investment_dashboard.domain.extended_hours_probe import classify_times

#: Wed 9 Dec 2026 02:00 ET (overnight session) and Tue 16:30 ET (after hours).
NIGHT = int(datetime(2026, 12, 9, 7, 0, tzinfo=UTC).timestamp())
POST = int(datetime(2026, 12, 8, 21, 30, tzinfo=UTC).timestamp())


def _frame(stamps: list[str], closes: list[float]) -> pd.DataFrame:
    idx = pd.DatetimeIndex(pd.to_datetime(stamps, utc=True)).tz_convert("America/New_York")
    return pd.DataFrame({"Close": closes}, index=idx)


class FakeTicker:
    def __init__(self, symbol: str, *, fail: set[str] | None = None) -> None:
        self.symbol = symbol
        self.fail = fail or set()
        self.calls: list[dict[str, Any]] = []

    def history(self, **kwargs: Any) -> pd.DataFrame:
        self.calls.append(kwargs)
        if kwargs["interval"] == "5m":
            if "bars" in self.fail:
                raise RuntimeError("boom")
            return _frame(["2026-12-09T03:00:00Z", "2026-12-09T15:00:00Z"], [10.5, 11.25])
        return _frame(["2026-12-08T05:00:00Z", "2026-12-10T05:00:00Z"], [10.0, 11.0])

    @property
    def fast_info(self) -> Any:
        return SimpleNamespace(last_price=11.5)

    @property
    def info(self) -> dict[str, Any]:  # pragma: no cover - the probe must not use it
        raise AssertionError("Ticker.info cannot see the overnight session")


def _night_row(symbol: str = "SPY") -> dict[str, Any]:
    return {
        "symbol": symbol,
        "quoteType": "ETF",
        "marketState": "PREPRE",
        "regularMarketPrice": 683.0,
        "regularMarketTime": POST - 1800,
        "postMarketPrice": 683.5,
        "postMarketTime": POST,
        "overnightMarketPrice": 684.25,
        "overnightMarketTime": NIGHT,
        "overnightMarketChange": 0.75,
    }


class FakeQuote:
    def __init__(self, rows: list[dict[str, Any]], *, fail: bool = False) -> None:
        self.rows = rows
        self.fail = fail
        self.calls: list[tuple[str, dict[str, str]]] = []

    def __call__(self, url: str, params: dict[str, str]) -> dict[str, Any]:
        self.calls.append((url, params))
        if self.fail:
            raise RuntimeError("crumb")
        return {"quoteResponse": {"result": self.rows, "error": None}}


def test_probe_asks_the_quote_with_overnight_price_and_files_it_by_time() -> None:
    made: list[FakeTicker] = []

    def factory(symbol: str) -> FakeTicker:
        made.append(FakeTicker(symbol))
        return made[-1]

    quote = FakeQuote([_night_row()])
    raw = yfinance_probe.probe_symbol("SPY", ticker_factory=factory, quote_json=quote)
    assert raw.errors == []
    assert len(raw.bars) == 2
    assert raw.bars[0].close == Decimal("10.5")
    assert raw.fast_price == Decimal("11.5")
    assert raw.newest_daily == date(2026, 12, 10)
    assert raw.quote_type == "ETF"
    assert raw.market_state == "PREPRE"
    night = next(s for s in raw.sightings if s.phase == "overnight")
    assert night.price == Decimal("684.25")
    assert classify_times([night.time]) == ["overnight"]
    assert {s.phase for s in raw.sightings} == {"post", "overnight"}
    assert "overnightMarketPrice" in raw.info_fields
    url, params = quote.calls[0]
    assert url == yfinance_probe.QUOTE_URL
    assert params["overnightPrice"] == "true"
    assert params["symbols"] == "SPY"
    assert "overnightMarketTime" in params["fields"]
    assert params["formatted"] == "false"
    five = next(c for c in made[0].calls if c["interval"] == "5m")
    assert five["prepost"] is True


def test_a_weekend_quote_without_overnight_fields_gives_no_overnight_sighting() -> None:
    row = _night_row()
    for key in ("overnightMarketPrice", "overnightMarketTime", "overnightMarketChange"):
        del row[key]
    row["marketState"] = "CLOSED"
    raw = yfinance_probe.probe_symbol("SPY", ticker_factory=FakeTicker, quote_json=FakeQuote([row]))
    assert raw.market_state == "CLOSED"
    assert [s.phase for s in raw.sightings] == ["post"]


def test_a_failing_part_is_recorded_and_the_rest_survives() -> None:
    raw = yfinance_probe.probe_symbol(
        "SPY",
        ticker_factory=lambda s: FakeTicker(s, fail={"bars"}),
        quote_json=FakeQuote([], fail=True),
    )
    assert raw.bars == ()
    assert raw.fast_price == Decimal("11.5")
    assert raw.newest_daily == date(2026, 12, 10)
    assert raw.errors == ["5m bars: RuntimeError", "quote: RuntimeError"]


def test_a_broken_ticker_never_raises() -> None:
    def factory(_symbol: str) -> Any:
        raise ValueError("nope")

    raw = yfinance_probe.probe_symbol("SPY", ticker_factory=factory)
    assert raw.errors == ["ticker: ValueError"]
    assert raw.bars == ()


def test_quote_many_is_one_batched_request() -> None:
    quote = FakeQuote([_night_row("SPY"), _night_row("QQQ")])
    out = yfinance_probe.quote_many(["spy", "QQQ", "SPY"], quote_json=quote)
    assert len(quote.calls) == 1
    assert quote.calls[0][1]["symbols"] == "QQQ,SPY"
    assert set(out) == {"SPY", "QQQ"}
    assert out["QQQ"].market_state == "PREPRE"
    assert any(s.phase == "overnight" for s in out["SPY"].sightings)
