"""7.4.1: auto-added rows are flagged on ``/api/deposits`` and ``/api/fx-conversions``."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from fastapi.testclient import TestClient

from api._single import get_one
from investment_dashboard.db import ledger_session_scope
from investment_dashboard.models import Account, FxHistory, RecurringPlan, Transaction
from investment_dashboard.models.fx_conversion import FxConversion


def test_deposit_and_conversion_carry_plan_origin(api_client: TestClient, api_db) -> None:  # type: ignore[no-untyped-def]
    with ledger_session_scope() as s:
        acct = Account(broker="vanguard", account_label="V", native_currency="USD")
        plan = RecurringPlan(
            kind="deposit", unit="weeks", every=2, start_date=date(2026, 1, 1), amount=Decimal(50)
        )
        s.add_all(
            [
                acct,
                plan,
                FxHistory(date=date(2026, 1, 5), base="EUR", quote="USD", rate=Decimal("1.1")),
            ]
        )
        s.flush()
        s.add_all(
            [
                Transaction(
                    account_id=acct.id,
                    date=date(2026, 1, 5),
                    kind="deposit",
                    net_native=Decimal(50),
                    source="manual",
                    estimate_plan_id=plan.id,
                    estimate_due_date=date(2026, 1, 5),
                ),
                Transaction(
                    account_id=acct.id,
                    date=date(2026, 1, 6),
                    kind="deposit",
                    net_native=Decimal(70),
                    source="manual",
                ),
                FxConversion(
                    date=date(2026, 1, 5),
                    eur_sent=Decimal(100),
                    usd_received=Decimal(110),
                    estimate_plan_id=plan.id,
                    estimate_due_date=date(2026, 1, 5),
                ),
                FxConversion(
                    date=date(2026, 1, 6), eur_sent=Decimal(100), usd_received=Decimal(110)
                ),
            ]
        )
    rows = {r["date"]: r for r in get_one(api_client, "/api/deposits?ccy=USD")["rows"]}
    assert rows["2026-01-05"]["is_auto"] is True
    assert rows["2026-01-05"]["plan_name"] == "Deposit plan, every 2 weeks"
    assert rows["2026-01-06"]["is_auto"] is False
    assert rows["2026-01-06"]["plan_name"] is None
    convs = {c["date"]: c for c in api_client.get("/api/fx-conversions").json()}
    assert convs["2026-01-05"]["is_auto"] is True
    assert convs["2026-01-05"]["plan_name"] == "Deposit plan, every 2 weeks"
    assert convs["2026-01-06"]["is_auto"] is False
