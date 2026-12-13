"""``/api/diagnostics/extended-hours``: the extended-hours data probe (7.5.0)."""

from __future__ import annotations

import threading
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from investment_dashboard.adapters import yfinance_probe
from investment_dashboard.db import ledger_session_scope
from investment_dashboard.domain.extended_hours_probe import Bar
from investment_dashboard.repositories import instruments_repo
from investment_dashboard.services import extended_hours_probe_service as svc
from investment_dashboard.services import settings_service

from ._seed import seed_ledger

NOW = datetime(2026, 12, 9, 15, 0, tzinfo=UTC)  # Wed 10:00 ET, regular session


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
    run = svc.run_once(fetch=_fetch, now=NOW)
    assert run is not None
    assert run["phase"] == "regular"

    body = api_client.get("/api/diagnostics/extended-hours").json()
    assert body["last_run_at"] == NOW.isoformat()
    assert body["interval_minutes"] == 15
    assert body["enabled"] is True
    rows = {r["symbol"]: r for r in body["rows"]}
    assert {"VTI", "BND", "ERR", "SPY", "QQQ"} <= set(rows)
    vti = rows["VTI"]["cells"]
    assert vti["overnight"]["seen"] is True
    assert vti["overnight"]["price"] == "100.5"
    assert vti["pre"]["seen"] is True
    assert vti["pre"]["source"] == "bar"
    assert vti["post"]["seen"] is False
    assert vti["post"]["last_time"] is None
    assert rows["QQQ"]["cells"]["overnight"]["seen"] is False
    assert rows["ERR"]["error"] == "probe: RuntimeError"
    assert body["summary"]["overnight"] == {"seen": 3, "probed": 5}
    assert body["summary"]["pre"] == {"seen": 4, "probed": 5}


def test_each_run_logs_a_readable_verdict(
    api_client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    """The findings reach the server log, not only the config store (owner 2026-12-13)."""
    with ledger_session_scope() as s:
        seed_ledger(s)
    settings_service.set_many({svc.SETTING_EXTRA: "ERR"}, actor="test")
    night_run = datetime(2026, 12, 9, 3, 10, tzinfo=UTC)  # 22:10 ET, overnight
    with caplog.at_level("INFO"):
        svc.run_once(fetch=_fetch, now=night_run)
    lines = [r.getMessage() for r in caplog.records if "extended-hours verdict" in r.getMessage()]
    assert len(lines) == 1
    line = lines[0]
    assert "phase=overnight" in line
    assert "VTI 100.5@22:00 bar" in line
    assert "QQQ -" in line
    assert "ERR - (error)" in line
    assert "daily rows dated after today: 0" in line


def test_a_later_run_keeps_older_sightings(api_client: TestClient) -> None:
    with ledger_session_scope() as s:
        seed_ledger(s)
    svc.run_once(fetch=_fetch, now=NOW)

    def quiet(_symbol: str) -> yfinance_probe.RawProbe:
        return yfinance_probe.RawProbe()

    svc.run_once(fetch=quiet, now=NOW + timedelta(hours=3))
    rows = {
        r["symbol"]: r for r in api_client.get("/api/diagnostics/extended-hours").json()["rows"]
    }
    cell = rows["VTI"]["cells"]["overnight"]
    assert cell["seen"] is True
    assert cell["bars_latest"] == 0
    # ... and forgets them after eight days.
    svc.run_once(fetch=quiet, now=NOW + timedelta(days=9))
    rows = {
        r["symbol"]: r for r in api_client.get("/api/diagnostics/extended-hours").json()["rows"]
    }
    assert rows["VTI"]["cells"]["overnight"]["seen"] is False


def test_run_now_is_accepted_then_rate_limited(
    api_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(yfinance_probe, "probe_symbol", _fetch)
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
