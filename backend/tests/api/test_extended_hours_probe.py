"""``/api/diagnostics/extended-hours``: the extended-hours data probe (7.5.0, 7.5.1)."""

from __future__ import annotations

import threading
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from investment_dashboard.adapters import tiingo_client, yfinance_probe
from investment_dashboard.db import ledger_session_scope
from investment_dashboard.domain.extended_hours_probe import Bar
from investment_dashboard.repositories import instruments_repo
from investment_dashboard.services import extended_hours_probe_service as svc
from investment_dashboard.services import settings_service

from ._seed import seed_ledger

NY = ZoneInfo("America/New_York")
NOW = datetime(2026, 12, 9, 15, 0, tzinfo=UTC)  # Wed 10:00 ET, regular session
TOKEN = "test-token-xyz"


def et(d: int, hh: int, mm: int = 0) -> datetime:
    """An instant in December 2026, New York wall clock."""
    return datetime(2026, 12, d, hh, mm, tzinfo=NY).astimezone(UTC)


@pytest.fixture(autouse=True)
def _fresh_state() -> Iterator[None]:
    svc.reset_for_tests()
    yield
    svc.reset_for_tests()


def _fetch(symbol: str) -> yfinance_probe.RawProbe:
    if symbol == "ERR":
        raise RuntimeError("boom")
    night = datetime(2026, 12, 9, 3, 0, tzinfo=UTC)  # Tue 22:00 ET: overnight
    pre = datetime(2026, 12, 9, 10, 0, tzinfo=UTC)  # 05:00 ET: pre
    bars = (Bar(night, Decimal("100.5")), Bar(pre, Decimal("101.5")))
    if symbol == "QQQ":
        bars = (Bar(pre, Decimal("200")),)
    return yfinance_probe.RawProbe(bars=bars, fast_price=Decimal("101"))


def _night_fetch(quote_at: datetime, price: str = "684.25") -> svc.Fetcher:
    """Yahoo with no overnight bars but an overnight quote at ``quote_at``."""

    def fetch(symbol: str) -> yfinance_probe.RawProbe:
        return yfinance_probe.RawProbe(
            bars=(Bar(et(8, 19, 55), Decimal("683")),),  # post bar only
            market_state="PREPRE",
            sightings=(yfinance_probe.QuoteSighting("overnight", quote_at, Decimal(price)),),
        )

    return fetch


def _no_token() -> str | None:
    return None


def _token() -> str | None:
    return TOKEN


class FakeTiingo:
    def __init__(self, at: datetime, price: str = "684.20") -> None:
        self.at = at
        self.price = price
        self.calls: list[tuple[list[str], str]] = []

    def __call__(self, symbols: list[str], token: str) -> dict[str, tiingo_client.TiingoQuote]:
        self.calls.append((symbols, token))
        return {
            s: tiingo_client.TiingoQuote(
                symbol=s,
                price=Decimal(self.price),
                previous_close=None,
                value_date=self.at.date(),
                as_of=self.at.astimezone(UTC).replace(tzinfo=None),
            )
            for s in symbols
        }


def _verdicts(caplog: pytest.LogCaptureFixture, marker: str) -> list[str]:
    return [r.getMessage() for r in caplog.records if marker in r.getMessage()]


def test_targets_skip_mutual_funds_and_add_extras_and_references(api_client: TestClient) -> None:
    with ledger_session_scope() as s:
        seed_ledger(s)
        instruments_repo.get_or_create(
            s, symbol="BND", asset_class="etf"
        ).asset_class = "mutual_fund"
    settings_service.set_many({svc.SETTING_EXTRA: "aaa, bbb"}, actor="test")
    with ledger_session_scope() as s:
        found = {t.symbol: t for t in svc.targets(s)}
    assert found["VTI"].source == "held"
    assert found["VTI"].skipped is None
    assert found["BND"].skipped == "skipped: mutual fund"
    assert found["AAA"].source == "extra"
    assert found["BBB"].source == "extra"
    assert found["SPY"].source == "reference"
    assert found["QQQ"].source == "reference"


