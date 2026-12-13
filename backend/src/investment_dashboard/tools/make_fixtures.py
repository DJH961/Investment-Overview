# ruff: noqa: PLC0415, PLR0915, PLR0911
"""``make_fixtures``: frozen API answers for the frontend fixture mode.

Builds a deliberately nasty, fully synthetic ledger in a temporary database,
asks the real FastAPI app for every GET the frontend makes (so the fixtures can
never drift from the read models) and writes one JSON file per data set:

* ``full.json``  - seven-figure totals, a very long instrument name, negative
  and tiny values, a NAV fund with an ETF twin, a EUR-native instrument, a
  stale price, an empty account.
* ``empty.json`` - a ledger with nothing in it (the empty states).
* ``nice.json``  - a plain book of about EUR 50k for the owner (``?fixtures=nice``).

The clock is frozen (2026-06-30 18:15 UTC, a Tuesday 14:15 New York, the US cash
session open, with a seeded intraday series, live quotes and FX samples) and the
output is normalised, so regenerating gives byte-identical files; CI relies on
that. The frontend shifts all dates to the browser's today when it serves them.

Run from ``backend/``::

    uv run python -m investment_dashboard.tools.make_fixtures ../frontend/src/fixtures/data

Everything here is invented: symbols are ``FAKE*``, amounts are random draws.
"""

from __future__ import annotations

import argparse
import contextlib
import datetime as _dt
import hashlib
import json
import os
import random
import re
import socket
import subprocess
import sys
import tempfile
from collections.abc import Callable, Iterator
from decimal import Decimal
from pathlib import Path
from typing import Any

#: The frozen "now". A Tuesday, 14:15 New York time (cash session open, 13:30 UTC open).
FROZEN_NOW = _dt.datetime(2026, 6, 30, 18, 15, tzinfo=_dt.UTC)
#: The regular-session open of that Tuesday (09:30 New York = 13:30 UTC, naive UTC).
SESSION_OPEN_UTC = _dt.datetime(2026, 6, 30, 13, 30)
FIRST_DAY = _dt.date(2023, 3, 1)
SEED = 20260630

D = Decimal

#: EUR/USD (USD per EUR). Yesterday's close, today's ECB fixing, the rate when the
#: session opened (last night: the euro gained) and the live spot now (the euro gave
#: some back during the session), so the market-hours and overnight legs differ in sign.
FX_PREV_CLOSE = D("1.1620")
FX_ECB_TODAY = D("1.1650")
FX_SESSION_OPEN = D("1.1662")
FX_LIVE_NOW = D("1.1641")
#: The live rate when the owner last looked (the Brief's "since" rate): the euro
#: has gained since, so the Brief shows a currency effect in both views.
FX_LAST_VISIT = D("1.1590")
#: The risk-free rate (the ^IRX 13-week T-bill yield, 3.732 % as Yahoo's float32 close,
#: divided by 100), stored as freshly fetched at FROZEN_NOW so the app never asks Yahoo
#: for it. The committed fixtures were recorded with exactly this value, so Sharpe,
#: Sortino and alpha keep their numbers.
RISK_FREE_RATE = "0.037320001125335693"
#: Today's moves per instrument (fraction of yesterday's close): blue and orange both show.
DAY_MOVES = {
    "FAKEL": D("0.0085"),
    "FAKEB": D("-0.0035"),
    "FAKEG": D("0.0240"),
}
#: Intraday wobble (fraction of price) around each straight line to today's last price.
DAY_VOL = {
    "FAKEL": 0.0030,
    "FAKEB": 0.0012,
    "FAKEG": 0.0075,
}
SAMPLE_MINUTES = 5
_REAL_DATETIME = _dt.datetime
_REAL_DATE = _dt.date

#: Path (and query) of every GET the frontend makes, in a stable order.
GRAPH_RANGES = ("1d", "1w", "1m", "3m", "6m", "ytd", "1y", "all")
HISTORY_RANGES = ("1m", "3m", "6m", "ytd", "1y", "all")
#: The Currency page chart's ranges (``api/schemas/currency_rate.RateRange``).
RATE_RANGES = ("1d", "1w", "1m", "3m", "ytd", "1y", "all", "5y", "10y", "max")
# The Effect endpoint uses a shorter horizon set than the rate chart / Dollar view.
EFFECT_RANGES = ("1d", "1w", "1m", "3m", "ytd", "1y", "3y", "5y", "10y", "all", "max")
GET_ENDPOINTS: tuple[str, ...] = (
    "/api/auth/me",
    "/api/auth/passkeys",
    "/api/health",
    "/api/diagnostics/status",
    "/api/diagnostics",
    "/api/diagnostics/share-counts",
    "/api/live?since=0",
    "/api/overview/both",
    *(f"/api/graphs/{r}/both" for r in GRAPH_RANGES),
    "/api/holdings/both",
    "/api/holdings/both?group_by=none",
    "/api/holdings/both?group_by=category",
    "/api/holdings/both?group_by=account",
    "/api/holdings/both?group_by=asset_class",
    "/api/holdings/both?group_by=currency",
    "/api/periods/monthly/both?fill_gaps=true",
    "/api/periods/yearly/both",
    "/api/allocations/both",
    "/api/analytics/both?lookback_days=365",
    "/api/analytics/both?lookback_days=90",
    "/api/calculator/both",
    "/api/deposits/both",
    "/api/deposits/dividends/both",
    "/api/currency/both",
    # v7.2 Currency page sections
    *(f"/api/currency/rate-history?range={r}" for r in RATE_RANGES),
    *(f"/api/currency/effect/both?range={r}" for r in EFFECT_RANGES),
    *(f"/api/currency/dollar/both?range={r}" for r in RATE_RANGES),
    "/api/currency/scenarios/both",
    *(f"/api/currency/scenarios/both?range={r}" for r in dict.fromkeys((*RATE_RANGES, "all"))),
    "/api/brief",
    "/api/accounts",
    "/api/instruments",
    "/api/transactions?limit=50&offset=0&sort=date&order=desc&hide_sweeps=true",
    "/api/transactions/all",
    "/api/fx-conversions",
    "/api/fx-conversions/pool",
    *(f"/api/fx-conversions/costs?range={r}" for r in RATE_RANGES),
    "/api/fx-conversions/reference?date=2026-06-26",
    # v7.3 recurring plans (P14)
    "/api/recurring/plans",
    "/api/recurring/estimates",
    "/api/recurring/suggestions",
    # The setup flow's defaults, one exact answer per query the wizard sends: the plain run
    # (monthly conversion -> monthly deposit -> weekly buys) ...
    "/api/recurring/setup-plan?eur_amount=250&provider=revolut&conversion_unit=months&conversion_every=1&deposit_unit=months&deposit_every=1",
    "/api/recurring/setup-plan?buy_total_usd=2750&account_id=1&deposit_unit=months&deposit_every=1&buy_unit=weeks&buy_every=1",
    # ... and mixed cadences (monthly conversion -> deposit every 2 weeks -> weekly buys).
    "/api/recurring/setup-plan?eur_amount=250&provider=revolut&conversion_unit=months&conversion_every=1&deposit_unit=weeks&deposit_every=2",
    "/api/recurring/setup-plan?buy_total_usd=134&account_id=1&deposit_unit=weeks&deposit_every=2&buy_unit=weeks&buy_every=1",
    "/api/onboarding",
    "/api/refresh/status",
    "/api/settings",
    "/api/settings/schema",
    "/api/settings/values",
    "/api/settings/history",
    "/api/settings/export",
    "/api/system",
    "/api/imports/brokers",
    "/api/imports/batches?limit=20",
    "/api/maintenance/jobs",
    "/api/maintenance/scheduler",
    "/api/maintenance/backups",
    "/api/maintenance/tiingo",
    "/api/maintenance/twins",
    "/api/maintenance/prices/anomalies",
    "/api/maintenance/logs?source=main",
)

#: POST bodies the frontend sends for read-like calls.
POST_ENDPOINTS: tuple[tuple[str, dict[str, Any]], ...] = ()


# -- frozen clock ----------------------------------------------------------------


