"""The extended-hours probe adapter, with yfinance patched out."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from typing import Any

import pandas as pd

from investment_dashboard.adapters import yfinance_probe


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
    def info(self) -> dict[str, Any]:
        if "info" in self.fail:
            raise RuntimeError("no info")
        return {
            "preMarketPrice": 10.9,
            "preMarketTime": 1_765_000_000,
            "overnightMarketPrice": 11.1,
            "overnightMarketTime": 1_765_100_000,
            "regularMarketTime": 1_765_050_000,
            "marketState": "PRE",
            "quoteType": "ETF",
            "unrelated": "x",
        }


def test_probe_collects_every_part_and_asks_for_prepost() -> None:
    made: list[FakeTicker] = []

    def factory(symbol: str) -> FakeTicker:
        made.append(FakeTicker(symbol))
        return made[-1]

    raw = yfinance_probe.probe_symbol("SPY", ticker_factory=factory)
    assert raw.errors == []
    assert len(raw.bars) == 2
    assert raw.bars[0].close == Decimal("10.5")
    assert raw.bars[0].time.tzinfo is not None
    assert raw.fast_price == Decimal("11.5")
    assert raw.newest_daily == date(2026, 12, 10)
    assert raw.quote_type == "ETF"
    assert {s.phase for s in raw.sightings} == {"pre", "overnight"}
    assert set(raw.info_fields) == {
        "marketState",
        "overnightMarketPrice",
        "overnightMarketTime",
        "preMarketPrice",
        "preMarketTime",
        "quoteType",
        "regularMarketTime",
    }
    five = next(c for c in made[0].calls if c["interval"] == "5m")
    assert five["prepost"] is True


def test_a_failing_part_is_recorded_and_the_rest_survives() -> None:
    raw = yfinance_probe.probe_symbol(
        "SPY", ticker_factory=lambda s: FakeTicker(s, fail={"bars", "info"})
    )
    assert raw.bars == ()
    assert raw.fast_price == Decimal("11.5")
    assert raw.newest_daily == date(2026, 12, 10)
    assert raw.errors == ["5m bars: RuntimeError", "info: RuntimeError"]


def test_a_broken_ticker_never_raises() -> None:
    def factory(_symbol: str) -> Any:
        raise ValueError("nope")

    raw = yfinance_probe.probe_symbol("SPY", ticker_factory=factory)
    assert raw.errors == ["ticker: ValueError"]
    assert raw.bars == ()