def test_run_stores_a_matrix_the_endpoint_returns(api_client: TestClient) -> None:
    with ledger_session_scope() as s:
        seed_ledger(s)
    settings_service.set_many({svc.SETTING_EXTRA: "ERR"}, actor="test")
    run = svc.run_once(fetch=_fetch, now=NOW, resolve_token=_no_token)
    assert run is not None
    assert run["phase"] == "regular"
    assert run["tiingo"]["status"] == "skipped: regular phase"

    body = api_client.get("/api/diagnostics/extended-hours").json()
    assert body["last_run_at"] == NOW.isoformat()
    assert body["interval_minutes"] == 15
    assert body["overnight_minutes"] == 5
    assert body["enabled"] is True
    assert body["providers"] == ["yahoo_bars", "yahoo_quote", "tiingo"]
    rows = {r["symbol"]: r for r in body["rows"]}
    assert {"VTI", "BND", "ERR", "SPY", "QQQ"} <= set(rows)
    vti = rows["VTI"]["cells"]
    assert vti["overnight"]["seen"] is True
    assert vti["overnight"]["price"] == "100.5"
    assert vti["overnight"]["providers"]["yahoo_bars"]["price"] == "100.5"
    assert vti["overnight"]["providers"]["tiingo"] is None
    assert vti["pre"]["seen"] is True
    assert vti["pre"]["source"] == "yahoo bars"
    assert vti["post"]["seen"] is False
    assert vti["post"]["last_time"] is None
    assert rows["QQQ"]["cells"]["overnight"]["seen"] is False
    assert rows["ERR"]["error"] == "probe: RuntimeError"
    assert body["summary"]["overnight"]["seen"] == 3
    assert body["summary"]["overnight"]["probed"] == 5
    assert body["summary"]["overnight"]["by_provider"] == {
        "yahoo_bars": 3,
        "yahoo_quote": 0,
        "tiingo": 0,
    }
    assert body["summary"]["pre"]["seen"] == 4


def test_a_750_matrix_survives_the_upgrade(api_client: TestClient) -> None:
    import json

    from investment_dashboard.services import app_config_service

    with ledger_session_scope() as s:
        seed_ledger(s)
    old = {
        "latest": None,
        "matrix": {"SPY": {"pre": {"time": NOW.isoformat(), "price": "5", "source": "quote"}}},
    }
    svc._save(old)
    with ledger_session_scope() as s:
        assert json.loads(app_config_service.get(s, svc.STORE_KEY) or "{}") == old
    svc.run_once(fetch=lambda _s: yfinance_probe.RawProbe(), now=NOW, resolve_token=_no_token)
    rows = {
        r["symbol"]: r for r in api_client.get("/api/diagnostics/extended-hours").json()["rows"]
    }
    pre = rows["SPY"]["cells"]["pre"]
    assert pre["source"] == "yahoo quote"
    assert pre["providers"]["yahoo_quote"]["price"] == "5"