def _freeze_clock() -> Callable[[], None]:
    """Make ``datetime.now()`` / ``date.today()`` return :data:`FROZEN_NOW`.

    Every ``investment_dashboard`` module that did ``from datetime import ...`` is
    re-pointed at subclasses whose ``now``/``today`` are fixed, and whose
    ``isinstance`` checks still accept real ``date``/``datetime`` objects.
    """

    class _DateMeta(type):
        def __instancecheck__(cls, obj: object) -> bool:
            return isinstance(obj, _REAL_DATE)

        def __subclasscheck__(cls, sub: type) -> bool:
            return issubclass(sub, _REAL_DATE)

    class _DatetimeMeta(type):
        def __instancecheck__(cls, obj: object) -> bool:
            return isinstance(obj, _REAL_DATETIME)

        def __subclasscheck__(cls, sub: type) -> bool:
            return issubclass(sub, _REAL_DATETIME)

    class FrozenDate(_REAL_DATE, metaclass=_DateMeta):
        @classmethod
        def today(cls) -> _dt.date:  # type: ignore[override]
            return FROZEN_NOW.date()

        # FastAPI >= 0.16x builds response models lazily, after the clock is frozen, so a
        # schema module's ``date`` annotation resolves to this class: validate it as a date.
        @classmethod
        def __get_pydantic_core_schema__(cls, _source: Any, handler: Any) -> Any:
            return handler.generate_schema(_REAL_DATE)

    class FrozenDatetime(_REAL_DATETIME, metaclass=_DatetimeMeta):
        @classmethod
        def now(cls, tz: _dt.tzinfo | None = None) -> _dt.datetime:  # type: ignore[override]
            if tz is None:
                return FROZEN_NOW.replace(tzinfo=None)
            return FROZEN_NOW.astimezone(tz)

        @classmethod
        def utcnow(cls) -> _dt.datetime:  # type: ignore[override]
            return FROZEN_NOW.replace(tzinfo=None)

        @classmethod
        def today(cls) -> _dt.datetime:  # type: ignore[override]
            return FROZEN_NOW.replace(tzinfo=None)

        @classmethod
        def __get_pydantic_core_schema__(cls, _source: Any, handler: Any) -> Any:
            return handler.generate_schema(_REAL_DATETIME)

    patched: list[tuple[Any, str, Any]] = []
    for name, module in list(sys.modules.items()):
        if not name.startswith("investment_dashboard") or module is None or name == __name__:
            continue
        for attr, value in list(vars(module).items()):
            if value is _REAL_DATETIME:
                patched.append((module, attr, value))
                setattr(module, attr, FrozenDatetime)
            elif value is _REAL_DATE:
                patched.append((module, attr, value))
                setattr(module, attr, FrozenDate)

    def restore() -> None:
        for module, attr, value in patched:
            setattr(module, attr, value)

    return restore


# -- hermetic run ------------------------------------------------------------------

#: Every non-loopback connection attempt seen during a build (must stay empty).
NETWORK_ATTEMPTS: list[str] = []
#: Every Yahoo (curl_cffi) request the app made during a build. None is sent: each one
#: fails in-process as an offline Yahoo would, which is what the real Yahoo answers for
#: the ``FAKE*`` symbols too (the 1W graph asks for twin bars, for example), so the output
#: never depends on the host's network. Kept for inspection; not an error.
YAHOO_REFUSED: list[str] = []


def _is_loopback(host: object) -> bool:
    text = str(host)
    return text in {"", "localhost", "::1"} or text.startswith("127.")


@contextlib.contextmanager
def _no_network() -> Iterator[None]:
    """Refuse every non-loopback connection and name lookup, and record the attempt.

    The TestClient talks to the app in-process; nothing here needs a real network.
    Loopback stays open because asyncio's self-pipe on Windows is a local socket pair.
    """
    real_connect = socket.socket.connect
    real_connect_ex = socket.socket.connect_ex
    real_getaddrinfo = socket.getaddrinfo
    real_create = socket.create_connection

    def _deny(what: str, target: object) -> None:
        NETWORK_ATTEMPTS.append(f"{what} {target}")
        raise OSError(f"make_fixtures is hermetic: {what} {target} blocked")

    def connect(self: socket.socket, address: Any) -> None:
        host = address[0] if isinstance(address, tuple) and address else address
        if not _is_loopback(host):
            _deny("connect", address)
        return real_connect(self, address)

    def connect_ex(self: socket.socket, address: Any) -> int:
        host = address[0] if isinstance(address, tuple) and address else address
        if not _is_loopback(host):
            _deny("connect_ex", address)
        return real_connect_ex(self, address)

    def getaddrinfo(host: Any, *args: Any, **kwargs: Any) -> Any:
        if not _is_loopback(host):
            _deny("lookup", host)
        return real_getaddrinfo(host, *args, **kwargs)

    def create_connection(address: Any, *args: Any, **kwargs: Any) -> socket.socket:
        if not _is_loopback(address[0]):
            _deny("connect", address)
        return real_create(address, *args, **kwargs)

    # yfinance talks HTTP through curl_cffi, whose libcurl opens its own C sockets and
    # never passes the Python socket patches above (so earlier builds really asked Yahoo,
    # e.g. for ^IRX). Refuse its requests at the session: none leaves the process.
    def _refuse_yahoo(method: Any, url: Any) -> None:
        YAHOO_REFUSED.append(f"{method} {url}")
        raise OSError(f"make_fixtures is hermetic: {method} {url} not sent")

    curl_patched: list[tuple[Any, Any]] = []
    with contextlib.suppress(ImportError):
        from curl_cffi import requests as curl_requests

        def _curl_request(self: Any, method: Any, url: Any, *args: Any, **kwargs: Any) -> Any:
            _refuse_yahoo(method, url)

        async def _curl_request_async(
            self: Any, method: Any, url: Any, *args: Any, **kwargs: Any
        ) -> Any:
            _refuse_yahoo(method, url)

        for cls, fake in (
            (curl_requests.Session, _curl_request),
            (curl_requests.AsyncSession, _curl_request_async),
        ):
            curl_patched.append((cls, cls.request))
            setattr(cls, "request", fake)  # noqa: B010 - patching a class method

    socket.socket.connect = connect  # type: ignore[method-assign,assignment]
    socket.socket.connect_ex = connect_ex  # type: ignore[method-assign,assignment]
    socket.getaddrinfo = getaddrinfo  # type: ignore[assignment]
    socket.create_connection = create_connection  # type: ignore[assignment]
    try:
        yield
    finally:
        for cls, real in curl_patched:
            setattr(cls, "request", real)  # noqa: B010 - restoring it
        socket.socket.connect = real_connect  # type: ignore[method-assign]
        socket.socket.connect_ex = real_connect_ex  # type: ignore[method-assign]
        socket.getaddrinfo = real_getaddrinfo
        socket.create_connection = real_create


@contextlib.contextmanager
def _clean_environment() -> Iterator[None]:
    """No app settings, tokens or OS keyring from the machine the generator runs on."""
    saved = dict(os.environ)
    for key in list(os.environ):
        if key.startswith("INV_DASHBOARD_") or "TIINGO" in key.upper():
            del os.environ[key]
    from investment_dashboard.storage import encryption

    real_get = encryption._keyring_get
    encryption._keyring_get = lambda _username: None  # type: ignore[assignment]
    try:
        yield
    finally:
        encryption._keyring_get = real_get  # type: ignore[assignment]
        os.environ.clear()
        os.environ.update(saved)


@contextlib.contextmanager
def _pinned_host() -> Iterator[None]:
    """Hide what differs between machines: the memory probe and the local timezone.

    * The memory probe reads ``/proc`` (Linux only) and changes on every run.
    * The ``"Local"`` display timezone follows the host's zone; pin it to UTC.
    """
    from investment_dashboard.services import diagnostics_service, timezone_service

    real_memory = diagnostics_service.memory_usage
    real_local = timezone_service._local_tzinfo
    diagnostics_service.memory_usage = lambda status_path=None: None  # type: ignore[assignment]
    timezone_service._local_tzinfo = lambda: _dt.UTC  # type: ignore[assignment]
    try:
        yield
    finally:
        diagnostics_service.memory_usage = real_memory  # type: ignore[assignment]
        timezone_service._local_tzinfo = real_local  # type: ignore[assignment]


def _import_backend_modules() -> None:
    """Import every non-UI backend module now, so the clock freeze reaches all of them.

    Some services are only imported lazily (inside a function) and would otherwise
    keep the real clock, e.g. the provider budget that resets on the real hour.
    """
    import importlib
    import pkgutil

    for package in ("domain", "adapters", "repositories", "services", "readmodels", "api"):
        pkg = importlib.import_module(f"investment_dashboard.{package}")
        for info in pkgutil.walk_packages(pkg.__path__, f"investment_dashboard.{package}."):
            importlib.import_module(info.name)


def _reset_process_state() -> None:
    """Forget everything earlier work in this process left in module-level state."""
    from investment_dashboard.adapters import provider_status
    from investment_dashboard.services import (
        feed_stall_service,
        fetch_report,
        fx_service,
        intraday_snapshots_service,
        live_state,
        read_cache,
        refresh_status,
        runtime_status,
        settings_service,
    )

    provider_status.reset()
    live_state.reset()
    feed_stall_service.reset()
    fetch_report.clear()
    refresh_status.reset()
    runtime_status.reset()
    fx_service.clear_live_spot()
    with read_cache._lock:
        read_cache._entries.clear()
        read_cache._inflight.clear()
        for dep in read_cache._gens:
            read_cache._gens[dep] = 0
    settings_service._cache.update({"version": -1, "loaded_at": 0.0, "raw": {}})
    intraday_snapshots_service._week_attempts.clear()
    intraday_snapshots_service._year_attempts.clear()


def _seed_provider_state(session: Any) -> None:
    """Pin the provider budget, last-call status and risk-free rate (no real call ran)."""
    from investment_dashboard.adapters import provider_status
    from investment_dashboard.repositories import tiingo_state_repo
    from investment_dashboard.services import app_config_service, risk_free_service

    # A fresh cached rate: get_risk_free_rate() then never calls yfinance for ^IRX.
    app_config_service.set_value(session, risk_free_service.KEY_VALUE, RISK_FREE_RATE)
    app_config_service.set_value(session, risk_free_service.KEY_FETCHED_AT, FROZEN_NOW.isoformat())
    now = FROZEN_NOW.replace(tzinfo=None)
    state = tiingo_state_repo.TiingoDesktopState(
        hour_stamp=now, hour_used=3, day_stamp=now, day_used=41
    )
    tiingo_state_repo.save(session, state)
    for provider, message in (
        ("tiingo", "IEX FAKEL 390 intraday bar(s) 2026-06-30..2026-06-30"),
        ("yfinance", "FAKEL 5 daily bar(s)"),
        ("frankfurter", "EUR/USD 1 rate(s)"),
    ):
        event = provider_status.StatusEvent(
            provider=provider, status="ok", message=message, at=FROZEN_NOW
        )
        provider_status._latest[provider] = event
        provider_status._log.append(event)


