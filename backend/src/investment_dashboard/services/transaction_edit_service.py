"""Manual transaction create / edit / delete (extracted from the NiceGUI page).

Orchestrates the write path for hand-entered ledger rows: reconcile the
quantity / price / total the user typed, apply the kind's sign, freeze the EUR
and USD legs at the trade-date rate, insert or update the row, and keep the
paired money-market settlement leg (``:vmfxx`` external-id convention) in
lock-step. Pure maths lives in :mod:`manual_entry`; this module adds the DB
orchestration. No UI imports.

Imported rows are editable too (as in v5): the settlement leg is found through
the pre-edit identity, so an imported cash move and its sweep stay paired.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy.orm import Session

from investment_dashboard.activity_log import activity
from investment_dashboard.domain.kinds import TransactionKind, TransactionSource
from investment_dashboard.domain.money_market import (
    MANUAL_SETTLEMENT_DESCRIPTION_PREFIX,
    settlement_external_id_for,
)
from investment_dashboard.errors import NotFoundError, ValidationError
from investment_dashboard.repositories import accounts_repo, instruments_repo, transactions_repo
from investment_dashboard.services import (
    holding_values_service,
    intraday_snapshots_service,
    manual_entry,
    snapshots_service,
    transaction_fx_service,
)

if TYPE_CHECKING:
    from investment_dashboard.models import Transaction

NO_MONEY_MARKET_WARNING = "No money-market fund on this account yet - logged the cash move only."


class TransactionEditError(ValidationError):
    """The submitted transaction is invalid (maps to HTTP 422)."""


class TransactionNotFoundError(NotFoundError):
    """No transaction (or account) with the given id."""


@dataclass(frozen=True)
class TransactionInput:
    """What the user typed: positive magnitudes, the server applies signs."""

    account_id: int
    date: date
    kind: str
    symbol: str | None = None
    quantity: Decimal | None = None
    price: Decimal | None = None
    total: Decimal | None = None
    fees: Decimal | None = None
    description: str | None = None
    route_money_market: bool = False


@dataclass
class TransactionEditResult:
    transaction: Transaction
    warnings: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class _Prepared:
    fields: dict[str, object]
    net_native: Decimal | None
    native_ccy: str
    warnings: list[str]


def _prepare(session: Session, data: TransactionInput) -> _Prepared:
    try:
        kind = TransactionKind(data.kind).value
    except ValueError as exc:
        raise TransactionEditError(f"Unknown transaction kind {data.kind!r}") from exc
    account = accounts_repo.get_account(session, data.account_id)
    if account is None:
        raise TransactionEditError(f"Unknown account_id={data.account_id}")
    symbol = (data.symbol or "").strip().upper()
    fee_mag = data.fees
    quantity: Decimal | None = None
    price_native: Decimal | None = None
    gross_native: Decimal | None = None
    if kind in manual_entry.TRADE_KINDS:
        if not symbol:
            raise TransactionEditError("A symbol is required for buys, sells and reinvestments")
        figs = manual_entry.reconcile_trade(data.quantity, data.price, data.total)
        if figs.error:
            raise TransactionEditError(figs.error)
        if figs.quantity is None or figs.price is None or figs.total is None:
            raise TransactionEditError("Enter at least two of quantity, price and total")
        gross = figs.total
        fee = abs(fee_mag) if fee_mag is not None else Decimal(0)
        # A buy/reinvest costs gross + fees; a sale nets gross - fees.
        net_mag = gross - fee if kind == TransactionKind.SELL.value else gross + fee
        net_native = manual_entry.signed_net(kind, net_mag)
        quantity = manual_entry.signed_quantity(kind, figs.quantity)
        price_native = abs(figs.price)
        gross_native = gross
    else:
        if manual_entry.net_sign(kind) != 0 and data.total is None:
            raise TransactionEditError("An amount (total) is required for this kind")
        # Cash-only kind: the "total" is the cash amount.
        net_native = manual_entry.signed_net(kind, data.total)

    native_ccy = account.native_currency
    instrument_id: int | None = None
    if symbol:
        instrument_id = instruments_repo.get_or_create(session, symbol=symbol).id
    legs = transaction_fx_service.compute_legs(
        session, native_currency=native_ccy, net_native=net_native, on=data.date
    )
    warnings: list[str] = []
    if not legs.complete:
        warnings.append(
            f"FX rate missing for {data.date.isoformat()}: the EUR/USD figures "
            "will show once rates are available."
        )
    fields: dict[str, object] = {
        "account_id": data.account_id,
        "date": data.date,
        "kind": kind,
        "instrument_id": instrument_id,
        "quantity": quantity,
        "price_native": price_native,
        "gross_native": gross_native,
        "fees_native": abs(fee_mag) if fee_mag is not None else None,
        "net_native": net_native,
        # P19: EUR/USD are derived from ``net_native`` at report time.
        "fx_rate_to_eur": None,
        "net_eur": None,
        "net_usd": None,
        "description": (data.description or "").strip() or None,
    }
    return _Prepared(fields, net_native, native_ccy, warnings)


def _note_change(action: str, txn_id: int, on: date, kind: str, account_id: int) -> None:
    """One ``changes.log`` line per ledger edit (B-021): ids and kind, never amounts."""
    activity("changes").info(
        "transaction %s: id=%s date=%s kind=%s account_id=%s",
        action,
        txn_id,
        on.isoformat(),
        kind,
        account_id,
    )


def _after_write(
    session: Session, affected: set[date], instrument_ids: Iterable[int | None] = ()
) -> None:
    snapshots_service.invalidate_for_trade_dates(session, affected)
    # The per-holding daily values of every instrument touched: the edited row's
    # (before and after), and any row still booked on an affected date in its
    # accounts (the paired money-market settlement leg).
    touched = set(instrument_ids)
    for on in affected:
        touched.update(
            t.instrument_id for t in transactions_repo.list_transactions(session, start=on, end=on)
        )
    if affected:
        since = min(affected)
        holding_values_service.invalidate_instruments_for_trades(
            session, [(iid, since) for iid in touched]
        )
    intraday_snapshots_service.clear_week_samples(
        session, from_date=min(affected) if affected else None
    )


def after_write(
    session: Session, affected: set[date], instrument_ids: Iterable[int | None] = ()
) -> None:
    """Public hook: drop cached valuations after ledger rows changed on ``affected`` dates."""
    _after_write(session, affected, instrument_ids)


def create(session: Session, data: TransactionInput) -> TransactionEditResult:
    """Insert a manual transaction (and optionally its money-market leg)."""
    prep = _prepare(session, data)
    txn = transactions_repo.new_transaction(source=TransactionSource.MANUAL, **prep.fields)
    inserted = transactions_repo.insert_transaction(session, txn)
    if inserted is None:  # pragma: no cover - manual rows carry no external_id
        raise TransactionEditError("Duplicate transaction")
    warnings = list(prep.warnings)
    if data.route_money_market and manual_entry.money_market_leg(data.kind, prep.net_native):
        wrote = maybe_money_market_leg(
            session,
            parent=inserted,
            kind=data.kind,
            net_native=prep.net_native,
            native_ccy=prep.native_ccy,
            txn_date=data.date,
        )
        if not wrote:
            warnings.append(NO_MONEY_MARKET_WARNING)
    _after_write(session, {data.date}, [inserted.instrument_id])
    _note_change("created", inserted.id, data.date, data.kind, data.account_id)
    return TransactionEditResult(inserted, warnings)


def update(session: Session, txn_id: int, data: TransactionInput) -> TransactionEditResult:
    """Replace the editable fields of ``txn_id`` and re-sync its settlement leg."""
    existing = transactions_repo.get_transaction(session, txn_id)
    if existing is None:
        raise TransactionNotFoundError(f"Transaction {txn_id} not found")
    old_account_id = existing.account_id
    old_external_id = existing.external_id
    old_kind = existing.kind
    old_date = existing.date
    old_net_native = existing.net_native
    old_instrument_id = existing.instrument_id
    old_leg = find_existing_settlement_leg(
        session,
        account_id=existing.account_id,
        external_id=existing.external_id,
        on=existing.date,
        net_native=existing.net_native,
    )
    old_leg_instrument_id = old_leg.instrument_id if old_leg is not None else None
    prep = _prepare(session, data)
    updated = transactions_repo.update_transaction(session, txn_id, **prep.fields)
    if updated is None:  # pragma: no cover - checked above
        raise TransactionNotFoundError(f"Transaction {txn_id} not found")
    # A hand-edited imported row is the user's now: undoing its import keeps it.
    updated.import_batch_id = None
    # Keep the paired (often hidden) settlement leg in lock-step with the cash it
    # mirrors, so an edit can't silently diverge the money-market balance.
    warnings = list(prep.warnings)
    leg = resync_settlement_leg(
        session,
        parent=updated,
        old_account_id=old_account_id,
        old_external_id=old_external_id,
        old_date=old_date,
        old_net_native=old_net_native,
        native_ccy=prep.native_ccy,
        old_kind=old_kind,
        warnings=warnings,
    )
    # An edit can now need a leg it never had (a deposit saved without one, or a kind
    # changed into a cash move): book it when asked, like on create.
    if (
        leg is None
        and old_leg is None
        and data.route_money_market
        and manual_entry.money_market_leg(updated.kind, updated.net_native)
    ):
        wrote = maybe_money_market_leg(
            session,
            parent=updated,
            kind=updated.kind,
            net_native=updated.net_native,
            native_ccy=prep.native_ccy,
            txn_date=data.date,
            is_estimate=bool(updated.is_estimate),
        )
        if not wrote:
            warnings.append(NO_MONEY_MARKET_WARNING)
    _after_write(
        session,
        {data.date, old_date},
        [old_instrument_id, updated.instrument_id, old_leg_instrument_id],
    )
    _note_change("updated", txn_id, data.date, data.kind, data.account_id)
    return TransactionEditResult(updated, warnings)


def delete(session: Session, txn_id: int) -> bool:
    """Delete ``txn_id`` and its paired settlement leg. ``False`` if not found."""
    parent = transactions_repo.get_transaction(session, txn_id)
    if parent is None:
        return False
    parent_date = parent.date
    parent_kind = parent.kind
    parent_account_id = parent.account_id
    touched: list[int | None] = [parent.instrument_id]
    leg = find_existing_settlement_leg(
        session,
        account_id=parent.account_id,
        external_id=parent.external_id,
        on=parent.date,
        net_native=parent.net_native,
    )
    if leg is not None and leg.id != parent.id:
        touched.append(leg.instrument_id)
        session.delete(leg)
        session.flush()
    transactions_repo.delete_transaction(session, txn_id)
    _after_write(session, {parent_date}, touched)
    _note_change("deleted", txn_id, parent_date, parent_kind, parent_account_id)
    return True


def maybe_money_market_leg(
    session: Session,
    *,
    parent: Transaction,
    kind: str,
    net_native: Decimal | None,
    native_ccy: str,
    txn_date: date,
    is_estimate: bool = False,
) -> bool:
    """Create the paired money-market settlement leg for a cash move.

    Returns ``True`` when a leg was written. The leg is linked to ``parent`` via
    the ``:vmfxx`` external-id convention so a later edit/delete of the parent
    can find it (and so the ledger hides it by default, like importer sweeps).
    """
    leg = manual_entry.money_market_leg(kind, net_native)
    if leg is None:
        return False
    mm_instrument = transactions_repo.find_account_money_market_instrument(
        session, parent.account_id
    )
    if mm_instrument is None:
        return False
    # Give the parent a stable external_id (if it has none) so the leg can be
    # linked to it; manual rows otherwise carry no external_id.
    if parent.external_id is None:
        parent.external_id = f"manual:{parent.id}"
        session.flush()
    mm_txn = transactions_repo.new_transaction(
        account_id=parent.account_id,
        date=txn_date,
        kind=leg.kind,
        instrument_id=mm_instrument.id,
        quantity=leg.quantity,
        price_native=leg.price,
        net_native=leg.net_native,
        description=f"{MANUAL_SETTLEMENT_DESCRIPTION_PREFIX} · {mm_instrument.symbol}",
        external_id=settlement_external_id_for(parent.external_id),
        source=TransactionSource.MANUAL,
    )
    mm_txn.is_estimate = is_estimate  # an est. parent's leg stays est. until it is settled
    return transactions_repo.insert_transaction(session, mm_txn) is not None


def find_existing_settlement_leg(
    session: Session,
    *,
    account_id: int,
    external_id: str | None,
    on: date,
    net_native: Decimal | None,
) -> Transaction | None:
    """Locate the settlement leg paired to a parent, new or legacy.

    First tries the ``:vmfxx`` external-id link (imported rows and post-v3.2.0
    manual rows); falls back to matching a legacy manual auto-leg by its
    description marker, account, date and opposite ``net_native``.
    """
    leg = transactions_repo.find_settlement_leg(
        session, account_id=account_id, parent_external_id=external_id
    )
    if leg is not None:
        return leg
    if net_native is None:
        return None
    return transactions_repo.find_legacy_settlement_leg(
        session, account_id=account_id, on=on, parent_net_native=net_native
    )


def resync_settlement_leg(
    session: Session,
    *,
    parent: Transaction,
    old_account_id: int,
    old_external_id: str | None,
    old_date: date,
    old_net_native: Decimal | None,
    native_ccy: str,
    old_kind: str | None = None,
    warnings: list[str] | None = None,
) -> Transaction | None:
    """Re-derive the parent's settlement leg after an edit, or drop it.

    Found via the *pre-edit* identity. The leg is deleted when the edited parent no
    longer moves cash, when a cash-move kind changed away to a kind that needs no leg,
    or when its new account has no money-market fund. Otherwise its date, account,
    fund, kind, quantity, estimate flag and ``external_id`` link are recomputed so the
    settlement balance never drifts. Returns the surviving leg, or ``None``.
    """
    leg = find_existing_settlement_leg(
        session,
        account_id=old_account_id,
        external_id=old_external_id,
        on=old_date,
        net_native=old_net_native,
    )
    if leg is None or leg.id == parent.id:
        return None
    values = manual_entry.settlement_leg_values(parent.net_native)
    kind_left_cash_moves = (
        old_kind in manual_entry.MONEY_MARKET_TRIGGER_KINDS
        and parent.kind not in manual_entry.MONEY_MARKET_TRIGGER_KINDS
    )
    if values is None or kind_left_cash_moves:
        session.delete(leg)
        session.flush()
        return None
    if parent.account_id != old_account_id:
        fund = transactions_repo.find_account_money_market_instrument(session, parent.account_id)
        if fund is None:
            session.delete(leg)
            session.flush()
            if warnings is not None:
                warnings.append(NO_MONEY_MARKET_WARNING)
            return None
        if leg.instrument_id != fund.id:
            leg.instrument_id = fund.id
            if (leg.description or "").startswith(MANUAL_SETTLEMENT_DESCRIPTION_PREFIX):
                leg.description = f"{MANUAL_SETTLEMENT_DESCRIPTION_PREFIX} · {fund.symbol}"
    # Keep the link by external_id (a legacy manual pair is upgraded to it).
    if parent.external_id is None:
        parent.external_id = f"manual:{parent.id}"
    link = settlement_external_id_for(parent.external_id)
    leg.import_batch_id = None  # follows its edited parent out of the import batch
    leg.account_id = parent.account_id
    leg.date = parent.date
    leg.kind = values.kind
    leg.quantity = values.quantity
    leg.price_native = values.price
    leg.net_native = values.net_native
    leg.external_id = link
    leg.is_estimate = bool(parent.is_estimate)
    # P19: EUR/USD are derived from ``net_native`` at report time (as on create).
    leg.fx_rate_to_eur = None
    leg.net_eur = None
    leg.net_usd = None
    session.flush()
    return leg
