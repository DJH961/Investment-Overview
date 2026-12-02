"""7.5.0: the ECB fixing a USD deposit row carries for reference (Activity shows it)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

import pytest

from investment_dashboard.readmodels import deposits
from investment_dashboard.services import fx_service

RATES = {
    date(2026, 11, 26): Decimal("1.1640"),
    date(2026, 11, 27): Decimal("1.1651"),
    date(2026, 12, 1): Decimal("1.1700"),
    date(2026, 12, 2): Decimal("0"),  # a bad zero row is never a fixing
}


@pytest.fixture
def lookup(monkeypatch: pytest.MonkeyPatch) -> Any:
    monkeypatch.setattr(fx_service, "get_settled_rates", lambda _s, **_k: dict(RATES))
    return deposits._ecb_lookup(session=None)  # type: ignore[arg-type]


def test_the_days_own_fixing(lookup: Any) -> None:
    assert lookup(date(2026, 11, 27)) == {"ecb_rate": "1.1651", "ecb_rate_date": "2026-11-27"}


def test_a_weekend_takes_the_last_fixing_before(lookup: Any) -> None:
    # Sun 29 Nov: Friday's fixing, dated Friday.
    assert lookup(date(2026, 11, 29)) == {"ecb_rate": "1.1651", "ecb_rate_date": "2026-11-27"}


def test_a_zero_rate_is_skipped(lookup: Any) -> None:
    assert lookup(date(2026, 12, 2))["ecb_rate_date"] == "2026-12-01"


def test_nothing_within_a_week_is_no_reference(lookup: Any) -> None:
    assert lookup(date(2026, 12, 20)) == deposits.NO_ECB
    assert lookup(date(2026, 11, 1)) == deposits.NO_ECB