# -- the synthetic ledger ---------------------------------------------------------


def _weekdays(start: _dt.date, end: _dt.date) -> list[_dt.date]:
    out: list[_dt.date] = []
    day = start
    while day <= end:
        if day.weekday() < 5:
            out.append(day)
        day += _dt.timedelta(days=1)
    return out


def _walk(
    rng: random.Random, days: list[_dt.date], start: Decimal, end: Decimal, vol: float
) -> dict[_dt.date, Decimal]:
    """A seeded random walk that is bridged to land exactly on ``end``."""
    steps = len(days) - 1
    value = float(start)
    raw: list[float] = [value]
    for _ in range(steps):
        value = max(value * (1 + rng.gauss(0, vol)), 0.0001)
        raw.append(value)
    out: dict[_dt.date, Decimal] = {}
    for i, day in enumerate(days):
        # Linear bridge so the last point is exactly `end` whatever the draws were.
        shift = (float(end) - raw[-1]) * (i / max(steps, 1))
        out[day] = max(D(str(round(raw[i] + shift, 6))), D("0.0001"))
    out[days[-1]] = end
    return out


def seed_full(session: Any) -> None:
    """Insert the nasty ledger (see module docstring)."""
    from investment_dashboard.models import Transaction
    from investment_dashboard.repositories import (
        accounts_repo,
        fx_repo,
        instrument_overrides_repo,
        instruments_repo,
        intraday_repo,
        prices_repo,
    )
    from investment_dashboard.services import brief_service

    rng = random.Random(SEED)
    today = FROZEN_NOW.date()
    days = _weekdays(FIRST_DAY - _dt.timedelta(days=3), today)

    fx = _walk(
        rng, _weekdays(FIRST_DAY - _dt.timedelta(days=3), today), D("1.07"), D("1.1650"), 0.002
    )
    # The last two daily fixings are pinned (they anchor the open-session story):
    # EUR/USD closed yesterday at 1.1620, today's ECB fixing is 1.1650.
    fx[today - _dt.timedelta(days=1)] = FX_PREV_CLOSE
    fx[today] = FX_ECB_TODAY
    fx_repo.upsert_rates(session, fx)

    long_name = (
        "Fakeland Total World All-Capitalisation Diversified Index Exchange Traded Fund "
        "Accumulating Class USD Hedged (Synthetic Fixture Holding With An Absurdly Long Name)"
    )
    inst = {
        "FAKEL": instruments_repo.get_or_create(
            session, symbol="FAKEL", name=long_name, asset_class="etf", expense_ratio=D("0.0003")
        ),
        "FAKEB": instruments_repo.get_or_create(
            session, symbol="FAKEB", name="Fake Aggregate Bond ETF", asset_class="etf"
        ),
        "FAKET": instruments_repo.get_or_create(
            session, symbol="FAKET", name="Fake Micro Cap Dust", asset_class="stock"
        ),
        "FAKENX": instruments_repo.get_or_create(
            session,
            symbol="FAKENX",
            name="Fake Institutional NAV Index Fund",
            asset_class="mutual_fund",
        ),
        "FAKEG": instruments_repo.get_or_create(
            session, symbol="FAKEG", name="Fake Growth Corp", asset_class="stock"
        ),
    }
    categories = {
        "FAKEL": "Global Stocks",
        "FAKEB": "Bonds",
        "FAKET": "Speculative",
        "FAKENX": "US Stocks",
        "FAKEG": "US Stocks",
    }
    for sym, cat in categories.items():
        instrument_overrides_repo.set_category(session, inst[sym].id, cat)
    instrument_overrides_repo.upsert(session, inst["FAKENX"].id, intraday_twin="FAKEL")

    # Price paths: (start, end, volatility, last priced day offset from today).
    paths = {
        "FAKEL": (D("118.40"), D("262.35"), 0.009, 0),
        "FAKEB": (D("81.20"), D("62.10"), 0.004, 0),  # a loser
        "FAKET": (D("0.0450"), D("0.0213"), 0.03, 12),  # tiny and stale
        "FAKENX": (D("94.10"), D("171.82"), 0.008, 1),  # NAV: yesterday's close only
        "FAKEG": (D("27.10"), D("83.40"), 0.02, 0),
    }
    walks: dict[str, dict[_dt.date, Decimal]] = {}
    for sym, (start, end, vol, lag) in paths.items():
        last = max(d for d in days if d <= today - _dt.timedelta(days=lag))
        series_days = [d for d in days if d <= last]
        walks[sym] = _walk(rng, series_days, start, end, vol)
        prices_repo.upsert_closes(session, inst[sym].id, walks[sym])

    # The brokerage account's core (settlement) fund: constant $1.00 NAV, so a recurring buy
    # shows its est. money-market draw. The retirement account has none (the plan note shows).
    inst["FAKEMM"] = instruments_repo.get_or_create(
        session,
        symbol="FAKEMM",
        name="Fake Money Market Settlement Fund",
        asset_class="mutual_fund",
    )
    prices_repo.upsert_closes(session, inst["FAKEMM"].id, {d: D("1") for d in days})
    instrument_overrides_repo.set_category(session, inst["FAKEMM"].id, "Bonds")

    # The default market benchmark (not held), so "Vs market", beta and alpha have a
    # series to compare with: it follows the world fund with its own noise and a lower
    # level, like a real index ETF would. Its own generator keeps the draws above unchanged.
    benchmark = instruments_repo.get_or_create(
        session, symbol="VT", asset_class="etf", native_currency="USD"
    )
    bench_rng = random.Random(SEED + 1)
    drift = 1.0
    bench: dict[_dt.date, Decimal] = {}
    for day, close in walks["FAKEL"].items():
        drift *= 1 + bench_rng.gauss(-0.0002, 0.003)
        bench[day] = D(str(round(float(close) * 0.45 * drift, 4)))
    prices_repo.upsert_closes(session, benchmark.id, bench)

    brokerage = accounts_repo.create_account(
        session,
        broker="fidelity",
        account_label="Main Brokerage Account With A Rather Long Label For Overflow Testing",
        native_currency="USD",
        account_type="brokerage",
    )
    retirement = accounts_repo.create_account(
        session,
        broker="vanguard",
        account_label="Retirement",
        native_currency="USD",
        account_type="brokerage",
    )
    accounts_repo.create_account(
        session,
        broker="fidelity",
        account_label="Empty Account",
        native_currency="USD",
        account_type="brokerage",
    )

    def rate_on(day: _dt.date) -> Decimal:
        while day not in fx:
            day -= _dt.timedelta(days=1)
        return fx[day]

    def legs(day: _dt.date, native: Decimal, currency: str) -> dict[str, Decimal]:
        # P19: only the native amount is stored; EUR/USD are derived when read.
        del day, currency
        # A sub-cent buy is 0, never -0 (a float -0.0 prints "-0.000000" on newer SQLCipher).
        return {"net_native": native.copy_abs() if native == 0 else native}

    rows: list[Transaction] = []

    def add(
        account: Any, day: _dt.date, kind: str, native: str, currency: str = "USD", **extra: object
    ) -> None:
        # An explicit stamp (the DB default would be the real clock, not the frozen one).
        extra.setdefault("created_at", _dt.datetime.combine(day, _dt.time(12, 0)))
        rows.append(
            Transaction(
                account_id=account.id,
                date=day,
                kind=kind,
                source="manual",
                **legs(day, D(native), currency),
                **extra,
            )
        )

    def px(sym: str, day: _dt.date) -> Decimal:
        return D(str(prices_repo_close(session, inst[sym].id, day)))

    def buy(account: Any, sym: str, day: _dt.date, qty: str, currency: str = "USD") -> None:
        price = px(sym, day)
        amount = (D(qty) * price).quantize(D("0.01"))
        add(
            account,
            day,
            "buy",
            f"-{amount}",
            currency,
            instrument_id=inst[sym].id,
            quantity=D(qty),
            price_native=price,
            gross_native=amount,
        )

    d0 = _dt.date(2023, 3, 1)
    add(brokerage, d0, "deposit", "900000.00")
    add(retirement, d0, "deposit", "180000.00")
    buy(brokerage, "FAKEMM", d0 + _dt.timedelta(days=1), "5000")
    buy(brokerage, "FAKEL", _dt.date(2023, 3, 2), "4000")
    buy(brokerage, "FAKEL", _dt.date(2024, 1, 16), "250.5")
    buy(brokerage, "FAKEB", _dt.date(2023, 3, 6), "1500")
    buy(brokerage, "FAKEG", _dt.date(2023, 9, 12), "400")
    buy(brokerage, "FAKET", _dt.date(2024, 5, 7), "0.00031")  # tiny
    buy(retirement, "FAKENX", _dt.date(2023, 3, 3), "800")
    buy(retirement, "FAKEL", _dt.date(2023, 3, 8), "120")
    add(brokerage, _dt.date(2025, 2, 3), "deposit", "75000.00")
    buy(brokerage, "FAKEG", _dt.date(2025, 2, 4), "200")
    sell_price = px("FAKEG", _dt.date(2025, 11, 12))
    add(
        brokerage,
        _dt.date(2025, 11, 12),
        "sell",
        f"{(D('150') * sell_price).quantize(D('0.01'))}",
        instrument_id=inst["FAKEG"].id,
        quantity=D("150"),
        price_native=sell_price,
    )
    add(brokerage, _dt.date(2025, 12, 1), "withdrawal", "-12500.00")
    for year, month in (
        (2023, 6),
        (2023, 12),
        (2024, 6),
        (2024, 12),
        (2025, 6),
        (2025, 12),
        (2026, 6),
    ):
        day = _dt.date(year, month, 20)
        add(brokerage, day, "dividend_cash", "1843.27", instrument_id=inst["FAKEL"].id)
    add(brokerage, _dt.date(2024, 8, 14), "fee", "-0.01")
    add(retirement, _dt.date(2024, 9, 2), "interest", "3.07")
    # Booked since the owner last looked (the Brief lists these): yesterday afternoon.
    seen = _dt.date(2026, 6, 29)
    add(
        brokerage,
        seen,
        "dividend_cash",
        "312.50",
        instrument_id=inst["FAKEB"].id,
        created_at=_dt.datetime(2026, 6, 29, 21, 30),
    )
    add(retirement, seen, "interest", "5.42", created_at=_dt.datetime(2026, 6, 29, 21, 32))
    # 7.3 conversions: recent monthly top-ups, so the matching shows every status.
    top_ups = {
        "apr": _dt.date(2026, 4, 7),
        "may": _dt.date(2026, 5, 5),
        "jun": _dt.date(2026, 6, 2),
    }
    add(brokerage, top_ups["apr"], "deposit", "3000.00")
    add(brokerage, top_ups["may"], "deposit", "2500.00")
    add(brokerage, top_ups["jun"], "deposit", "4000.00")
    _seed_recurring(
        session,
        rows,
        add,
        brokerage,
        inst["FAKEL"],
        inst["FAKEMM"],
        inst["FAKEB"],
        retirement,
        px,
        rate_on,
    )
    for day, usd in _history_plan()[0]:
        add(brokerage, day, "deposit", usd)
    session.add_all(rows)
    session.flush()
    _seed_conversions(session, rows, rate_on, top_ups)
    # The owner last had the app open on Thursday just after the close (three sessions
    # ago): the Brief's window is the absence since, and the rate then is the intraday
    # sample stored 5 minutes before that last visible read. The sample carries the
    # intraday-priced holdings' value as of that Thursday's close.
    from investment_dashboard.services import intraday_snapshots_service, positions_service

    previous_seen = _dt.datetime(2026, 6, 25, 21, 0, tzinfo=_dt.UTC)
    brief_service._store(session, brief_service.FROM_KEY, previous_seen)
    brief_service._store(session, brief_service.START_KEY, FROZEN_NOW)
    brief_service._store(session, brief_service.SEEN_KEY, FROZEN_NOW)
    then = positions_service.compute_positions(session, as_of=previous_seen.date())
    usd_then = intraday_snapshots_service.market_value_usd(then, FX_LAST_VISIT)
    assert usd_then is not None
    intraday_repo.insert_sample(
        session,
        (previous_seen - _dt.timedelta(minutes=5)).replace(tzinfo=None),
        usd_then / FX_LAST_VISIT,
        fx_eur_usd=FX_LAST_VISIT,
        market_value_usd=usd_then,
    )
    _seed_open_session(session, inst, today)


