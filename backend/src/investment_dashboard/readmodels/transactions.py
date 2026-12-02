"""Transactions read-model — raw ledger rows with optional USD column."""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from investment_dashboard.readmodels._context import ReadModelContext, build_context
from investment_dashboard.readmodels._serialize import dec
from investment_dashboard.readmodels.queries.ledger_query import (
    EurAmount,
    LedgerFilters,
    LedgerRecord,
    get_ledger_record,
    list_ledger_records,
    month_totals,
    summarize_records,
)
from investment_dashboard.services import cash_pool_service


def _deposit_eur_amount(session: Session) -> EurAmount | None:
    """EUR resolver from the cash pool (7.4): deposits at your rate, buys at their pool cost.

    A matched deposit gives the FX pool's effective EUR; a buy (when
    ``fx.holding_cost_basis = pool``) minus the euros that bought its dollars.
    Every other row returns ``None`` and takes the derived ECB path. ``None``
    (no resolver) when there is nothing to resolve.
    """
    snapshot = cash_pool_service.build_pool_snapshot(session)
    if not cash_pool_service.deposit_eur(snapshot) and not cash_pool_service.buy_eur_costs(
        snapshot
    ):
        return None
    return cash_pool_service.pool_eur_amount(snapshot)


def _record_dict(r: LedgerRecord) -> dict[str, Any]:
    return {
        "id": r.id,
        "date": r.date.isoformat(),
        "account": r.account_label,
        "kind": r.kind,
        "symbol": r.symbol,
        "quantity": dec(r.quantity),
        "price_native": dec(r.price_native),
        "fees_native": dec(r.fees_native),
        "gross_native": dec(r.gross_native),
        "net_native": dec(r.net_native),
        "net_eur": dec(r.net_eur),
        "net_usd": dec(r.net_usd),
        "source": r.source,
        "eur_basis": r.eur_basis,
        "trail_kind": r.trail_kind,
    }


def build(
    session: Session,
    *,
    context: ReadModelContext | None = None,
    filters: LedgerFilters | None = None,
) -> dict[str, Any]:
    """Return the JSON-serializable transactions read-model."""
    ctx = context or build_context(session)
    rows = list_ledger_records(
        session, filters, fx_rate=ctx.fx_rate_eur_usd, eur_amount=_deposit_eur_amount(session)
    )
    return {"rows": [_record_dict(r) for r in rows]}


def _detail_dict(r: LedgerRecord) -> dict[str, Any]:
    """The full row used by the v6 API (list rows and the edit form)."""
    return {
        "id": r.id,
        "date": r.date.isoformat(),
        "settlement_date": r.settlement_date.isoformat() if r.settlement_date else None,
        "account_id": r.account_id,
        "account": r.account_label,
        "instrument_id": r.instrument_id,
        "kind": r.kind,
        "symbol": r.symbol,
        "currency": r.native_currency,
        "quantity": dec(r.quantity),
        "price_native": dec(r.price_native),
        "fees_native": dec(r.fees_native),
        "gross_native": dec(r.gross_native),
        "net_native": dec(r.net_native),
        "net_eur": dec(r.net_eur),
        "net_usd": dec(r.net_usd),
        "source": r.source,
        "description": r.description,
        "external_id": r.external_id,
        "is_settlement_leg": r.is_settlement_leg,
        "fx_incomplete": r.fx_incomplete,
        "cash_eur": dec(r.cash_eur),
        "cash_usd": dec(r.cash_usd),
        "is_estimate": r.is_estimate,
        "is_auto": r.is_auto,
        "plan_id": r.plan_id,
        "plan_name": r.plan_name,
        "plan_due_date": r.plan_due_date,
        "plan_run_open": r.plan_run_open,
        "eur_basis": r.eur_basis,
        "trail_kind": r.trail_kind,
    }


def build_page(
    session: Session,
    *,
    context: ReadModelContext | None = None,
    filters: LedgerFilters | None = None,
    limit: int = 50,
    offset: int = 0,
    sort: str = "date",
    order: str = "desc",
) -> dict[str, Any]:
    """Paged transactions with a filter-wide summary and month totals.

    ``sort`` / ``order`` apply to the whole filtered set (server-side), so a
    page is a true slice of the sorted ledger. ``months`` holds the totals of
    every month that appears on this page, computed over the full filter (not
    only the rows on the page).
    """
    ctx = context or build_context(session)
    eur_amount = _deposit_eur_amount(session)
    rows = list_ledger_records(
        session,
        filters,
        fx_rate=ctx.fx_rate_eur_usd,
        eur_amount=eur_amount,
        limit=limit,
        offset=offset,
        sort=sort,
        order=order,
    )
    every = list_ledger_records(
        session, filters, fx_rate=ctx.fx_rate_eur_usd, eur_amount=eur_amount
    )
    summary = summarize_records(every)
    totals = month_totals(every)
    page_months = list(dict.fromkeys(r.date.strftime("%Y-%m") for r in rows))
    return {
        "summary": {
            "count": summary.count,
            "buy_count": summary.buy_count,
            "sell_count": summary.sell_count,
            "avg_trade_size_eur": dec(summary.avg_trade_size_eur),
            "avg_trade_size_usd": dec(summary.avg_trade_size_usd),
        },
        "rows": [_detail_dict(r) for r in rows],
        "months": [
            {
                "month": m,
                "count": totals[m].count,
                "net_eur": dec(totals[m].net_eur),
                "net_usd": dec(totals[m].net_usd),
                "fx_incomplete": totals[m].fx_incomplete,
            }
            for m in page_months
        ],
        "total": len(every),
        "limit": limit,
        "offset": offset,
        "sort": sort,
        "order": order,
    }


def build_all(session: Session, *, context: ReadModelContext | None = None) -> dict[str, Any]:
    """Every ledger row (sweeps included, newest first) for client-side filter / sort / paging."""
    ctx = context or build_context(session)
    rows = list_ledger_records(
        session,
        LedgerFilters(hide_settlement_sweeps=False),
        fx_rate=ctx.fx_rate_eur_usd,
        eur_amount=_deposit_eur_amount(session),
        sort="date",
        order="desc",
    )
    return {"rows": [_detail_dict(r) for r in rows]}


def build_one(session: Session, txn_id: int) -> dict[str, Any] | None:
    """One transaction in the detail shape, or ``None`` if it doesn't exist."""
    ctx = build_context(session)
    record = get_ledger_record(
        session, txn_id, fx_rate=ctx.fx_rate_eur_usd, eur_amount=_deposit_eur_amount(session)
    )
    return None if record is None else _detail_dict(record)
