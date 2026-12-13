"""``make_fixtures``: deterministic, hermetic, fake-only, covers the nasty cases.

Each data set is built once, in this process, and compared byte for byte with the
committed ``frontend/src/fixtures/data`` file. A match proves determinism across runs
and machines (CI recorded those files on Linux) and hermeticity (nothing from the
host or the network leaks into the output). ``full`` is built first and ``empty`` after
it in the same process, through the command-line entry point, so leftover state from
one build would show up as a diff in the next. ``nice`` is left to CI's fixtures drift
guard, which regenerates all three sets; building it here as well would only repeat
that work.
"""

from __future__ import annotations

import json
import socket
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from investment_dashboard.tools import make_fixtures as mf

COMMITTED = Path(__file__).resolve().parents[3] / "frontend" / "src" / "fixtures" / "data"


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory) -> Iterator[dict[str, str]]:
    """``{"full": text, "empty": text}``: each set built once, in this process."""
    full_work = tmp_path_factory.mktemp("fixtures_full")
    full = mf.render(mf._build("full", full_work))
    assert mf.NETWORK_ATTEMPTS == []
    yahoo_after_full = list(mf.YAHOO_REFUSED)

    out = tmp_path_factory.mktemp("fixtures_out")
    with pytest.MonkeyPatch.context() as mp:
        # The command's skip-if-unchanged stamp must not touch the developer's cache.
        mp.setattr(mf, "FINGERPRINT_PATH", out / "fingerprints.json")
        assert mf.main([str(out), "--dataset", "empty", "--force"]) == 0
    assert mf.NETWORK_ATTEMPTS == []
    empty = (out / "empty.json").read_text(encoding="utf-8")
    return {"full": full, "empty": empty, "_yahoo": json.dumps(yahoo_after_full)}


def _committed(name: str) -> str:
    # A Windows checkout may carry CRLF; the generator always writes LF.
    return (COMMITTED / f"{name}.json").read_text(encoding="utf-8").replace("\r\n", "\n")


def _changed_keys(fresh: dict[str, Any], committed: dict[str, Any]) -> list[str]:
    keys = sorted(set(fresh) | set(committed))
    return [k for k in keys if fresh.get(k, "<missing>") != committed.get(k, "<missing>")]


@pytest.mark.parametrize("name", ["full", "empty"])
def test_fixtures_regenerate_identically(built: dict[str, str], name: str) -> None:
    fresh = built[name]
    committed = _committed(name)
    if fresh != committed:
        changed = _changed_keys(json.loads(fresh), json.loads(committed))
        pytest.fail(
            f"{name}.json differs from the committed fixtures in {len(changed)} answer(s), "
            f"e.g. {changed[:5]}. If the API change is intended, regenerate them "
            "(npm run gen:fixtures -- --force in frontend/) and commit the files."
        )


def test_risk_free_rate_is_pinned_not_fetched(built: dict[str, str]) -> None:
    data = json.loads(built["full"])
    usd = data["GET /api/analytics/both?lookback_days=365"]["USD"]
    assert usd["risk_free_rate"] == "0.0373200011"
    assert usd["sharpe"] is not None
    assert usd["sortino"] is not None
    # No request for the rate was even attempted (it would have been refused).
    assert not any("IRX" in r for r in json.loads(built["_yahoo"]))


def test_full_set_is_nasty_but_fake(built: dict[str, str]) -> None:
    data = json.loads(built["full"])
    assert data["GET /api/auth/me"]["authenticated"] is True
    holdings = data["GET /api/holdings/both"]["USD"]["holdings"]
    symbols = {h["symbol"] for h in holdings}
    assert symbols >= {"FAKEL", "FAKENX"}
    assert all(s.startswith("FAKE") for s in symbols)
    assert max(len(h["name"]) for h in holdings) > 100
    assert float(data["GET /api/overview/both"]["USD"]["kpis"]["total_value"]) > 1_000_000
    # USD-only, like the owner's ledger: every holding is priced in dollars.
    assert all(h["native_currency"] == "USD" for h in holdings)
    assert not any("\\Users\\" in json.dumps(v) for v in data.values())


def test_empty_set_has_no_holdings(built: dict[str, str]) -> None:
    data = json.loads(built["empty"])
    assert data["GET /api/holdings/both"]["USD"]["holdings"] == []


def test_provider_state_is_pinned(built: dict[str, str]) -> None:
    data = json.loads(built["full"])
    usage = data["GET /api/maintenance/tiingo"]
    assert usage["configured"] is False
    assert (usage["hour_used"], usage["day_used"]) == (3, 41)
    assert usage["rate_limited_at"] is None
    assert usage["last_status"] == "ok"
    assert usage["last_at"].startswith("2026-06-30T18:15:00")


def test_network_guard_refuses_sockets_and_yahoo() -> None:
    from curl_cffi import requests as curl_requests

    real_request = curl_requests.Session.request
    mf.NETWORK_ATTEMPTS.clear()
    mf.YAHOO_REFUSED.clear()
    with mf._no_network():
        # A name lookup and a connection to a public host are refused and logged.
        with pytest.raises(OSError, match="hermetic"):
            socket.create_connection(("example.invalid", 80), timeout=1)
        with pytest.raises(OSError, match="hermetic"):
            socket.getaddrinfo("example.invalid", 80)
        # yfinance's HTTP client (curl_cffi, its own C sockets) is refused before sending.
        with pytest.raises(OSError, match="hermetic"):
            curl_requests.Session().get("https://example.invalid/v8/finance/chart/%5EIRX")
    assert len(mf.NETWORK_ATTEMPTS) == 2
    assert mf.YAHOO_REFUSED == ["GET https://example.invalid/v8/finance/chart/%5EIRX"]
    # Everything is restored afterwards.
    assert curl_requests.Session.request is real_request
    mf.NETWORK_ATTEMPTS.clear()
    mf.YAHOO_REFUSED.clear()