def _seed_recurring(
    session: Any,
    rows: list[Any],
    add: Callable[..., None],
    account: Any,
    instrument: Any,
    fund: Any,
    second: Any,
    no_fund_account: Any,
    px: Callable[[str, _dt.date], Decimal],
    rate_on: Callable[[_dt.date], Decimal],
) -> None:
    """Recurring plans with est. rows so every state shows (7.3, P14).

    * A monthly $200 buy plan (25th): April is settled, May and June are est. (the 25th
      rolls to the next session: Saturday, Memorial Day).
    * A monthly EUR 1,000 conversion plan with Wise (28th): June (a Sunday) is est., the
      rate 0.4 % below the last fixing, fee 2.50. Dated after every deposit so the
      matching story of the real conversions stays as it is.
    * A paused weekly buy plan with no rows, and an ended conversion plan.
    """
    from investment_dashboard.domain import recurrence
    from investment_dashboard.models import (
        FxConversion,
        RecurringPlan,
        RecurringPlanLeg,
        RecurringSkip,
    )

    today = FROZEN_NOW.date()
    buy_plan = RecurringPlan(
        kind="buy",
        unit="months",
        every=1,
        anchor=25,
        start_date=_dt.date(2026, 4, 25),
        generated_through=_dt.date(2026, 6, 25),
        account_id=account.id,
        buy_time="10:30",
        created_at=_dt.datetime(2026, 4, 20, 9, 0),
    )
    conv_plan = RecurringPlan(
        kind="conversion",
        unit="months",
        every=1,
        anchor=28,
        start_date=_dt.date(2026, 6, 1),
        generated_through=_dt.date(2026, 6, 28),
        amount=D("1000"),
        provider="wise",
        expected_fee=D("2.50"),
        created_at=_dt.datetime(2026, 5, 10, 9, 0),
    )
    paused = RecurringPlan(
        kind="buy",
        unit="weeks",
        every=2,
        anchor=0,
        start_date=_dt.date(2026, 3, 2),
        generated_through=today - _dt.timedelta(days=1),
        paused=True,
        account_id=no_fund_account.id,
        created_at=_dt.datetime(2026, 3, 1, 9, 0),
    )
    ended = RecurringPlan(
        kind="conversion",
        unit="days",
        every=30,
        start_date=_dt.date(2026, 1, 1),
        end_date=_dt.date(2026, 3, 1),
        generated_through=_dt.date(2026, 3, 1),
        amount=D("500"),
        provider="revolut",
        created_at=_dt.datetime(2025, 12, 28, 9, 0),
    )
    deposit_plan = RecurringPlan(
        kind="deposit",
        unit="months",
        every=1,
        anchor=5,
        start_date=_dt.date(2026, 4, 5),
        generated_through=_dt.date(2026, 6, 5),
        account_id=account.id,
        amount=D("3000"),
        created_at=_dt.datetime(2026, 4, 1, 9, 0),
    )
    session.add_all([buy_plan, conv_plan, paused, ended, deposit_plan])
    session.flush()
    # One automatic investment buying two holdings at once (a leg each), per due date.
    legs = [
        RecurringPlanLeg(
            plan_id=buy_plan.id, instrument_id=instrument.id, amount=D("200"), position=0
        ),
        RecurringPlanLeg(plan_id=buy_plan.id, instrument_id=second.id, amount=D("100"), position=1),
        RecurringPlanLeg(
            plan_id=paused.id, instrument_id=instrument.id, shares=D("1.5"), position=0
        ),
    ]
    session.add_all(legs)
    session.flush()
    for due, est in (
        (_dt.date(2026, 4, 25), False),
        (_dt.date(2026, 5, 25), True),
        (_dt.date(2026, 6, 25), True),
    ):
        day = recurrence.roll_to_session(due)
        for leg, holding in ((legs[0], instrument), (legs[1], second)):
            amount = leg.amount
            price = px(holding.symbol, day)
            qty = (amount / price).quantize(D("0.0001"))
            tag = f"manual:plan-{due.isoformat()}-{holding.symbol}"
            add(
                account,
                day,
                "buy",
                f"-{amount:.2f}",
                instrument_id=holding.id,
                quantity=qty,
                price_native=price,
                gross_native=amount,
                fees_native=D("0"),
                estimate_plan_id=buy_plan.id,
                estimate_due_date=due,
                estimate_leg_id=leg.id,
                is_estimate=est,
                # May was priced at the plan's time, June fell back to the close.
                estimate_price_time="10:30" if est and due.month == 5 else None,
                external_id=tag,
            )
            # The core-fund draw, in the shape a broker import gives a real buy.
            add(
                account,
                day,
                "sell",
                f"{amount:.2f}",
                instrument_id=fund.id,
                quantity=-amount,
                price_native=D("1"),
                is_estimate=est,
                external_id=f"{tag}:vmfxx",
            )
    # The deposit plan's June run is an unconfirmed estimate (with its core-fund leg); May was
    # marked "didn't happen" (7.5.0).
    dep_day = _dt.date(2026, 6, 5)
    dep_tag = f"manual:plan-deposit-{dep_day.isoformat()}"
    add(
        account,
        dep_day,
        "deposit",
        "3000.00",
        estimate_plan_id=deposit_plan.id,
        estimate_due_date=dep_day,
        is_estimate=True,
        external_id=dep_tag,
    )
    add(
        account,
        dep_day,
        "buy",
        "-3000.00",
        instrument_id=fund.id,
        quantity=D("3000"),
        price_native=D("1"),
        is_estimate=True,
        external_id=f"{dep_tag}:vmfxx",
    )
    session.add(RecurringSkip(plan_id=deposit_plan.id, due_date=_dt.date(2026, 5, 5)))
    # A recent rhythm for "Set up your routine" to suggest from: a EUR 250 Revolut conversion on
    # the 14th of each month, and weekly Monday buys of two funds (all real, settled rows).
    for month in (3, 4, 5, 6):
        day = _dt.date(2026, month, 14)
        session.add(
            FxConversion(
                date=day,
                eur_sent=D("250.00"),
                usd_received=(D("250") * rate_on(day) * D("0.996")).quantize(D("0.01")),
                provider="revolut",
                created_at=_dt.datetime.combine(day, _dt.time(9, 0)),
                updated_at=_dt.datetime.combine(day, _dt.time(9, 0)),
            )
        )
    monday = _dt.date(2026, 4, 27)
    while monday <= _dt.date(2026, 6, 22):
        for holding, amount in ((instrument, D("200")), (second, D("100"))):
            price = px(holding.symbol, monday)
            add(
                account,
                monday,
                "buy",
                f"-{amount:.2f}",
                instrument_id=holding.id,
                quantity=(amount / price).quantize(D("0.0001")),
                price_native=price,
                gross_native=amount,
                fees_native=D("0"),
            )
        monday += _dt.timedelta(days=7)
    for due in (_dt.date(2026, 6, 28),):  # a Sunday: the Friday fixing applies
        rate = rate_on(due) * D("0.996")
        session.add(
            FxConversion(
                date=due,
                eur_sent=D("1000.00"),
                usd_received=(D("1000") * rate).quantize(D("0.01")),
                fees_eur=D("2.50"),
                provider="wise",
                estimate_plan_id=conv_plan.id,
                estimate_due_date=due,
                is_estimate=True,
                created_at=_dt.datetime.combine(due, _dt.time(22, 0)),
                updated_at=_dt.datetime.combine(due, _dt.time(22, 0)),
            )
        )


