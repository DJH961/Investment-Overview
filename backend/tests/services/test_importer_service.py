"""End-to-end test of ``importer_service.import_csv``."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from investment_dashboard.adapters.frankfurter_client import FrankfurterError
from investment_dashboard.models import Transaction
from investment_dashboard.repositories import (
    accounts_repo,
    fx_repo,
    snapshots_repo,
    transactions_repo,
)
from investment_dashboard.services import cashflows, fx_service, instrument_enrichment_service
from investment_dashboard.services.importer_service import Broker, import_csv

FIXTURE_DIR = Path(__file__).parents[1] / "adapters" / "fixtures"

_FIDELITY_HEADER = (
    "Run Date,Action,Symbol,Description,Type,Quantity,Price ($),Commission ($),"
    "Fees ($),Accrued Interest ($),Amount ($),Cash Balance ($),Settlement Date\n"
)


def _seed_usd_account(session: Session) -> int:
    return accounts_repo.create_account(
        session,
        broker="fidelity",
        account_label="Fidelity",
        native_currency="USD",
        account_type="brokerage",
    ).id


@pytest.fixture
def usd_account(session: Session) -> int:
    return _seed_usd_account(session)


@pytest.fixture
def fx_seeded(session: Session) -> None:
    """Provide a sensible EUR/USD rate so net_eur is populated."""
    fx_repo.upsert_rates(
        session,
        {
            date(2024, 1, 5): Decimal("1.08"),
            date(2024, 2, 15): Decimal("1.07"),
            date(2024, 3, 1): Decimal("1.085"),
            date(2024, 3, 15): Decimal("1.09"),
            date(2024, 4, 1): Decimal("1.08"),
        },
    )


class TestImportFidelity:
    def test_import_inserts_six_rows(
        self, session: Session, usd_account: int, fx_seeded: None
    ) -> None:
        content = (FIXTURE_DIR / "fidelity_sample.csv").read_text()
        result = import_csv(
            session, broker=Broker.FIDELITY, account_id=usd_account, content=content
        )
        assert result.inserted == 6
        assert result.duplicates == 0

    def test_import_invalidates_cached_snapshots_from_earliest_trade(
        self, session: Session, usd_account: int, fx_seeded: None
    ) -> None:
        # A past-dated import must drop cached daily closes on/after the earliest
        # imported trade so /monthly, /yearly and the equity curve recompute that
        # window against the fresh history instead of stale cached values.
        snapshots_repo.upsert_snapshot(session, date(2024, 1, 10), Decimal("100"))
        snapshots_repo.upsert_snapshot(session, date(2024, 6, 1), Decimal("200"))
        session.flush()
        content = (FIXTURE_DIR / "fidelity_sample.csv").read_text()
        result = import_csv(
            session, broker=Broker.FIDELITY, account_id=usd_account, content=content
        )
        assert result.inserted == 6
        # Sample's earliest trade is 2024-01-05, so both later snapshots are gone.
        assert snapshots_repo.get_snapshot(session, date(2024, 1, 10)) is None
        assert snapshots_repo.get_snapshot(session, date(2024, 6, 1)) is None

    def test_import_clears_intraday_week_samples(
        self, session: Session, usd_account: int, fx_seeded: None
    ) -> None:
        from datetime import datetime

        from investment_dashboard.repositories import intraday_repo
        from investment_dashboard.services import intraday_snapshots_service

        sample_time = datetime(2024, 6, 3, 14, 0)
        intraday_repo.insert_sample(session, sample_time, Decimal("1000.00"))
        intraday_snapshots_service._mark_reconstructed(session, date(2024, 6, 3))
        session.flush()

        content = (FIXTURE_DIR / "fidelity_sample.csv").read_text()
        result = import_csv(
            session, broker=Broker.FIDELITY, account_id=usd_account, content=content
        )
        assert result.inserted == 6
        assert intraday_repo.list_in_range(session, sample_time, sample_time) == []

    def test_reimport_dedupes(self, session: Session, usd_account: int, fx_seeded: None) -> None:
        content = (FIXTURE_DIR / "fidelity_sample.csv").read_text()
        import_csv(session, broker=Broker.FIDELITY, account_id=usd_account, content=content)
        result = import_csv(
            session, broker=Broker.FIDELITY, account_id=usd_account, content=content
        )
        assert result.inserted == 0
        assert result.duplicates == 6

    def test_net_eur_populated(self, session: Session, usd_account: int, fx_seeded: None) -> None:
        content = (FIXTURE_DIR / "fidelity_sample.csv").read_text()
        import_csv(session, broker=Broker.FIDELITY, account_id=usd_account, content=content)
        buy = session.scalars(select(Transaction).where(Transaction.kind == "buy")).one()
        # P19: the frozen leg stays NULL; EUR is derived when read.
        assert buy.net_eur is None
        rates = fx_service.get_rates(session, base="EUR", quote="USD")
        eur = cashflows.txn_eur_amount(buy, eur_to_usd=rates)
        # -2205 USD at 1.08 ⇒ -2041.67 EUR
        assert eur is not None
        assert abs(eur - Decimal("-2041.67")) < Decimal("0.05")

    def test_usd_leg_is_native_for_usd_account(
        self, session: Session, usd_account: int, fx_seeded: None
    ) -> None:
        # USD is the booked currency, so the USD leg must equal net_native
        # *exactly* (no FX round-trip); the frozen leg is no longer written.
        content = (FIXTURE_DIR / "fidelity_sample.csv").read_text()
        import_csv(session, broker=Broker.FIDELITY, account_id=usd_account, content=content)
        for txn in session.scalars(select(Transaction)).all():
            assert txn.net_usd is None
            if txn.net_native is not None:
                assert cashflows.txn_usd_amount(txn, eur_to_usd={}) == txn.net_native

    def test_fx_missing_dates_reported_without_history(
        self, session: Session, usd_account: int
    ) -> None:
        # No FX history seeded and the network is unavailable, so the EUR leg
        # can't be derived: the importer must surface the gap (rather than
        # silently freezing a wrong number) while still inserting rows. The
        # offline condition is simulated by making the Frankfurter fetch fail,
        # so the result is deterministic in CI (which has network) too.
        content = (FIXTURE_DIR / "fidelity_sample.csv").read_text()
        with patch.object(fx_service, "fetch_rates", side_effect=FrankfurterError("offline")):
            result = import_csv(
                session, broker=Broker.FIDELITY, account_id=usd_account, content=content
            )
        assert result.inserted == 6
        assert result.fx_missing_dates  # non-empty
        # USD leg is still exact even when EUR can't be derived.
        buy = session.scalars(select(Transaction).where(Transaction.kind == "buy")).one()
        rates = fx_service.get_rates(session, base="EUR", quote="USD")
        assert cashflows.txn_usd_amount(buy, eur_to_usd=rates) == buy.net_native
        assert cashflows.txn_eur_amount(buy, eur_to_usd=rates) is None
        assert buy.net_eur is None

    def test_eur_account_derives_usd_leg(self, session: Session, fx_seeded: None) -> None:
        # For an EUR-native account, EUR == net_native and USD is derived at
        # the trade-date rate; nothing is frozen on the row (P19).
        eur_account = accounts_repo.create_account(
            session,
            broker="fidelity",
            account_label="Fidelity EUR",
            native_currency="EUR",
            account_type="brokerage",
        ).id
        content = (FIXTURE_DIR / "fidelity_sample.csv").read_text()
        import_csv(session, broker=Broker.FIDELITY, account_id=eur_account, content=content)
        buy = session.scalars(select(Transaction).where(Transaction.kind == "buy")).one()
        assert (buy.net_eur, buy.net_usd, buy.fx_rate_to_eur) == (None, None, None)
        rates = fx_service.get_rates(session, base="EUR", quote="USD")
        assert cashflows.txn_eur_amount(buy, eur_to_usd=rates) == buy.net_native
        # USD = net_native × EUR→USD on the trade date (2024-01-05 ⇒ 1.08).
        assert cashflows.txn_usd_amount(buy, eur_to_usd=rates) == buy.net_native * Decimal("1.08")


class TestRowLevelReporting:
    """Audit D2–D5: per-row errors/warnings are collected, not fatal."""

    def test_unknown_action_does_not_discard_the_batch(
        self, session: Session, usd_account: int, fx_seeded: None
    ) -> None:
        # Audit D3: one MERGER row used to abort the whole import. Now the
        # other rows still land and the offender is reported.
        content = _FIDELITY_HEADER + (
            "01/05/2024,YOU BOUGHT VTI,VTI,VANGUARD TOTAL STOCK MARKET ETF,Cash,"
            "1.00000,100.00,0.00,0.00,0.00,-100.00,0.00,01/07/2024\n"
            "01/06/2024,MERGER OF SOMETHING,FOO,Some merger,Cash,,,,,,0,0,01/06/2024\n"
            "01/07/2024,INTEREST EARNED,,Interest,Cash,,,,,,5.00,5.00,01/07/2024\n"
        )
        result = import_csv(
            session, broker=Broker.FIDELITY, account_id=usd_account, content=content
        )
        assert result.inserted == 2  # buy + interest survive
        assert result.unknown_actions == ["MERGER OF SOMETHING"]
        assert len(result.errors) == 1
        assert result.errors[0].line is not None

    def test_row_problems_are_logged_without_row_text(
        self,
        session: Session,
        usd_account: int,
        fx_seeded: None,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        content = _FIDELITY_HEADER + (
            "01/06/2024,MERGER OF SOMETHING,FOO,Some merger,Cash,,,,,,0,0,01/06/2024\n"
        )
        import_csv(session, broker=Broker.FIDELITY, account_id=usd_account, content=content)
        lines = [r for r in caplog.records if "import finished with problems" in r.getMessage()]
        assert len(lines) == 1
        assert lines[0].levelname == "WARNING"
        assert "MERGER OF SOMETHING" in lines[0].getMessage()
        assert "Some merger" not in lines[0].getMessage()  # raw row text stays out

    def test_eu_locale_amount_reported(
        self, session: Session, usd_account: int, fx_seeded: None
    ) -> None:
        # Audit D5: an EU-locale amount is reported, not silently mis-parsed.
        content = _FIDELITY_HEADER + (
            '01/05/2024,INTEREST EARNED,,Interest,Cash,,,,,,"1.234,56",0,01/05/2024\n'
        )
        result = import_csv(
            session, broker=Broker.FIDELITY, account_id=usd_account, content=content
        )
        # The strict parser rejects it; the flexible reader then reads the
        # comma decimal correctly (keeping Fidelity's US dates) and says so.
        assert result.inserted == 1
        assert not result.errors
        assert any("flexible importer" in w.message for w in result.warnings)
        txn = transactions_repo.list_transactions(session, account_id=usd_account)[-1]
        assert txn.date == date(2024, 1, 5)
        assert txn.net_native == Decimal("1234.56")

    def test_reconciliation_warning_still_imports(
        self, session: Session, usd_account: int, fx_seeded: None
    ) -> None:
        # Audit D4: a buy whose Net Amount doesn't reconcile with
        # Shares × Share Price is imported but flagged. Use Vanguard, whose
        # parser takes the price from the file verbatim (Fidelity recomputes
        # price from the amount, so its trades always self-reconcile).
        content = (
            "Account Number,Trade Date,Settlement Date,Transaction Type,"
            "Transaction Description,Investment Name,Symbol,Shares,Share Price,"
            "Principal Amount,Commission Fees,Net Amount\n"
            "123,01/05/2024,01/07/2024,Buy,Bought,VANGUARD TOTAL STOCK MARKET ETF,"
            "VTI,5,100,,0,-5000\n"
        )
        result = import_csv(
            session, broker=Broker.VANGUARD, account_id=usd_account, content=content
        )
        assert result.inserted >= 1
        assert any("reconcile" in w.message for w in result.warnings)

    def test_unresolved_symbol_surfaced(
        self, session: Session, usd_account: int, fx_seeded: None
    ) -> None:
        # Audit D2: a symbol the data provider can't resolve (delisted/typo) is
        # surfaced rather than left as a silent ``unknown`` stub. Simulate an
        # empty yfinance payload by patching the enrichment fetch to None.
        content = _FIDELITY_HEADER + (
            "01/05/2024,YOU BOUGHT ZZZZ,ZZZZ,Delisted thing,Cash,"
            "1.00000,100.00,0.00,0.00,0.00,-100.00,0.00,01/07/2024\n"
        )
        with patch.object(
            instrument_enrichment_service, "fetch_instrument_info", return_value=None
        ):
            result = import_csv(
                session, broker=Broker.FIDELITY, account_id=usd_account, content=content
            )
        assert result.inserted == 1
        assert "ZZZZ" in result.unresolved_symbols


class TestImportVanguard:
    def test_import_drops_sweeps_and_synthesizes_settlement(
        self, session: Session, usd_account: int, fx_seeded: None
    ) -> None:
        content = (FIXTURE_DIR / "vanguard_sample.csv").read_text()
        result = import_csv(
            session, broker=Broker.VANGUARD, account_id=usd_account, content=content
        )
        # 5 real ledger rows (Buy, Dividend, Reinvestment, Funds Received,
        # Sell) survive; the 2 broker sweep rows are dropped. Each real row
        # that moves cash gains a synthesized VMFXX settlement leg, so 5 + 5.
        assert result.inserted == 10
        assert result.sweeps_dropped == 2
        # The reconstructed VMFXX settlement balance = 2000 deposited + 450
        # sold − 1100 bought (the dividend/reinvest pair nets to zero).
        vmfxx_shares = sum(
            (t.quantity or Decimal(0))
            for t in session.scalars(select(Transaction)).all()
            if t.instrument is not None and t.instrument.symbol == "VMFXX"
        )
        assert vmfxx_shares == Decimal("1350")


class TestImportVanguardXlsx:
    """v1.4: Vanguard Full-History XLSX import (the >18-month workaround)."""

    @staticmethod
    def _xlsx_bytes() -> bytes:
        # Build a tiny in-memory workbook in the Full-History layout.
        from io import BytesIO

        import openpyxl

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append(("Custom report created on: 05/27/2026.",))
        ws.append(("Settled from 01/01/2024 to 05/27/2026.",))
        ws.append(())
        ws.append(
            (
                "Settlement date",
                "Trade date",
                "Symbol",
                "Name",
                "Transaction type",
                "Account type",
                "Quantity",
                "Price",
                "Commission & fees**",
                "Amount",
            )
        )
        ws.append(
            (
                "01/05/2024",
                "01/05/2024",
                "VMFXX",
                "Vanguard Federal Money Market Fund (Settlement Fund)",
                "Sweep in",
                "CASH",
                "",
                "",
                "",
                "-$1,100.0000",
            )
        )
        ws.append(
            (
                "01/05/2024",
                "01/05/2024",
                "",
                "To: SAMPLE BANK, NA",
                "Funds Received",
                "CASH",
                "",
                "",
                "",
                "$1,100.0000",
            )
        )
        ws.append(
            (
                "01/05/2024",
                "01/03/2024",
                "VTI",
                "VANGUARD TOTAL STOCK MARKET ETF",
                "Buy",
                "CASH",
                "5.0000",
                "$220.0000",
                "Free",
                "-$1,100.0000",
            )
        )
        buf = BytesIO()
        wb.save(buf)
        return buf.getvalue()

    def test_import_dispatches_on_zip_magic(
        self, session: Session, usd_account: int, fx_seeded: None
    ) -> None:
        result = import_csv(
            session,
            broker=Broker.VANGUARD,
            account_id=usd_account,
            content=self._xlsx_bytes(),
        )
        # Buy + Funds Received survive (1 sweep dropped); each gains a
        # synthesized VMFXX settlement leg ⇒ 4 inserted.
        assert result.inserted == 4
        assert result.sweeps_dropped == 1
        assert result.unknown_actions == []
        # 1100 swept in by the deposit and 1100 swept out by the VTI buy net
        # to a zero settlement balance.
        vmfxx_shares = sum(
            (t.quantity or Decimal(0))
            for t in session.scalars(select(Transaction)).all()
            if t.instrument is not None and t.instrument.symbol == "VMFXX"
        )
        assert vmfxx_shares == Decimal("0")

    def test_reimport_dedupes(self, session: Session, usd_account: int, fx_seeded: None) -> None:
        data = self._xlsx_bytes()
        import_csv(session, broker=Broker.VANGUARD, account_id=usd_account, content=data)
        result = import_csv(session, broker=Broker.VANGUARD, account_id=usd_account, content=data)
        assert result.inserted == 0
        # Both real rows and their synthesized VMFXX legs dedupe on re-import.
        assert result.duplicates == 4