def test_overnight_quote_lands_in_overnight_from_the_yahoo_quote(
    api_client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    with ledger_session_scope() as s:
        seed_ledger(s)
    now = et(9, 2, 20)  # Wed 02:20 ET, overnight
    with caplog.at_level("INFO"):
        svc.run_once(fetch=_night_fetch(et(9, 2, 15)), now=now, resolve_token=_no_token)
    rows = {
        r["symbol"]: r for r in api_client.get("/api/diagnostics/extended-hours").json()["rows"]
    }
    cell = rows["SPY"]["cells"]["overnight"]
    assert cell["seen"] is True
    assert cell["source"] == "yahoo quote"
    assert cell["providers"]["yahoo_quote"]["price"] == "684.25"
    assert cell["providers"]["yahoo_bars"] is None
    assert rows["SPY"]["market_state"] == "PREPRE"
    yahoo = _verdicts(caplog, "extended-hours verdict: ")[0]
    assert "phase=overnight" in yahoo
    assert "marketState PREPRE" in yahoo
    assert "yahoo bars 0/" in yahoo
    assert "yahoo quote 4/4: " in yahoo
    assert "SPY 684.25@02:15" in yahoo
    tiingo = _verdicts(caplog, "extended-hours verdict tiingo")[0]
    assert "skipped: no Tiingo token" in tiingo


def test_tiingo_consolidated_inside_the_overnight_window(
    api_client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    with ledger_session_scope() as s:
        seed_ledger(s)
    feed = FakeTiingo(et(9, 2, 14))
    with caplog.at_level("INFO"):
        svc.run_once(
            fetch=_night_fetch(et(9, 2, 15)),
            now=et(9, 2, 20),
            tiingo_fetch=feed,
            resolve_token=_token,
        )
    assert len(feed.calls) == 1  # one batched request for every probed symbol
    assert feed.calls[0][0] == ["BND", "QQQ", "SPY", "VTI"]
    body = api_client.get("/api/diagnostics/extended-hours").json()
    assert body["tiingo_status"] == "asked 4 symbols, 4 answered"
    rows = {r["symbol"]: r for r in body["rows"]}
    assert rows["SPY"]["tiingo"]["phase"] == "overnight"
    assert rows["SPY"]["tiingo"]["moved"] is None
    cell = rows["SPY"]["cells"]["overnight"]
    assert cell["providers"]["tiingo"]["price"] == "684.20"
    assert cell["providers"]["yahoo_quote"]["price"] == "684.25"
    assert body["summary"]["overnight"]["by_provider"]["tiingo"] == 4
    line = _verdicts(caplog, "extended-hours verdict tiingo")[0]
    assert "4/4: " in line
    assert "SPY 684.20@02:14 overnight first" in line
    assert "probe calls 1/100 today" in line
    assert TOKEN not in " ".join(r.getMessage() for r in caplog.records)

    # 15 minutes later the price moved.
    feed.at, feed.price = et(9, 2, 34), "684.90"
    with caplog.at_level("INFO"):
        svc.run_once(
            fetch=_night_fetch(et(9, 2, 30)),
            now=et(9, 2, 35),
            tiingo_fetch=feed,
            resolve_token=_token,
        )
    assert "SPY 684.90@02:34 overnight moved" in _verdicts(caplog, "verdict tiingo")[-1]


def test_tiingo_is_not_asked_without_a_token_or_in_the_regular_session(
    api_client: TestClient,
) -> None:
    with ledger_session_scope() as s:
        seed_ledger(s)
    feed = FakeTiingo(et(9, 2, 14))
    run = svc.run_once(
        fetch=_night_fetch(et(9, 2, 15)),
        now=et(9, 2, 20),
        tiingo_fetch=feed,
        resolve_token=_no_token,
    )
    assert run is not None
    assert run["tiingo"]["status"] == "skipped: no Tiingo token"
    svc.reset_for_tests()
    run = svc.run_once(fetch=_fetch, now=NOW, tiingo_fetch=feed, resolve_token=_token)
    assert run is not None
    assert run["tiingo"]["status"] == "skipped: regular phase"
    assert feed.calls == []


def test_probe_calls_count_against_the_shared_tiingo_budget(
    api_client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    """The account allowance is real, whoever spends it (owner 2026-12-13)."""
    from investment_dashboard.services import tiingo_usage_service

    with ledger_session_scope() as s:
        seed_ledger(s)
    now = et(9, 2, 20)
    before = tiingo_usage_service.usage(now=now)["hour_used"]
    feed = FakeTiingo(et(9, 2, 14))
    svc.run_once(fetch=_night_fetch(et(9, 2, 15)), now=now, tiingo_fetch=feed, resolve_token=_token)
    assert len(feed.calls) == 1
    assert tiingo_usage_service.usage(now=now)["hour_used"] == before + 1

    # Shared budget spent elsewhere: the probe stops asking Tiingo and says why, once.
    left = tiingo_usage_service.usage(now=now)["remaining"]
    granted, _ = tiingo_usage_service.reserve(left, now=now)
    assert granted
    later = et(9, 2, 50)
    with caplog.at_level("INFO"):
        svc.run_once(
            fetch=_night_fetch(et(9, 2, 45)), now=later, tiingo_fetch=feed, resolve_token=_token
        )
    assert len(feed.calls) == 1
    stops = [r.getMessage() for r in caplog.records if "Tiingo check stopped" in r.getMessage()]
    assert len(stops) == 1
    assert "shared Tiingo budget used up" in stops[0]


def test_the_tiingo_cap_stops_the_check_and_is_logged_once(
    api_client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    with ledger_session_scope() as s:
        seed_ledger(s)
    settings_service.set_many({svc.SETTING_TIINGO_DAILY_CAP: 1}, actor="test")
    feed = FakeTiingo(et(9, 2, 14))
    with caplog.at_level("INFO"):
        for minutes in (20, 35, 50):
            svc.reset_for_tests()
            svc.run_once(
                fetch=_night_fetch(et(9, 2, 15)),
                now=et(9, 2, minutes),
                tiingo_fetch=feed,
                resolve_token=_token,
            )
    assert len(feed.calls) == 1
    stops = _verdicts(caplog, "Tiingo check stopped")
    assert stops == ["extended-hours probe: Tiingo check stopped: probe cap reached (1/1 today)"]
    assert "skipped: probe cap reached" in _verdicts(caplog, "verdict tiingo")[-1]


def test_tiingo_is_sampled_at_most_every_15_minutes_and_6_an_hour(
    api_client: TestClient,
) -> None:
    with ledger_session_scope() as s:
        seed_ledger(s)
    feed = FakeTiingo(et(9, 1, 0))
    for minutes in range(0, 60, 5):
        svc.reset_for_tests()
        svc.run_once(
            fetch=_night_fetch(et(9, 1, 0)),
            now=et(9, 1, minutes),
            tiingo_fetch=feed,
            resolve_token=_token,
        )
    assert len(feed.calls) == 4
    assert svc.TIINGO_HOURLY_CAP == 6


def test_a_recorded_night_line_is_reviewed_after_the_night(
    api_client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    with ledger_session_scope() as s:
        seed_ledger(s)
    # The night Tue 8 -> Wed 9 Dec: Yahoo's quote sampled every 5 minutes; the quote
    # time is unchanged twice (no new point), and there is a 30-minute hole.
    quote_times = [et(9, 1, 0), et(9, 1, 5), et(9, 1, 5), et(9, 1, 10), et(9, 1, 40)]
    prices = ["100", "100.05", "100.05", "100.3", "99.8"]

    def quotes_for(at: datetime, price: str) -> svc.ManyQuotes:
        def many(symbols: list[str]) -> dict[str, yfinance_probe.RawProbe]:
            return {
                s: yfinance_probe.RawProbe(
                    market_state="PREPRE",
                    sightings=(yfinance_probe.QuoteSighting("overnight", at, Decimal(price)),),
                )
                for s in symbols
            }

        return many

    with caplog.at_level("INFO"):
        for i, (at, price) in enumerate(zip(quote_times, prices, strict=True)):
            svc.sample_overnight(
                now=at + timedelta(minutes=1, seconds=i), quotes=quotes_for(at, price)
            )
    samples = _verdicts(caplog, "overnight sample (yahoo quote)")
    assert len(samples) == 5
    assert "same" in samples[2]
    assert samples[2].startswith("extended-hours overnight sample (yahoo quote): 0 new of 4")

    bars_calls: list[tuple[str, date, date]] = []

    def bars(symbol: str, start: date, end: date, token: str) -> dict[datetime, Decimal]:
        bars_calls.append((symbol, start, end))
        return {
            et(9, 1, 0).replace(tzinfo=None): Decimal("100.02"),  # naive UTC, like the adapter
            et(9, 1, 5).replace(tzinfo=None): Decimal("100"),
            et(9, 1, 10).replace(tzinfo=None): Decimal("101"),  # 0.7 % off: no match
            et(8, 20, 30).replace(tzinfo=None): Decimal("99"),  # break bar
        }

    with caplog.at_level("INFO"):
        svc.run_once(
            fetch=_night_fetch(et(9, 1, 40)),
            now=et(9, 4, 10),
            tiingo_fetch=FakeTiingo(et(9, 4, 9)),
            tiingo_bars=bars,
            resolve_token=_token,
        )
    assert bars_calls == [("SPY", date(2026, 12, 8), date(2026, 12, 9))]
    yahoo = _verdicts(caplog, "recorded overnight line (yahoo quote)")
    assert len(yahoo) == 1
    line = yahoo[0]
    assert "night to 2026-12-09" in line
    assert (
        "SPY 4 points from 6 samples, 01:00-01:40 ET, largest gap 30 min, moved 99.8..100.3, "
        "2/3 within 0.1% of the Tiingo bar"
    ) in line
    tiingo = _verdicts(caplog, "recorded overnight line (tiingo)")[0]
    assert "no points recorded" in tiingo
    assert "tiingo bars SPY: night to 2026-12-09: overnight 3, break 1" in tiingo

    # Only once per night; and the line is pruned to the last two nights.
    caplog.clear()
    with caplog.at_level("INFO"):
        svc.run_once(
            fetch=_night_fetch(et(9, 1, 40)),
            now=et(9, 4, 30),
            tiingo_fetch=FakeTiingo(et(9, 4, 29)),
            tiingo_bars=bars,
            resolve_token=_token,
        )
    assert _verdicts(caplog, "recorded overnight line") == []
    assert len(bars_calls) == 1
    svc.run_once(fetch=_fetch, now=et(11, 10), resolve_token=_no_token)
    with ledger_session_scope() as s:
        assert "yahoo_quote" not in (svc._load(s).get("night_line") or {})


def test_each_run_logs_a_readable_verdict(
    api_client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    """The findings reach the server log, not only the config store (owner 2026-12-13)."""
    with ledger_session_scope() as s:
        seed_ledger(s)
    settings_service.set_many({svc.SETTING_EXTRA: "ERR"}, actor="test")
    night_run = datetime(2026, 12, 9, 3, 10, tzinfo=UTC)  # 22:10 ET, overnight
    with caplog.at_level("INFO"):
        svc.run_once(fetch=_fetch, now=night_run, resolve_token=_no_token)
    lines = _verdicts(caplog, "extended-hours verdict")
    assert len(lines) == 2
    line = lines[0]
    assert "phase=overnight" in line
    assert "yahoo bars 3/5: " in line
    assert "VTI 100.5@22:00" in line
    assert "yahoo quote 0/5" in line
    assert "QQQ -" in line
    assert "ERR - (error)" in line
    assert "daily rows dated after today: 0" in line
    assert lines[1].startswith("extended-hours verdict tiingo: phase=overnight, skipped")


def test_a_later_run_keeps_older_sightings(api_client: TestClient) -> None:
    with ledger_session_scope() as s:
        seed_ledger(s)
    svc.run_once(fetch=_fetch, now=NOW, resolve_token=_no_token)

    def quiet(_symbol: str) -> yfinance_probe.RawProbe:
        return yfinance_probe.RawProbe()

    svc.run_once(fetch=quiet, now=NOW + timedelta(hours=3), resolve_token=_no_token)
    rows = {
        r["symbol"]: r for r in api_client.get("/api/diagnostics/extended-hours").json()["rows"]
    }
    cell = rows["VTI"]["cells"]["overnight"]
    assert cell["seen"] is True
    assert cell["bars_latest"] == 0
    # ... and forgets them after eight days.
    svc.run_once(fetch=quiet, now=NOW + timedelta(days=9), resolve_token=_no_token)
    rows = {
        r["symbol"]: r for r in api_client.get("/api/diagnostics/extended-hours").json()["rows"]
    }
    assert rows["VTI"]["cells"]["overnight"]["seen"] is False


def test_run_now_is_accepted_then_rate_limited(
    api_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(yfinance_probe, "probe_symbol", _fetch)
    monkeypatch.setattr(svc, "_default_token", _no_token)
    res = api_client.post("/api/diagnostics/extended-hours/run")
    assert res.status_code == 202
    for thread in threading.enumerate():
        if thread.name == "inv-extended-probe":
            thread.join(timeout=30)
    assert api_client.get("/api/diagnostics/extended-hours").json()["last_run_trigger"] == "manual"
    again = api_client.post("/api/diagnostics/extended-hours/run")
    assert again.status_code == 429


def test_window_and_due() -> None:
    wed = datetime(2026, 12, 9, 7, 0, tzinfo=UTC)  # 02:00 ET Wednesday: around the clock
    sat = datetime(2026, 12, 12, 17, 0, tzinfo=UTC)
    sun_noon = datetime(2026, 12, 13, 17, 0, tzinfo=UTC)  # 12:00 ET
    sun_night = datetime(2026, 12, 13, 23, 30, tzinfo=UTC)  # 18:30 ET
    assert svc.in_window(wed)
    assert not svc.in_window(sat)
    assert not svc.in_window(sun_noon)
    assert svc.in_window(sun_night)
    assert svc.is_due(wed, interval_minutes=15, last=None)
    assert not svc.is_due(wed, interval_minutes=15, last=wed - timedelta(minutes=14))
    assert svc.is_due(wed, interval_minutes=15, last=wed - timedelta(minutes=15))
    assert not svc.is_due(sat, interval_minutes=15, last=None)
    # The light overnight sample: only in the night session.
    assert svc.sample_due(wed, overnight_minutes=5, last=wed - timedelta(minutes=5))
    assert not svc.sample_due(wed, overnight_minutes=5, last=wed - timedelta(minutes=4))
    assert not svc.sample_due(NOW, overnight_minutes=5, last=None)