def _history_plan() -> tuple[
    list[tuple[_dt.date, str]], list[tuple[_dt.date, str, str, str | None]]
]:
    """A deterministic three-year top-up history: ``(deposits, conversions)``.

    One monthly USD top-up from April 2023 to March 2026, paid for the way a retail
    saver does it: usually one Wise or Revolut conversion a couple of days before (matched),
    sometimes one that is a fifth short (partly matched), sometimes two halves (two slices),
    sometimes none (ECB only), plus a few conversions made ahead of time that wait in the pool.
    About fifty conversions, so the Conversions page shows what hundreds look like.
    """
    rng = random.Random(SEED + 11)
    deposits: list[tuple[_dt.date, str]] = []
    conversions: list[tuple[_dt.date, str, str, str | None]] = []
    providers = ("wise", "revolut")
    for n in range(36):
        month = 3 + n  # April 2023 is the 4th month of 2023
        year, m0 = 2023 + month // 12, month % 12
        day = _dt.date(year, m0 + 1, rng.choice((3, 4, 5, 6)))
        usd = rng.choice((1000, 1500, 2000, 2500, 3000))
        deposits.append((day, f"{usd}.00"))
        lead = _dt.timedelta(days=rng.choice((1, 2, 3)))
        provider = providers[rng.randrange(2)]
        fees = rng.choice((None, "1.20", "2.40", "3.10")) if provider == "wise" else None
        if n % 9 == 8:
            continue  # no conversion: the deposit uses the ECB rate
        if n % 11 == 5:
            half = usd // 2
            conversions.append((day - lead, f"{half}.00", provider, fees))
            other = providers[1 - providers.index(provider)]
            earlier = day - lead - _dt.timedelta(days=1)
            conversions.append((earlier, f"{usd - half}.00", other, None))
        elif n % 7 == 3:
            conversions.append((day - lead, f"{usd * 4 // 5}.00", provider, fees))
        else:
            conversions.append((day - lead, f"{usd}.00", provider, fees))
    for day, usd, provider in (
        (_dt.date(2023, 8, 21), "1800.00", "revolut"),
        (_dt.date(2024, 3, 11), "2200.00", "wise"),
        (_dt.date(2024, 11, 18), "1200.00", "wise"),
        (_dt.date(2025, 9, 15), "2600.00", "revolut"),
    ):
        conversions.append((day, usd, provider, None))
    return deposits, conversions


def _seed_conversions(
    session: Any,
    rows: list[Any],
    rate_on: Callable[[_dt.date], Decimal],
    top_ups: dict[str, _dt.date],
) -> None:
    """EUR->USD conversions covering every matching status (7.3).

    * 2025-02-03 $75,000 deposit: one large conversion covers $73,000, the rest
      falls back to the ECB rate (partly matched).
    * April: one conversion, fully matched.
    * May: the conversion was booked three days *after* the deposit, so only a
      pin can reach it (pinned).
    * June: two conversions, two slices.
    * 2026-06-26: converted, not yet deposited ($1,000 left in the pool).
    * 2026-06-27: $800 converted, $200 kept in the USD account (7.3, not in the pool).
    * The 180,000 opening deposit is marked "received in USD" (no conversion).
    * The 2023 deposits have no conversion at all (ECB only).
    """
    from investment_dashboard.models import FxConversion, FxConversionPin, UsdReceivedDeposit

    def conv(
        day: _dt.date,
        usd: str,
        provider: str,
        fees: str | None,
        note: str | None = None,
        kept: str = "0",
    ) -> Any:
        # About 0.4 % fewer dollars than the reference rate, like a retail spread.
        eur = (D(usd) / (rate_on(day) * D("0.996"))).quantize(D("0.01"))
        row = FxConversion(
            date=day,
            eur_sent=eur,
            usd_received=D(usd),
            fees_eur=None if fees is None else D(fees),
            note=note,
            provider=provider,
            kept_usd=D(kept),
            created_at=_dt.datetime.combine(day, _dt.time(9, 0)),
            updated_at=_dt.datetime.combine(day, _dt.time(9, 0)),
        )
        session.add(row)
        return row

    conv(_dt.date(2025, 1, 28), "73000.00", "wise", "41.80")
    conv(_dt.date(2026, 4, 1), "3000.00", "revolut", None)
    may = conv(
        _dt.date(2026, 5, 8),
        "2500.00",
        "wise",
        "3.20",
        "Booked late at the broker; pinned to the 5 May deposit",
    )
    conv(_dt.date(2026, 5, 29), "2000.00", "wise", "2.10")
    conv(_dt.date(2026, 5, 30), "2000.00", "revolut", None)
    conv(_dt.date(2026, 6, 26), "1000.00", "wise", "1.40")
    # Converted more than was invested: $200 stays in the USD account (not in the pool).
    conv(
        _dt.date(2026, 6, 27),
        "800.00",
        "wise",
        "1.10",
        None,
        kept="200.00",
    )
    for day, usd, provider, fees in _history_plan()[1]:
        conv(day, usd, provider, fees)
    session.flush()
    # The retirement account's opening deposit was dollars received directly.
    opening = next(r for r in rows if r.kind == "deposit" and r.net_native == D("180000.00"))
    session.add(
        UsdReceivedDeposit(deposit_txn_id=opening.id, created_at=_dt.datetime(2026, 6, 1, 9, 0))
    )
    may_deposit = next(r for r in rows if r.kind == "deposit" and r.date == top_ups["may"])
    session.add(
        FxConversionPin(
            deposit_txn_id=may_deposit.id,
            conversion_id=may.id,
            usd=D("2500.00"),
            created_at=_dt.datetime(2026, 5, 8, 9, 5),
        )
    )
    session.flush()


def _synthetic_forex_bars(
    start_day: _dt.date, end_day: _dt.date, **_kw: Any
) -> dict[_dt.datetime, Decimal]:
    """Stand-in for Yahoo's 15-minute ``EURUSD=X`` bars (the generator has no network).

    Round the clock on weekdays, none from Friday 22:00 UTC to Sunday 22:00 UTC (the
    spot-FX weekend), ending at :data:`FX_LIVE_NOW` at the frozen moment, so the 1D/1W
    rate chart shows the shape the server draws from the real feed.
    """
    rng = random.Random(SEED + 7)
    now = FROZEN_NOW.replace(tzinfo=None)
    t = _dt.datetime.combine(start_day, _dt.time()) - _dt.timedelta(hours=2)
    end = min(_dt.datetime.combine(end_day, _dt.time()) + _dt.timedelta(days=1), now)
    times: list[_dt.datetime] = []
    while t <= end:
        wd = t.weekday()
        weekend = (wd == 4 and t.hour >= 22) or wd == 5 or (wd == 6 and t.hour < 22)
        if not weekend:
            times.append(t)
        t += _dt.timedelta(minutes=15)
    if len(times) < 2:
        return {}
    path = _bridge(rng, len(times) - 1)
    live = float(FX_LIVE_NOW)
    first = live * 0.9965
    out: dict[_dt.datetime, Decimal] = {}
    for i, at in enumerate(times):
        frac = i / (len(times) - 1)
        rate = (first + (live - first) * frac) * (1 + 0.004 * path[i])
        out[at] = Decimal(f"{rate:.5f}")
    return out


