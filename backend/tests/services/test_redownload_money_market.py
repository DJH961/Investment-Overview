"""``prices.redownload`` answers clearly for a par-valued money-market fund."""

from __future__ import annotations

from contextlib import contextmanager
from typing import Any

import pytest
from sqlalchemy.orm import Session

from investment_dashboard import db
from investment_dashboard.errors import ValidationError
from investment_dashboard.repositories import instruments_repo
from investment_dashboard.services import maintenance_service


def test_redownload_refuses_money_market(session: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    fund = instruments_repo.get_or_create(session, symbol="SPAXX", asset_class="mutual_fund")
    session.commit()

    @contextmanager
    def scope() -> Any:
        yield session

    monkeypatch.setattr(db, "ledger_session_scope", scope)
    with pytest.raises(ValidationError, match="priced at par"):
        maintenance_service.BY_ID["prices.redownload"].run({"instrument_id": fund.id})
