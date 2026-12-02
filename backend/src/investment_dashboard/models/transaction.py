"""Transaction model — the unified ledger.

Every position change, dividend, and cash movement is one row here. See spec
§4.1 for the kind enum and sign conventions.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from investment_dashboard.domain.kinds import TransactionKind, TransactionSource
from investment_dashboard.models.base import LedgerBase as Base

if TYPE_CHECKING:
    from investment_dashboard.models.account import Account
    from investment_dashboard.models.instrument import Instrument


_KIND_VALUES = ",".join(f"'{k.value}'" for k in TransactionKind)
_SOURCE_VALUES = ",".join(f"'{s.value}'" for s in TransactionSource)


class Transaction(Base):
    __tablename__ = "transactions"
    __table_args__ = (
        UniqueConstraint(
            "account_id",
            "external_id",
            name="uq_transactions_account_external",
        ),
        CheckConstraint(f"kind IN ({_KIND_VALUES})", name="ck_transactions_kind"),
        CheckConstraint(f"source IN ({_SOURCE_VALUES})", name="ck_transactions_source"),
        UniqueConstraint(
            "estimate_plan_id",
            "estimate_due_date",
            "estimate_leg_id",
            name="uq_transactions_estimate_plan_due",
        ),
        Index("ix_transactions_date", "date"),
        Index("ix_transactions_instrument_id", "instrument_id"),
        Index("ix_transactions_account_date", "account_id", "date"),
        Index("ix_transactions_import_batch_id", "import_batch_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    account_id: Mapped[int] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False
    )
    date: Mapped[date] = mapped_column(Date, nullable=False)
    settlement_date: Mapped[date | None] = mapped_column(Date)

    kind: Mapped[str] = mapped_column(String(32), nullable=False)

    instrument_id: Mapped[int | None] = mapped_column(
        ForeignKey("instruments.id", ondelete="RESTRICT")
    )

    quantity: Mapped[Decimal | None] = mapped_column(Numeric(18, 8))
    price_native: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))
    gross_native: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))
    fees_native: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))
    net_native: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))

    fx_rate_to_eur: Mapped[Decimal | None] = mapped_column(Numeric(12, 8))
    net_eur: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))
    #: Frozen USD leg of the cash movement, valued at the **trade-date**
    #: EUR→USD rate. For USD-native accounts this is exactly ``net_native``
    #: (USD is the booked currency — see spec §4.1 and the v2.9 "freeze the
    #: native leg" change); for every other currency it is derived once at
    #: write time and never recomputed. Read paths prefer this column and
    #: only fall back to live FX derivation when it is ``NULL`` (a row that
    #: predates the backfill or was written while FX history had a gap).
    net_usd: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))

    description: Mapped[str | None] = mapped_column(String(512))
    external_id: Mapped[str | None] = mapped_column(String(128))
    source: Mapped[str] = mapped_column(String(32), nullable=False)
    #: Loose reference to ``import_batches.id`` (migration 0020); ``None`` for
    #: manual rows, older imports and imported rows edited by hand since.
    import_batch_id: Mapped[int | None] = mapped_column(Integer)

    #: Recurring-plan estimate (7.3, P14): written automatically at a due date's settled
    #: close, flagged until the owner settles it (import or typed figures).
    #: ``estimate_plan_id`` goes ``NULL`` when the plan is deleted; the due date stays.
    estimate_plan_id: Mapped[int | None] = mapped_column(
        ForeignKey("recurring_plans.id", ondelete="SET NULL")
    )
    estimate_due_date: Mapped[date | None] = mapped_column(Date)
    #: The buy plan leg an est. buy came from (0 for any other row), so one due date can
    #: hold several buys; a plain integer, not a FK, so history survives a leg edit.
    estimate_leg_id: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0"), default=0
    )
    is_estimate: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("0"), default=False
    )
    #: 7.5.0: the time of day (ET, ``HH:MM``) an est. buy was priced at; ``NULL`` = the close.
    estimate_price_time: Mapped[str | None] = mapped_column(String(5))

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False),
        server_default=func.current_timestamp(),
        nullable=False,
    )

    account: Mapped[Account] = relationship(back_populates="transactions")
    instrument: Mapped[Instrument | None] = relationship(back_populates="transactions")

    def __repr__(self) -> str:  # pragma: no cover
        return (
            f"<Transaction {self.id} {self.date} {self.kind} "
            f"acct={self.account_id} inst={self.instrument_id}>"
        )