def _bridge(rng: random.Random, steps: int) -> list[float]:
    """A Brownian bridge of ``steps + 1`` points (unit-ish scale), zero at both ends."""
    raw = [0.0]
    for _ in range(steps):
        raw.append(raw[-1] + rng.gauss(0, 1) / steps**0.5)
    return [raw[i] - raw[-1] * (i / steps) for i in range(steps + 1)]


def _seed_open_session(session: Any, inst: dict[str, Any], today: _dt.date) -> None:
    """Make the frozen moment a live US session: today's quotes, intraday samples, FX, twin.

    Everything is stored the way the running app stores it: today's last price in
    ``price_history`` (+ the refresh metadata), one ``intraday_value`` row per sample
    (native-USD market component and the per-instant EUR/USD stored beside it), the
    live EUR/USD spot in memory, and the ETF twin's intraday prices for the NAV fund.
    """
    from investment_dashboard.repositories import (
        intraday_repo,
        price_cache_repo,
        prices_repo,
        symbol_prices_repo,
    )
    from investment_dashboard.services import (
        fx_service,
        intraday_snapshots_service,
        positions_service,
        refresh_status,
    )

    rng = random.Random(SEED + 1)  # own stream: the ledger above is unchanged by this
    now_naive = FROZEN_NOW.replace(tzinfo=None)
    prev_day = today - _dt.timedelta(days=1)
    steps = int((now_naive - SESSION_OPEN_UTC).total_seconds() // 60 // SAMPLE_MINUTES)
    times = [SESSION_OPEN_UTC + _dt.timedelta(minutes=SAMPLE_MINUTES * k) for k in range(steps + 1)]

    # Today's last price per live-priced instrument and its intraday path.
    prev_close: dict[str, Decimal] = {}
    paths: dict[str, list[Decimal]] = {}
    for key, move in DAY_MOVES.items():
        iid = inst[key].id
        prev = prices_repo_close(session, iid, prev_day)
        prev_close[key] = prev
        last = (prev * (1 + move)).quantize(D("0.000001"))
        wobble = _bridge(rng, steps)
        vol = DAY_VOL[key]
        path = [
            (prev * (1 + move * D(k / steps) + D(vol * wobble[k]))).quantize(D("0.000001"))
            for k in range(steps + 1)
        ]
        path[-1] = last
        paths[key] = path
        prices_repo.upsert_closes(session, iid, {today: last})
    session.flush()

    # Provider bookkeeping: live quotes pulled seconds ago, the NAV fund's last NAV is yesterday's.
    pulled = now_naive - _dt.timedelta(seconds=40)
    for key in DAY_MOVES:
        price_cache_repo.upsert_last_refreshed_at(
            session,
            inst[key].id,
            pulled,
            market_time=now_naive - _dt.timedelta(seconds=55),
        )
    nav_pulled = _dt.datetime.combine(prev_day, _dt.time(22, 5))
    price_cache_repo.upsert_last_refreshed_at(
        session,
        inst["FAKENX"].id,
        nav_pulled,
        market_time=_dt.datetime.combine(prev_day, _dt.time(20, 0)),
    )
    refresh_status._state["last_update_at"] = FROZEN_NOW - _dt.timedelta(seconds=40)
    refresh_status._state["last_price_update_at"] = FROZEN_NOW - _dt.timedelta(seconds=40)

    # EUR/USD: a wandering path from the open rate to the live spot, one sample per step.
    fx_wobble = _bridge(rng, steps)
    fx_path = [
        (
            FX_SESSION_OPEN
            + (FX_LIVE_NOW - FX_SESSION_OPEN) * D(k / steps)
            + D(0.0013 * fx_wobble[k])
        ).quantize(D("0.00000001"))
        for k in range(steps + 1)
    ]
    fx_path[0] = FX_SESSION_OPEN
    fx_path[-1] = FX_LIVE_NOW
    fx_service.set_live_spot(
        "USD", FX_LIVE_NOW, observed_on=today, observed_at=FROZEN_NOW - _dt.timedelta(seconds=20)
    )

    # The market component (stocks/ETFs only) per sample, FX-free in native USD.
    positions = positions_service.compute_positions(session)
    priced = [
        p for p in positions if p.shares > 0 and intraday_snapshots_service.is_intraday_priced(p)
    ]
    by_symbol = {inst[k].symbol: {t: paths[k][i] for i, t in enumerate(times)} for k in paths}
    lookups = {sym: (lambda at, m=series: m.get(at)) for sym, series in by_symbol.items()}
    for i, at in enumerate(times):
        usd = intraday_snapshots_service._market_component_usd(priced, lookups, at, fx_t=fx_path[i])
        if usd is None:  # pragma: no cover - the seed always has a rate
            continue
        eur = (usd / fx_path[i]).quantize(D("0.000001"))
        intraday_repo.insert_sample(session, at, eur, fx_path[i], usd.quantize(D("0.000001")))

    # The NAV fund FAKENX estimates from its twin FAKEL: yesterday's 16:00 ET close + today's bars.
    twin_rows = {
        _dt.datetime.combine(prev_day, _dt.time(20, 0)): prev_close["FAKEL"],
        **{t: paths["FAKEL"][i] for i, t in enumerate(times)},
    }
    symbol_prices_repo.upsert_prices(session, "FAKEL", twin_rows)
    session.flush()


def prices_repo_close(session: Any, instrument_id: int, day: _dt.date) -> Decimal:
    """Close on or before ``day`` (the seed needs prices to book trades at)."""
    from sqlalchemy import select

    from investment_dashboard.models import PriceHistory

    row = session.execute(
        select(PriceHistory.close_native)
        .where(PriceHistory.instrument_id == instrument_id, PriceHistory.date <= day)
        .order_by(PriceHistory.date.desc())
        .limit(1)
    ).scalar_one()
    return Decimal(row)


# -- the "nice" ledger (a realistic book for showing the owner) ---------------------

#: First day of the nice book's history (about two and a half years before the frozen day).
NICE_FIRST_DAY = _dt.date(2024, 1, 2)
#: What the nice book does: EUR converted on the 2nd of each month (Revolut-like spread),
#: the dollars deposited two sessions later into the money-market fund, and a weekly
#: Monday buy drawn from that fund.
NICE_MONTHLY_EUR = D("1300")
NICE_WEEKLY_BUYS = (("FAKEL", D("175")), ("FAKEG", D("90")), ("FAKEB", D("60")))


def _next_session(day: _dt.date) -> _dt.date:
    while day.weekday() >= 5:
        day += _dt.timedelta(days=1)
    return day


def seed_nice(session: Any) -> None:
    """Insert the plain ledger: about EUR 50k, four funds, monthly top-ups, weekly buys."""
    from investment_dashboard.models import (
        FxConversion,
        RecurringPlan,
        RecurringPlanLeg,
        Transaction,
    )
    from investment_dashboard.repositories import (
        accounts_repo,
        fx_repo,
        instrument_overrides_repo,
        instruments_repo,
        intraday_repo,
        prices_repo,
    )
    from investment_dashboard.services import brief_service

    rng = random.Random(SEED + 31)
    today = FROZEN_NOW.date()
    days = _weekdays(NICE_FIRST_DAY - _dt.timedelta(days=3), today)
    fx = _walk(rng, days, D("1.0950"), D("1.1650"), 0.002)
    fx[today - _dt.timedelta(days=1)] = FX_PREV_CLOSE
    fx[today] = FX_ECB_TODAY
    fx_repo.upsert_rates(session, fx)

    specs = {
        "FAKEL": ("Fake World Stock Fund", "etf", "Global Stocks"),
        "FAKEB": ("Fake Bond Fund", "etf", "Bonds"),
        "FAKEG": ("Fake Growth Fund", "etf", "US Stocks"),
        "FAKENX": ("Fake US Index Fund", "mutual_fund", "US Stocks"),
        "FAKEMM": ("Fake Money Market Fund", "mutual_fund", "Bonds"),
    }
    inst: dict[str, Any] = {}
    for sym, (name, klass, cat) in specs.items():
        inst[sym] = instruments_repo.get_or_create(
            session, symbol=sym, name=name, asset_class=klass
        )
        instrument_overrides_repo.set_category(session, inst[sym].id, cat)
    instrument_overrides_repo.upsert(session, inst["FAKENX"].id, intraday_twin="FAKEL")

    paths = {
        "FAKEL": (D("61.40"), D("84.35"), 0.008, 0),
        "FAKEB": (D("48.60"), D("46.90"), 0.003, 0),
        "FAKEG": (D("38.20"), D("63.80"), 0.012, 0),
        "FAKENX": (D("212.00"), D("281.40"), 0.007, 1),  # NAV: yesterday's close only
    }
    walks: dict[str, dict[_dt.date, Decimal]] = {}
    for sym, (start, end, vol, lag) in paths.items():
        last = max(d for d in days if d <= today - _dt.timedelta(days=lag))
        walks[sym] = _walk(rng, [d for d in days if d <= last], start, end, vol)
        prices_repo.upsert_closes(session, inst[sym].id, walks[sym])
    prices_repo.upsert_closes(session, inst["FAKEMM"].id, {d: D("1") for d in days})

    benchmark = instruments_repo.get_or_create(
        session, symbol="VT", asset_class="etf", native_currency="USD"
    )
    bench_rng = random.Random(SEED + 32)
    drift = 1.0
    bench: dict[_dt.date, Decimal] = {}
    for day, close in walks["FAKEL"].items():
        drift *= 1 + bench_rng.gauss(-0.0002, 0.003)
        bench[day] = D(str(round(float(close) * 0.62 * drift, 4)))
    prices_repo.upsert_closes(session, benchmark.id, bench)

    account = accounts_repo.create_account(
        session,
        broker="fidelity",
        account_label="Brokerage",
        native_currency="USD",
        account_type="brokerage",
    )

    def rate_on(day: _dt.date) -> Decimal:
        while day not in fx:
            day -= _dt.timedelta(days=1)
        return fx[day]

    rows: list[Transaction] = []

    def add(day: _dt.date, kind: str, native: str, **extra: object) -> None:
        extra.setdefault("created_at", _dt.datetime.combine(day, _dt.time(12, 0)))
        amount = D(native)
        rows.append(
            Transaction(
                account_id=account.id,
                date=day,
                kind=kind,
                source="manual",
                net_native=amount,  # P19: EUR/USD are derived when read
                **extra,
            )
        )

    def buy(sym: str, day: _dt.date, amount: Decimal) -> None:
        price = D(str(prices_repo_close(session, inst[sym].id, day)))
        qty = (amount / price).quantize(D("0.0001"))
        gross = (qty * price).quantize(D("0.01"))
        add(
            day,
            "buy",
            f"-{gross}",
            instrument_id=inst[sym].id,
            quantity=qty,
            price_native=price,
            gross_native=gross,
        )
        # The money-market draw, in the shape a broker import gives a real buy.
        add(
            day,
            "sell",
            f"{gross}",
            instrument_id=inst["FAKEMM"].id,
            quantity=-gross,
            price_native=D("1"),
        )

    def deposit(day: _dt.date, usd: Decimal) -> None:
        add(day, "deposit", f"{usd:.2f}")
        add(
            day,
            "buy",
            f"-{usd:.2f}",
            instrument_id=inst["FAKEMM"].id,
            quantity=usd,
            price_native=D("1"),
            gross_native=usd,
        )

    conversions: list[tuple[_dt.date, Decimal, Decimal]] = []

    def convert(day: _dt.date, eur: Decimal) -> Decimal:
        usd = (eur * rate_on(day) * D("0.9965")).quantize(D("0.01"))  # a Revolut-like spread
        conversions.append((day, eur, usd))
        return usd

    # Opening: a first lump, a core of the world, bond and index funds.
    opening = NICE_FIRST_DAY + _dt.timedelta(days=2)
    deposit(opening, convert(NICE_FIRST_DAY, D("7500")))
    buy("FAKEL", opening + _dt.timedelta(days=1), D("3500"))
    buy("FAKEB", opening + _dt.timedelta(days=1), D("1500"))
    buy("FAKENX", opening + _dt.timedelta(days=2), D("1500"))
    month = _dt.date(2024, 2, 1)
    while month <= today:
        convert_day = _next_session(month.replace(day=2))
        deposit_day = _next_session(convert_day + _dt.timedelta(days=2))
        if deposit_day <= today:
            deposit(deposit_day, convert(convert_day, NICE_MONTHLY_EUR))
        month = (month + _dt.timedelta(days=32)).replace(day=1)
    first_monday = NICE_FIRST_DAY + _dt.timedelta(days=(7 - NICE_FIRST_DAY.weekday()) % 7 + 7)
    monday = first_monday
    while monday < today:
        for sym, amount in NICE_WEEKLY_BUYS:
            buy(sym, monday, amount)
        monday += _dt.timedelta(days=7)

    # The plans behind the rhythm (settled rows only, nothing estimated).
    through = today - _dt.timedelta(days=1)
    session.add_all(
        [
            RecurringPlan(
                kind="conversion",
                unit="months",
                every=1,
                anchor=2,
                start_date=_dt.date(2024, 2, 2),
                generated_through=through,
                amount=NICE_MONTHLY_EUR,
                provider="revolut",
                created_at=_dt.datetime(2024, 1, 20, 9, 0),
            ),
            RecurringPlan(
                kind="deposit",
                unit="months",
                every=1,
                anchor=4,
                start_date=_dt.date(2024, 2, 4),
                generated_through=through,
                account_id=account.id,
                amount=D("1500"),
                created_at=_dt.datetime(2024, 1, 20, 9, 5),
            ),
        ]
    )
    buy_plan = RecurringPlan(
        kind="buy",
        unit="weeks",
        every=1,
        anchor=0,
        start_date=first_monday,
        generated_through=through,
        account_id=account.id,
        created_at=_dt.datetime(2024, 1, 20, 9, 10),
    )
    session.add(buy_plan)
    session.flush()
    session.add_all(
        RecurringPlanLeg(plan_id=buy_plan.id, instrument_id=inst[sym].id, amount=amount, position=i)
        for i, (sym, amount) in enumerate(NICE_WEEKLY_BUYS)
    )
    for day, eur, usd in conversions:
        session.add(
            FxConversion(
                date=day,
                eur_sent=eur,
                usd_received=usd,
                provider="revolut",
                created_at=_dt.datetime.combine(day, _dt.time(9, 0)),
                updated_at=_dt.datetime.combine(day, _dt.time(9, 0)),
            )
        )
    session.add_all(rows)
    session.flush()

    from investment_dashboard.services import intraday_snapshots_service, positions_service

    previous_seen = _dt.datetime(2026, 6, 25, 21, 0, tzinfo=_dt.UTC)
    brief_service._store(session, brief_service.FROM_KEY, previous_seen)
    brief_service._store(session, brief_service.START_KEY, FROZEN_NOW)
    brief_service._store(session, brief_service.SEEN_KEY, FROZEN_NOW)
    then = positions_service.compute_positions(session, as_of=previous_seen.date())
    usd_then = intraday_snapshots_service.market_value_usd(then, FX_LAST_VISIT)
    assert usd_then is not None
    intraday_repo.insert_sample(
        session,
        (previous_seen - _dt.timedelta(minutes=5)).replace(tzinfo=None),
        usd_then / FX_LAST_VISIT,
        fx_eur_usd=FX_LAST_VISIT,
        market_value_usd=usd_then,
    )
    _seed_open_session(session, inst, today)


# -- running the app ---------------------------------------------------------------

#: Stands in for the app version; ``frontend/src/fixtures/mock.ts`` replaces it.
VERSION_SENTINEL = "fixtures-version"
_WORKDIR = ""
_DT_RE = re.compile(r"^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:\d{2})?$")
#: A decimal string with more than 12 places (float maths), rounded to 10 for a stable file.
_LONG_DECIMAL_RE = re.compile(r"^-?\d+\.\d{13,}$")


def _normalise(value: Any, key: str = "") -> Any:
    """Strip what differs between runs (real-clock timestamps, random ids)."""
    if isinstance(value, dict):
        return {k: _normalise(v, k) for k, v in value.items()}
    if isinstance(value, list):
        return [_normalise(v, key) for v in value]
    if isinstance(value, bool):
        return value
    if isinstance(value, int | float) and key in {"uptime_seconds", "db_size_bytes"}:
        return 0
    if isinstance(value, str):
        if key in {"version", "app_version"}:
            return VERSION_SENTINEL  # the mock layer swaps in the build's own version
        if key in {"boot_id", "head", "current"}:
            return "fixture"
        if _LONG_DECIMAL_RE.match(value):
            # Float maths (XIRR) differs in the last digit between Windows and Linux;
            # 10 places keep every shown figure and make the file the same everywhere.
            return str(Decimal(value).quantize(Decimal("1e-10")))
        if _WORKDIR and _WORKDIR in value:
            return "/fixtures" + value.split(_WORKDIR, 1)[1].replace("\\", "/")
        if _DT_RE.match(value):
            parsed = _dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
            if key.startswith("next_") or key == "reopen_at":
                return value  # real, future clock fields (next open / close, FX reopen)
            aware = parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=_dt.UTC)
            if parsed.date() > FROZEN_NOW.date() or (key.endswith("_at") and aware > FROZEN_NOW):
                tz = "+00:00" if parsed.tzinfo is not None else ""
                return FROZEN_NOW.replace(tzinfo=None).isoformat() + tz
    return value


