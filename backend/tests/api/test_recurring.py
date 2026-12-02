# ruff: noqa: PT018
"""API tests for ``/api/recurring``."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from fastapi.testclient import TestClient

from investment_dashboard.api.activity import subject_for
from investment_dashboard.db import ledger_session_scope
from investment_dashboard.models import Account, FxHistory, Instrument, Transaction

CONVERSION = {
    "kind": "conversion",
    "unit": "months",
    "every": 1,
    "anchor": 10,
    "start_date": "2026-02-01",
    "end_date": "2026-02-28",
    "amount": "500",
    "provider": "wise",
    "expected_fee": "2",
}


def test_requires_auth(anon_client: TestClient) -> None:
    assert anon_client.get("/api/recurring/plans").status_code == 401
    assert anon_client.get("/api/recurring/estimates").status_code == 401


def test_plan_lifecycle(api_client: TestClient) -> None:
    created = api_client.post("/api/recurring/plans", json=CONVERSION)
    assert created.status_code == 201
    plan = created.json()
    assert plan["provider"] == "wise" and plan["expected_fee"] == "2.000000"
    assert plan["status"] in {"active", "ended"}
    pid = plan["id"]
    put = api_client.put(f"/api/recurring/plans/{pid}", json={**CONVERSION, "amount": "600"})
    assert put.status_code == 200 and put.json()["amount"] == "600.000000"
    assert api_client.post(f"/api/recurring/plans/{pid}/pause").json()["status"] == "paused"
    assert api_client.post(f"/api/recurring/plans/{pid}/resume").json()["paused"] is False
    assert api_client.post(f"/api/recurring/plans/{pid}/end").status_code == 200
    assert [p["id"] for p in api_client.get("/api/recurring/plans").json()] == [pid]
    assert api_client.delete(f"/api/recurring/plans/{pid}").status_code == 204
    assert api_client.delete(f"/api/recurring/plans/{pid}").status_code == 404


def test_conversion_plan_round_trips_expected_kept_usd(api_client: TestClient) -> None:
    body = {**CONVERSION, "expected_kept_usd": "200"}
    plan = api_client.post("/api/recurring/plans", json=body).json()
    assert plan["expected_kept_usd"] == "200.000000"
    pid = plan["id"]
    got = [p for p in api_client.get("/api/recurring/plans").json() if p["id"] == pid]
    assert got[0]["expected_kept_usd"] == "200.000000"
    put = api_client.put(f"/api/recurring/plans/{pid}", json={**body, "expected_kept_usd": "50"})
    assert put.json()["expected_kept_usd"] == "50.000000"
    bad = api_client.post("/api/recurring/plans", json={**CONVERSION, "expected_kept_usd": "-1"})
    assert bad.status_code == 422


def test_validation(api_client: TestClient) -> None:
    assert (
        api_client.post("/api/recurring/plans", json={**CONVERSION, "provider": "nope"}).status_code
        == 422
    )
    assert (
        api_client.post("/api/recurring/plans", json={**CONVERSION, "every": 0}).status_code == 422
    )
    assert (
        api_client.post(
            "/api/recurring/plans", json={**CONVERSION, "end_date": "2025-01-01"}
        ).status_code
        == 422
    )


def test_estimates_and_settle(api_client: TestClient) -> None:
    with ledger_session_scope() as s:
        acct = Account(broker="vanguard", account_label="V", native_currency="USD")
        s.add(acct)
        s.add(FxHistory(date=date(2026, 2, 10), base="EUR", quote="USD", rate=Decimal("1.2")))
        s.add(Instrument(symbol="VOO", name="Fund", asset_class="etf", native_currency="USD"))
        s.flush()
        s.add(
            Transaction(
                account_id=acct.id,
                date=date(2026, 2, 10),
                kind="deposit",
                net_native=Decimal("100"),
                source="manual",
            )
        )
    plan = api_client.post("/api/recurring/plans", json=CONVERSION).json()
    from investment_dashboard.services import recurring_service

    with ledger_session_scope() as s:
        assert recurring_service.generate_due_estimates(s, today=date(2026, 2, 12)).created == 1
    est = api_client.get("/api/recurring/estimates").json()
    assert est["count"] == 1
    (row,) = est["rows"]
    assert row["row_type"] == "fx_conversion" and row["plan_id"] == plan["id"]
    assert Decimal(row["received"]) == Decimal("600")  # plain ECB: no past conversion
    conversions = api_client.get("/api/fx-conversions").json()
    assert conversions[0]["is_estimate"] is True
    done = api_client.post(
        "/api/recurring/settle",
        json={"rows": [{"row_type": "fx_conversion", "id": row["id"], "received": "598.5"}]},
    )
    assert done.json() == {"settled": 1, "remaining": 0}
    assert api_client.get("/api/fx-conversions").json()[0]["is_estimate"] is False
    bad = api_client.post(
        "/api/recurring/settle", json={"rows": [{"row_type": "fx_conversion", "id": row["id"]}]}
    )
    assert bad.status_code == 422


def test_plan_history_and_buy_time(api_client: TestClient) -> None:
    with ledger_session_scope() as s:
        acct = Account(broker="vanguard", account_label="V", native_currency="USD")
        inst = Instrument(symbol="VOO", name="Fund", asset_class="etf", native_currency="USD")
        s.add_all([acct, inst])
        s.flush()
        account_id, instrument_id = acct.id, inst.id
    body = {
        "kind": "buy",
        "unit": "weeks",
        "every": 1,
        "anchor": 0,
        "start_date": "2026-01-05",
        "account_id": account_id,
        "legs": [{"instrument_id": instrument_id, "amount": "25"}],
        "buy_time": "10:30",
    }
    plan = api_client.post("/api/recurring/plans", json=body).json()
    assert plan["buy_time"] == "10:30" and plan["buy_time_source"] == "manual"
    assert (
        api_client.post("/api/recurring/plans", json={**body, "buy_time": "25:00"}).status_code
        == 422
    )
    assert (
        api_client.post("/api/recurring/plans", json={**body, "buy_time": "08:00"}).status_code
        == 422
    )
    with ledger_session_scope() as s:
        s.add(
            Transaction(
                account_id=account_id,
                instrument_id=instrument_id,
                date=date(2026, 1, 5),
                kind="buy",
                quantity=Decimal("0.5"),
                price_native=Decimal("50"),
                gross_native=Decimal("25"),
                net_native=Decimal("-25"),
                source="manual",
                estimate_plan_id=plan["id"],
                estimate_due_date=date(2026, 1, 5),
            )
        )
    got = api_client.get(f"/api/recurring/plans/{plan['id']}/history")
    assert got.status_code == 200
    h = got.json()
    assert h["plan"]["id"] == plan["id"]
    (row,) = h["rows"]
    assert row["kind"] == "buy" and row["symbol"] == "VOO" and row["is_estimate"] is False
    assert row["price_time"] is None and Decimal(row["total"]) == Decimal("25")
    assert h["summary"]["runs"] == 1 and h["summary"]["confirmed"] == 1
    assert h["next_run"]["buy_time"] == "10:30" and len(h["next_run"]["legs"]) == 1
    assert api_client.get("/api/recurring/plans/999/history").status_code == 404


def test_skip_routes(api_client: TestClient) -> None:
    plan = api_client.post("/api/recurring/plans", json=CONVERSION).json()
    url = f"/api/recurring/plans/{plan['id']}/skip"
    assert api_client.post(url, json={"due_date": "2026-02-10"}).status_code == 422  # no estimate
    assert api_client.delete(f"{url}/2026-02-10").status_code == 422  # nothing skipped
    assert (
        api_client.post(
            "/api/recurring/plans/999/skip", json={"due_date": "2026-02-10"}
        ).status_code
        == 404
    )
    assert subject_for("POST", url) == "changes"
    assert subject_for("DELETE", f"{url}/2026-02-10") == "changes"


def test_writes_are_logged_under_changes() -> None:
    assert subject_for("POST", "/api/recurring/settle") == "changes"
    assert subject_for("PUT", "/api/recurring/plans/3") == "changes"


def _buy_plan_ids(api_client: TestClient) -> tuple[int, int, int]:
    with ledger_session_scope() as s:
        acct = Account(broker="fidelity", account_label="F", native_currency="USD")
        a = Instrument(symbol="AAA", name="A", asset_class="etf", native_currency="USD")
        b = Instrument(symbol="BBB", name="B", asset_class="etf", native_currency="USD")
        s.add_all([acct, a, b])
        s.flush()
        return acct.id, a.id, b.id


def _buy(acct: int, legs: list[dict[str, str | int | None]]) -> dict[str, object]:
    return {
        "kind": "buy",
        "unit": "weeks",
        "every": 1,
        "anchor": 0,
        "start_date": "2026-02-01",
        "account_id": acct,
        "legs": legs,
    }


def test_buy_plan_keeps_holdings_across_every_save_path(api_client: TestClient) -> None:
    acct, a, b = _buy_plan_ids(api_client)
    legs = [
        {"instrument_id": a, "amount": "100", "shares": None},
        {"instrument_id": b, "amount": None, "shares": "2"},
    ]
    plan = api_client.post("/api/recurring/plans", json=_buy(acct, legs)).json()
    pid = plan["id"]
    ids = {leg["instrument_id"]: leg["id"] for leg in plan["legs"]}
    assert set(ids) == {a, b}

    # Edit other fields (schedule, amount): holdings and their ids stay.
    body = {**_buy(acct, legs), "every": 2, "anchor": 3}
    body["legs"] = [{**legs[0], "amount": "150"}, legs[1]]
    put = api_client.put(f"/api/recurring/plans/{pid}", json=body).json()
    assert {leg["instrument_id"]: leg["id"] for leg in put["legs"]} == ids
    assert put["legs"][0]["amount"] == "150.000000"

    # Reordering keeps ids too; pause / resume / end never touch legs.
    body["legs"] = [legs[1], body["legs"][0]]
    put = api_client.put(f"/api/recurring/plans/{pid}", json=body).json()
    assert [leg["instrument_id"] for leg in put["legs"]] == [b, a]
    assert {leg["instrument_id"]: leg["id"] for leg in put["legs"]} == ids
    for action in ("pause", "resume", "end"):
        out = api_client.post(f"/api/recurring/plans/{pid}/{action}").json()
        assert {leg["instrument_id"]: leg["id"] for leg in out["legs"]} == ids

    # Dropping one holding keeps the other's id; a re-added one gets a fresh id.
    body["legs"] = [legs[1]]
    put = api_client.put(f"/api/recurring/plans/{pid}", json=body).json()
    assert [(leg["instrument_id"], leg["id"]) for leg in put["legs"]] == [(b, ids[b])]
    body["legs"] = [legs[1], legs[0]]
    put = api_client.put(f"/api/recurring/plans/{pid}", json=body).json()
    assert [leg["instrument_id"] for leg in put["legs"]] == [b, a]
    assert put["legs"][0]["id"] == ids[b]
    assert [p["legs"] for p in api_client.get("/api/recurring/plans").json()] == [put["legs"]]


def test_buy_plan_without_holdings_is_refused(api_client: TestClient) -> None:
    acct, a, _ = _buy_plan_ids(api_client)
    res = api_client.post("/api/recurring/plans", json=_buy(acct, []))
    assert res.status_code == 422
    assert "at least one holding" in res.text
    ok = api_client.post(
        "/api/recurring/plans",
        json=_buy(acct, [{"instrument_id": a, "amount": "50", "shares": None}]),
    ).json()
    res = api_client.put(f"/api/recurring/plans/{ok['id']}", json=_buy(acct, []))
    assert res.status_code == 422
    kept = api_client.get("/api/recurring/plans").json()[0]
    assert [leg["instrument_id"] for leg in kept["legs"]] == [a]
