# ruff: noqa: PT018
"""Editing deposits through the API keeps the settlement swap (money-market leg) in step."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient

from investment_dashboard.db import ledger_session_scope
from investment_dashboard.domain.money_market import settlement_external_id_for
from investment_dashboard.models import Transaction
from investment_dashboard.models.transaction import TransactionSource
from investment_dashboard.repositories import (
    accounts_repo,
    fx_repo,
    instruments_repo,
    transactions_repo,
)


def _account(s: Any, label: str, symbol: str) -> int:
    acct = accounts_repo.create_account(
        s,
        broker="fidelity",
        account_label=label,
        native_currency="USD",
        account_type="brokerage",
    )
    fund = instruments_repo.get_or_create(s, symbol=symbol)
    s.add(
        Transaction(
            account_id=acct.id,
            instrument_id=fund.id,
            date=date(2023, 1, 1),
            kind="buy",
            net_native=Decimal("-1"),
            source=TransactionSource.MANUAL,
        )
    )
    return acct.id


@pytest.fixture
def accounts(api_db: object) -> tuple[int, int]:
    with ledger_session_scope() as s:
        fx_repo.upsert_rates(
            s, {date(2024, 1, 5): Decimal("1.10"), date(2024, 2, 5): Decimal("1.1")}
        )
        return _account(s, "A", "VMFXX"), _account(s, "B", "FZFXX")


def _body(account_id: int, **over: object) -> dict[str, object]:
    body: dict[str, object] = {
        "account_id": account_id,
        "date": "2024-01-05",
        "kind": "deposit",
        "total": "1000",
        "description": "first",
        "route_money_market": True,
    }
    body.update(over)
    return body


def _leg_of(parent_id: int) -> dict[str, Any] | None:
    with ledger_session_scope() as s:
        parent = transactions_repo.get_transaction(s, parent_id)
        assert parent is not None
        leg = transactions_repo.find_settlement_leg(
            s, account_id=parent.account_id, parent_external_id=parent.external_id
        )
        if leg is None:
            return None
        return {
            "account_id": leg.account_id,
            "date": leg.date,
            "kind": leg.kind,
            "net": leg.net_native,
            "qty": leg.quantity,
            "ext": leg.external_id,
            "instrument_id": leg.instrument_id,
        }


def _create(api_client: TestClient, body: dict[str, object]) -> int:
    resp = api_client.post("/api/transactions", json=body)
    assert resp.status_code == 201, resp.text
    return int(resp.json()["transaction"]["id"])


def test_deposit_edit_prefill_round_trips_net_native(
    api_client: TestClient, accounts: tuple[int, int]
) -> None:
    tid = _create(api_client, _body(accounts[0]))
    row = api_client.get(f"/api/transactions/{tid}").json()
    assert row["gross_native"] is None  # the form must preload the amount from net_native
    resp = api_client.put(
        f"/api/transactions/{tid}",
        json=_body(accounts[0], total=str(row["net_native"]), route_money_market=False),
    )
    assert resp.status_code == 200, resp.text
    assert Decimal(resp.json()["transaction"]["net_native"]) == Decimal("1000")
    assert _leg_of(tid) is not None  # a no-route edit never drops an existing leg


def test_edit_deposit_with_leg_moves_amount_date_account_description(
    api_client: TestClient, accounts: tuple[int, int]
) -> None:
    a, b = accounts
    tid = _create(api_client, _body(a))
    before = _leg_of(tid)
    assert before is not None and before["net"] == Decimal("-1000")

    resp = api_client.put(
        f"/api/transactions/{tid}",
        json=_body(
            b, total="1250", date="2024-02-05", description="second", route_money_market=False
        ),
    )
    assert resp.status_code == 200, resp.text
    out = resp.json()["transaction"]
    assert out["description"] == "second" and out["account_id"] == b
    leg = _leg_of(tid)
    assert leg is not None
    assert (leg["account_id"], leg["date"], leg["net"], leg["qty"]) == (
        b,
        date(2024, 2, 5),
        Decimal("-1250"),
        Decimal("1250"),
    )
    assert leg["ext"] == settlement_external_id_for(out["external_id"])
    with ledger_session_scope() as s:
        fzfxx = instruments_repo.get_or_create(s, symbol="FZFXX")
        assert leg["instrument_id"] == fzfxx.id  # follows the new account's fund
    assert _leg_of(tid) is not None


def test_edit_deposit_without_leg_works_and_can_add_one(
    api_client: TestClient, accounts: tuple[int, int]
) -> None:
    tid = _create(api_client, _body(accounts[0], route_money_market=False))
    assert _leg_of(tid) is None
    resp = api_client.put(
        f"/api/transactions/{tid}",
        json=_body(accounts[0], total="900", description="x", route_money_market=False),
    )
    assert resp.status_code == 200, resp.text
    assert _leg_of(tid) is None
    resp = api_client.put(f"/api/transactions/{tid}", json=_body(accounts[0], total="900"))
    assert resp.status_code == 200 and resp.json()["warnings"] == []
    leg = _leg_of(tid)
    assert leg is not None and leg["net"] == Decimal("-900")


def test_kind_change_adds_and_removes_leg(
    api_client: TestClient, accounts: tuple[int, int]
) -> None:
    tid = _create(api_client, _body(accounts[0], kind="interest", route_money_market=False))
    assert _leg_of(tid) is None
    resp = api_client.put(f"/api/transactions/{tid}", json=_body(accounts[0]))
    assert resp.status_code == 200, resp.text
    assert _leg_of(tid) is not None
    resp = api_client.put(
        f"/api/transactions/{tid}",
        json=_body(accounts[0], kind="dividend_cash", route_money_market=False),
    )
    assert resp.status_code == 200, resp.text
    assert _leg_of(tid) is None
    with ledger_session_scope() as s:
        legs = [
            t
            for t in transactions_repo.list_transactions(s)
            if (t.external_id or "").endswith(":vmfxx")
        ]
        assert legs == []


def test_withdrawal_flips_leg_to_a_sell(api_client: TestClient, accounts: tuple[int, int]) -> None:
    tid = _create(api_client, _body(accounts[0]))
    resp = api_client.put(
        f"/api/transactions/{tid}", json=_body(accounts[0], kind="withdrawal", total="400")
    )
    assert resp.status_code == 200, resp.text
    leg = _leg_of(tid)
    assert leg is not None and leg["kind"] == "sell" and leg["net"] == Decimal("400")


def test_account_without_fund_drops_leg_with_warning(
    api_client: TestClient, accounts: tuple[int, int]
) -> None:
    with ledger_session_scope() as s:
        bare = accounts_repo.create_account(
            s,
            broker="fidelity",
            account_label="Bare",
            native_currency="USD",
            account_type="brokerage",
        ).id
    tid = _create(api_client, _body(accounts[0]))
    resp = api_client.put(f"/api/transactions/{tid}", json=_body(bare, route_money_market=False))
    assert resp.status_code == 200, resp.text
    assert resp.json()["warnings"]
    assert _leg_of(tid) is None


def test_estimate_deposit_leg_keeps_estimate_flag_in_step(
    api_client: TestClient, accounts: tuple[int, int]
) -> None:
    tid = _create(api_client, _body(accounts[0]))
    with ledger_session_scope() as s:
        parent = transactions_repo.get_transaction(s, tid)
        assert parent is not None
        parent.is_estimate = True
        leg = transactions_repo.find_settlement_leg(
            s, account_id=parent.account_id, parent_external_id=parent.external_id
        )
        assert leg is not None
        leg.is_estimate = True
    assert (
        api_client.put(
            f"/api/transactions/{tid}", json=_body(accounts[0], total="1100")
        ).status_code
        == 200
    )
    with ledger_session_scope() as s:
        parent = transactions_repo.get_transaction(s, tid)
        assert parent is not None
        leg = transactions_repo.find_settlement_leg(
            s, account_id=parent.account_id, parent_external_id=parent.external_id
        )
        assert leg is not None and leg.is_estimate is True and leg.net_native == Decimal("-1100")


def test_row_reports_plan_link(api_client: TestClient, accounts: tuple[int, int]) -> None:
    from investment_dashboard.models import RecurringPlan

    tid = _create(api_client, _body(accounts[0], route_money_market=False))
    plain = api_client.get(f"/api/transactions/{tid}").json()
    assert (plain["is_auto"], plain["plan_id"], plain["plan_name"]) == (False, None, None)
    with ledger_session_scope() as s:
        plan = RecurringPlan(
            kind="deposit",
            unit="months",
            every=1,
            start_date=date(2024, 1, 1),
            account_id=accounts[0],
            amount=Decimal("1000"),
        )
        s.add(plan)
        s.flush()
        parent = transactions_repo.get_transaction(s, tid)
        assert parent is not None
        parent.estimate_plan_id = plan.id
        parent.estimate_due_date = date(2024, 1, 5)
        pid = plan.id
    row = api_client.get(f"/api/transactions/{tid}").json()
    assert row["is_auto"] is True and row["plan_id"] == pid
    assert row["plan_name"] == "Deposit plan, every month"