def _build(dataset: str, workdir: Path, only: tuple[str, ...] | None = None) -> dict[str, Any]:
    """Hermetically create the database, call every endpoint, return ``{"GET path": body}``.

    No network (every non-loopback connection is refused and recorded), no
    settings, tokens or keyring from the host, and no state left over from an
    earlier build in the same process: calling this twice gives identical output.
    """
    NETWORK_ATTEMPTS.clear()
    YAHOO_REFUSED.clear()
    with _clean_environment(), _pinned_host(), _no_network():
        out = _build_inner(dataset, workdir, only)
    if NETWORK_ATTEMPTS:
        raise RuntimeError(
            "make_fixtures tried to reach the network: " + "; ".join(NETWORK_ATTEMPTS)
        )
    return out


def _build_inner(
    dataset: str, workdir: Path, only: tuple[str, ...] | None = None
) -> dict[str, Any]:
    global _WORKDIR  # noqa: PLW0603
    _WORKDIR = str(workdir)
    db = workdir / f"{dataset}.sqlite"
    os.environ["INV_DASHBOARD_DB_PATH"] = str(db)
    os.environ["INV_DASHBOARD_SERVER_MODE"] = "true"
    os.environ["INV_DASHBOARD_COOKIE_SECURE"] = "false"

    from fastapi.testclient import TestClient

    from investment_dashboard.api.app import create_app
    from investment_dashboard.api.deps import require_auth
    from investment_dashboard.api.guards import require_session
    from investment_dashboard.config import get_settings
    from investment_dashboard.db import dispose_engines, get_ledger_engine, ledger_session_scope
    from investment_dashboard.models import ALL_METADATAS

    get_settings.cache_clear()
    dispose_engines()
    engine = get_ledger_engine()
    for metadata in ALL_METADATAS:
        metadata.create_all(engine)

    async def _allow() -> None:
        return None

    # Build the app (loads every router) before the clock is frozen, so the
    # routers' own `date` annotations stay the real classes.
    app = create_app(lifespan=False)

    async def _actor() -> str:
        return "fixtures"

    app.dependency_overrides[require_auth] = _allow
    app.dependency_overrides[require_session] = _actor
    _import_backend_modules()
    _reset_process_state()
    from investment_dashboard.services import fx_service

    real_bars = fx_service.eur_usd_forex_bars
    fx_service.eur_usd_forex_bars = _synthetic_forex_bars  # type: ignore[assignment]
    restore_clock = _freeze_clock()
    try:
        return _collect(app, dataset, ledger_session_scope, TestClient, only)
    finally:
        restore_clock()
        fx_service.eur_usd_forex_bars = real_bars  # type: ignore[assignment]
        dispose_engines()
        get_settings.cache_clear()


def _selected(path: str, only: tuple[str, ...] | None) -> bool:
    """Is this API path (query included) asked for by ``--only``? ``None`` means everything."""
    return only is None or any(path.startswith(prefix) for prefix in only)


def _collect(
    app: Any,
    dataset: str,
    ledger_session_scope: Any,
    test_client: Any,
    only: tuple[str, ...] | None = None,
) -> dict[str, Any]:
    with ledger_session_scope() as session:
        _seed_provider_state(session)
        if dataset == "full":
            seed_full(session)
        elif dataset == "nice":
            seed_nice(session)
    if dataset in ("full", "nice"):
        first_day = NICE_FIRST_DAY if dataset == "nice" else FIRST_DAY
        # A running server warms every daily snapshot at boot (boot.py); do the same,
        # so the equity curve, Periods and Risk read a daily history like the real app
        # instead of the sparse month ends a cold first render would compute.
        from investment_dashboard.services import snapshots_service

        with ledger_session_scope() as session:
            snapshots_service.warm_range(
                session, first_day, FROZEN_NOW.date() - _dt.timedelta(days=1)
            )
    out: dict[str, Any] = {}
    with test_client(app) as client:
        endpoints = list(GET_ENDPOINTS)
        if dataset in ("full", "nice"):
            ids = [row["id"] for row in client.get("/api/instruments").json()]
            endpoints += [
                f"/api/holdings/{i}/history?range={r}" for i in ids[:2] for r in HISTORY_RANGES
            ]
            endpoints += [f"/api/transactions/{i}" for i in (1, 2)]
            endpoints += [
                f"/api/recurring/plans/{p['id']}/history"
                for p in client.get("/api/recurring/plans").json()
            ]
        for path in endpoints:
            if not _selected(path, only):
                continue
            resp = client.get(path)
            if resp.status_code != 200:
                out[f"GET {path}"] = {
                    "__status": resp.status_code,
                    "__body": resp.json() if resp.content else None,
                }
                continue
            out[f"GET {path}"] = _normalise(resp.json())
        # No login in fixture mode: the guard is overridden above, so say so explicitly.
        if _selected("/api/auth/me", only):
            out["GET /api/auth/me"] = {"authenticated": True, "passkeys": 1}
        if _selected("/api/calculator", only):
            proj = client.get("/api/calculator/both")
            if proj.status_code == 200:
                out["POST /api/calculator"] = _projection(client, proj.json())
    return out


def _projection(client: Any, inputs: dict[str, Any]) -> Any:
    """The projection for the calculator's own default inputs, if it accepts them."""
    body = inputs.get("EUR") or {}
    request = {
        k: body[k] for k in ("monthly_contribution", "years", "expected_return_pct") if k in body
    }
    resp = client.post("/api/calculator?ccy=EUR", json=request)
    return _normalise(resp.json()) if resp.status_code == 200 else None


def render(data: dict[str, Any]) -> str:
    return json.dumps(data, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


# -- skip when nothing changed -------------------------------------------------------

DATASETS = ("full", "empty", "nice")
# A local, git-ignored cache, never next to the committed fixtures: any backend change
# would otherwise make the committed stamp stale and fail CI's drift guard.
FINGERPRINT_PATH = Path(__file__).resolve().parents[3] / ".cache" / "fixture-fingerprints.json"


def fingerprint(dataset: str) -> str:
    """Hash of the data set's name and every backend source file (this generator included).

    Line endings are normalised so a Windows checkout and a Linux one agree.
    """
    src = Path(__file__).resolve().parents[2]
    digest = hashlib.sha256(dataset.encode())
    for path in sorted(src.rglob("*.py")):
        digest.update(path.relative_to(src).as_posix().encode())
        digest.update(path.read_bytes().replace(b"\r\n", b"\n"))
    return digest.hexdigest()


def _fingerprint_key(out_dir: Path, dataset: str) -> str:
    return f"{out_dir.resolve().as_posix()}::{dataset}"


def _read_fingerprints(out_dir: Path) -> dict[str, str]:
    try:
        known = json.loads(FINGERPRINT_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    prefix = _fingerprint_key(out_dir, "")
    return {k[len(prefix) :]: v for k, v in known.items() if k.startswith(prefix)}


def _write_fingerprint(out_dir: Path, dataset: str, value: str) -> None:
    try:
        known = json.loads(FINGERPRINT_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        known = {}
    known[_fingerprint_key(out_dir, dataset)] = value
    FINGERPRINT_PATH.parent.mkdir(parents=True, exist_ok=True)
    FINGERPRINT_PATH.write_text(render(known), encoding="utf-8", newline="\n")


def _parse_only(text: str) -> tuple[str, ...]:
    """``--only`` prefixes; tolerates a missing leading slash and Git Bash's path rewriting.

    Git Bash turns ``/api/x`` into ``C:/Program Files/Git/api/x`` before Python sees it.
    """
    out: list[str] = []
    for raw in text.split(","):
        item = re.sub(r"^[A-Za-z]:[/\\].*?[/\\]Git(?=[/\\])", "", raw.strip()).replace("\\", "/")
        if item:
            out.append(item if item.startswith("/") else "/" + item)
    return tuple(out)


def _merge_only(existing: dict[str, Any], fresh: dict[str, Any], only: tuple[str, ...]) -> Any:
    """The old file with the asked-for keys replaced by the fresh answers."""
    kept = {k: v for k, v in existing.items() if not _selected(k.split(" ", 1)[1], only)}
    return {**kept, **fresh}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="make_fixtures", description=__doc__.splitlines()[0])
    parser.add_argument(
        "out_dir", type=Path, help="folder that receives full.json, empty.json and nice.json"
    )
    parser.add_argument("--dataset", choices=DATASETS, help=argparse.SUPPRESS)
    parser.add_argument(
        "--only",
        help="comma-separated API paths or prefixes (/api/currency,/api/holdings): re-record "
        "just those requests and keep every other key of the existing files",
    )
    parser.add_argument(
        "--force", action="store_true", help="rebuild even when the sources are unchanged"
    )
    args = parser.parse_args(argv)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    if args.dataset is None:
        # One process per data set: the frozen clock must not leak between them.
        code = 0
        for dataset in DATASETS:
            cmd = [
                sys.executable,
                "-m",
                "investment_dashboard.tools.make_fixtures",
                str(args.out_dir),
                "--dataset",
                dataset,
            ]
            if args.only:
                cmd += ["--only", args.only]
            if args.force:
                cmd.append("--force")
            code |= subprocess.run(cmd, check=False).returncode
        return code
    only = _parse_only(args.only) if args.only else None
    target = args.out_dir / f"{args.dataset}.json"
    stamp = fingerprint(args.dataset)
    if (
        only is None
        and not args.force
        and target.exists()
        and _read_fingerprints(args.out_dir).get(args.dataset) == stamp
    ):
        print(f"{args.dataset}.json: fixtures up to date")
        return 0
    if only is not None and not target.exists():
        print(f"{args.dataset}.json: --only needs the existing file; run without it first")
        return 1
    with tempfile.TemporaryDirectory(prefix="make-fixtures-", ignore_cleanup_errors=True) as tmp:
        data = _build(args.dataset, Path(tmp), only)
    bad = sorted(k for k, v in data.items() if isinstance(v, dict) and "__status" in v)
    for key in bad:
        print(f"  {args.dataset}: {key} -> HTTP {data[key]['__status']}", file=sys.stderr)
    if only is not None:
        existing = json.loads(target.read_text(encoding="utf-8"))
        data = _merge_only(existing, data, only)
    target.write_text(render(data), encoding="utf-8", newline="\n")
    if only is None and not bad:
        # A partial (--only) run never stamps: the rest of the file may be stale.
        _write_fingerprint(args.out_dir, args.dataset, stamp)
    print(f"{args.dataset}.json: {len(data)} endpoints")
    return 1 if bad else 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
