"""Presentation-layer query: ledger rows shaped for the ``/transactions``
AG-Grid table.

Lives next to the page (not in `repositories/`) because it joins three
ORM models into a UI-shaped dict. Keeping it here also makes it easy to
unit-test without spinning up NiceGUI.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy.orm import Session

from investment_dashboard.domain import kinds
from investment_dashboard.domain.currency import dual_currency_amounts
from investment_dashboard.domain.money_market import (
    is_settlement_external_id,
)
from investment_dashboard.readmodels.auto_origin import plan_label
from investment_dashboard.readmodels.money_format import currency_symbol, fmt_shares
from investment_dashboard.repositories import recurring_repo, transactions_repo
from investment_dashboard.services import cashflows, fx_service

if TYPE_CHECKING:
    from investment_dashboard.models import Account, Instrument, Transaction

#: Resolver hook for a row's EUR cash leg (contract 7.4 §2). It returns the EUR
#: the row really cost (for example a deposit's FX-pool rate), or ``None`` for
#: "no opinion", in which case the derived ECB path is used. The hook itself
#: being ``None`` means the derived path for every row.
EurAmount = Callable[["Transaction"], Decimal | None]


@dataclass(frozen=True)
class LedgerFilters:
    """User-selected filters from the page's UI controls."""

    account_id: int | None = None
    instrument_symbol: str | None = None
    kind: str | None = None
    source: str | None = None
    start: date | None = None
    end: date | None = None
    hide_settlement_sweeps: bool = True
    #: Case-insensitive substring over symbol, account label, kind and description.
    text: str | None = None


@dataclass(frozen=True)
class LedgerRecord:
    """Raw (unformatted) ledger row — presentation-free counterpart of the
    dicts returned by :func:`list_ledger_rows`.
    """

    id: int | None
    date: date
    account_label: str
    kind: str
    symbol: str
    native_currency: str
    quantity: Decimal | None
    price_native: Decimal | None
    fees_native: Decimal | None
    gross_native: Decimal | None
    net_native: Decimal | None
    net_eur: Decimal | None
    net_usd: Decimal | None
    source: str | None
    # Extra fields for the edit form / v6 API (defaults keep older callers valid).
    account_id: int | None = None
    instrument_id: int | None = None
    settlement_date: date | None = None
    description: str | None = None
    external_id: str | None = None
    #: ``True`` for an auto-generated settlement-sweep leg (``:vmfxx``).
    is_settlement_leg: bool = False
    #: ``True`` when a derived EUR/USD cash leg is missing (no rate on file).
    fx_incomplete: bool = False
    #: Cash leg in EUR / USD derived from ``net_native`` at the row's own date
    #: rate (currency rule); never the frozen legs. ``None`` when no rate.
    cash_eur: Decimal | None = None
    cash_usd: Decimal | None = None
    #: ``True`` for a recurring-plan estimate not yet settled (7.3, P14).
    is_estimate: bool = False
    #: 7.4: where the EUR figure comes from (``your_rate`` | ``pool`` | ``ecb`` |
    #: ``native``); ``None`` before the cash pool exists.
    eur_basis: str | None = None
    #: 7.4: the money trail this row opens (``GET /trail/{kind}/{id}``), or ``None``.
    trail_kind: str | None = None
    #: 7.4.1: added by a recurring plan (estimate or confirmed); the plan and its label.
    is_auto: bool = False
    plan_id: int | None = None
    plan_name: str | None = None
    plan_due_date: str | None = None
    plan_run_open: bool = False


def _plan_names(session: Session, txns: list[Transaction]) -> dict[int, str]:
    ids = {t.estimate_plan_id for t in txns if t.estimate_plan_id is not None}
    names: dict[int, str] = {}
    for pid in ids:
        plan = recurring_repo.get_plan(session, pid)
        if plan is not None:
            names[pid] = plan_label(plan.kind, plan.unit, plan.every)
    return names


def _fmt_money(value: Decimal | None, currency: str, places: int = 2) -> str:
    """Format a currency value with its symbol and a fixed 2-decimal (cent) scale."""
    if value is None:
        return ""
    quant = Decimal(10) ** -places
    return f"{currency_symbol(currency)}{value.quantize(quant):,}"


def _filter_kwargs(filters: LedgerFilters | None) -> dict[str, Any]:
    f = filters or LedgerFilters()
    return {
        "account_id": f.account_id,
        "instrument_symbol": f.instrument_symbol,
        "kind": f.kind,
        "source": f.source,
        "start": f.start,
        "end": f.end,
        "text": f.text,
        "hide_settlement_sweeps": f.hide_settlement_sweeps,
    }


def list_ledger_records(
    session: Session,
    filters: LedgerFilters | None = None,
    *,
    fx_rate: Decimal | None = None,
    limit: int | None = None,
    offset: int = 0,
    sort: str = "date",
    order: str = "desc",
    eur_amount: EurAmount | None = None,
    with_journey: bool = True,
) -> list[LedgerRecord]:
    """Return raw ledger records in newest-first order.

    Both ``net_eur`` and ``net_usd`` are derived from ``net_native`` and the
    EUR→USD rate in force **on each transaction's own date** (forward-filled),
    never from the frozen legs; a USD account's USD is its native amount.
    ``fx_rate`` (current EUR→USD) only fills the USD side of a EUR-native row
    older than the FX history. ``eur_amount`` (see :data:`EurAmount`) can
    replace a row's EUR leg, for example with a deposit's own conversion rate.
    """
    txns = transactions_repo.list_ledger(
        session, **_filter_kwargs(filters), limit=limit, offset=offset, sort=sort, order=order
    )
    eur_to_usd = fx_service.get_rates(session, base="EUR", quote="USD")
    journey = _journey(session) if with_journey and txns else None
    plans = _plan_names(session, list(txns))
    return [
        _with_journey(
            _to_record(
                t,
                eur_to_usd=eur_to_usd,
                fallback_rate=fx_rate,
                eur_amount=eur_amount,
                plan_names=plans,
            ),
            journey,
        )
        for t in txns
    ]


def _journey(session: Session) -> Any:
    from investment_dashboard.readmodels import journey_fields  # noqa: PLC0415

    return journey_fields.inputs_for(session)


def _with_journey(r: LedgerRecord, journey: Any) -> LedgerRecord:
    """7.4 ``eur_basis`` / ``trail_kind`` (unchanged without a cash pool)."""
    if journey is None:
        return r
    from dataclasses import replace  # noqa: PLC0415

    from investment_dashboard.readmodels import journey_fields  # noqa: PLC0415

    fields = journey_fields.record_fields(
        journey,
        txn_id=r.id,
        on=r.date,
        kind=r.kind,
        account_id=r.account_id,
        ccy=r.native_currency,
    )
    return replace(r, **fields)


def count_ledger_records(session: Session, filters: LedgerFilters | None = None) -> int:
    """Number of ledger rows matching ``filters`` (ignores paging)."""
    return transactions_repo.count_ledger(session, **_filter_kwargs(filters))


def get_ledger_record(
    session: Session,
    txn_id: int,
    *,
    fx_rate: Decimal | None = None,
    eur_amount: EurAmount | None = None,
) -> LedgerRecord | None:
    """Return one ledger record by id (settlement legs included), or ``None``."""
    txn = transactions_repo.get_with_relations(session, txn_id)
    if txn is None:
        return None
    eur_to_usd = fx_service.get_rates(session, base="EUR", quote="USD")
    record = _to_record(
        txn,
        eur_to_usd=eur_to_usd,
        fallback_rate=fx_rate,
        eur_amount=eur_amount,
        plan_names=_plan_names(session, [txn]),
    )
    return _with_journey(record, _journey(session))


def list_ledger_rows(
    session: Session,
    filters: LedgerFilters | None = None,
    *,
    fx_rate: Decimal | None = None,
    eur_amount: EurAmount | None = None,
) -> list[dict[str, Any]]:
    """Return ledger rows in newest-first order, ready to hand to AG-Grid.

    ``net_eur`` and ``net_usd`` are both populated per the trade-date FX rate
    (see :func:`list_ledger_records`); ``fx_rate`` is the current EUR→USD spot
    used only as a fallback for rows older than the FX history.
    """
    return [
        _format_record(r)
        for r in list_ledger_records(
            session, filters, fx_rate=fx_rate, eur_amount=eur_amount, with_journey=False
        )
    ]


@dataclass(frozen=True)
class LedgerSummary:
    """Top-of-page KPI numbers for the Transactions ledger.

    ``avg_trade_size_*`` is the mean absolute net amount across *trade*
    rows (buys + sells), which is the figure users intuitively read as
    "average trade size"; cash-only rows are excluded so a string of
    small deposits doesn't drag the number down.
    """

    count: int
    buy_count: int
    sell_count: int
    avg_trade_size_eur: Decimal
    avg_trade_size_usd: Decimal


def summarize_ledger(
    session: Session,
    filters: LedgerFilters | None = None,
    *,
    fx_rate: Decimal | None = None,
    eur_amount: EurAmount | None = None,
) -> LedgerSummary:
    """Aggregate KPI figures for the (optionally filtered) ledger."""
    return summarize_records(
        list_ledger_records(
            session, filters, fx_rate=fx_rate, eur_amount=eur_amount, with_journey=False
        )
    )


def summarize_records(records: list[LedgerRecord]) -> LedgerSummary:
    """:class:`LedgerSummary` over already-loaded records."""
    count = len(records)
    buy_count = sum(1 for r in records if r.kind == kinds.BUY)
    sell_count = sum(1 for r in records if r.kind == kinds.SELL)
    trades = [r for r in records if r.kind in (kinds.BUY, kinds.SELL)]
    eur_amounts = [abs(r.net_eur) for r in trades if r.net_eur is not None]
    usd_amounts = [abs(r.net_usd) for r in trades if r.net_usd is not None]
    avg_eur = (sum(eur_amounts, Decimal(0)) / len(eur_amounts)) if eur_amounts else Decimal(0)
    avg_usd = (sum(usd_amounts, Decimal(0)) / len(usd_amounts)) if usd_amounts else Decimal(0)
    return LedgerSummary(
        count=count,
        buy_count=buy_count,
        sell_count=sell_count,
        avg_trade_size_eur=avg_eur,
        avg_trade_size_usd=avg_usd,
    )


@dataclass(frozen=True)
class MonthTotal:
    """Count and net cash (both currencies, trade-date FX) of one calendar month."""

    month: str
    count: int
    net_eur: Decimal
    net_usd: Decimal
    #: Some rows of the month had no rate on file and are left out of a sum.
    fx_incomplete: bool


def month_totals(records: list[LedgerRecord]) -> dict[str, MonthTotal]:
    """Per ``YYYY-MM`` totals of ``records`` from their derived cash legs."""
    buckets: dict[str, list[LedgerRecord]] = {}
    for r in records:
        buckets.setdefault(r.date.strftime("%Y-%m"), []).append(r)
    out: dict[str, MonthTotal] = {}
    for month, rows in buckets.items():
        eur = [r.cash_eur for r in rows if r.cash_eur is not None]
        usd = [r.cash_usd for r in rows if r.cash_usd is not None]
        cash_rows = [r for r in rows if r.kind != kinds.SPLIT and r.net_native is not None]
        missing = any(r.cash_eur is None or r.cash_usd is None for r in cash_rows)
        out[month] = MonthTotal(
            month=month,
            count=len(rows),
            net_eur=sum(eur, Decimal(0)),
            net_usd=sum(usd, Decimal(0)),
            fx_incomplete=missing,
        )
    return out


def _reinvested_dividend_value(t: Transaction) -> Decimal | None:
    """Native value of a money-market par-$1 reinvested dividend, else ``None``.

    A settlement money-market fund (VMFXX, SPAXX …) pays its distribution as
    cash that is immediately swept back into more shares at the constant $1.00
    NAV, so the row is booked as a ``dividend_reinvest`` whose *cash flow* nets
    to zero (``net_native == 0``). Valuing the currency legs off that zero makes
    the Activity / Transactions tab show a meaningless €0.00 / $0.00 for a real
    dividend.

    The dividend's actual income is its reinvested value ``quantity × price``
    (shares bought at $1.00), which we surface here so the EUR/USD legs reflect
    the payout. Returns ``None`` for every other row (including normal
    reinvestments, whose ``net_native`` is the genuine non-zero cash used), so
    only this par-value case is special-cased.
    """
    if t.kind != kinds.DIVIDEND_REINVEST:
        return None
    if t.net_native not in (None, Decimal(0)):
        return None
    if t.quantity is None or t.price_native is None:
        return None
    return t.quantity * t.price_native


def _to_record(
    t: Transaction,
    *,
    eur_to_usd: dict[date, Decimal] | None = None,
    fallback_rate: Decimal | None = None,
    eur_amount: EurAmount | None = None,
    plan_names: dict[int, str] | None = None,
) -> LedgerRecord:
    account: Account | None = t.account  # type: ignore[assignment]
    instrument: Instrument | None = t.instrument  # type: ignore[assignment]

    # Derive both currency legs from ``net_native`` and the FX rate on the
    # transaction's own date; the frozen ``net_eur`` / ``net_usd`` legs are
    # never read (P19). The native side is the booked amount; the other side
    # is converted at the trade-date rate so e.g. a USD buy shows the EUR it
    # actually cost that day rather than today's spot. ``fallback_rate``
    # (current spot) only fills the USD side of an old EUR-native row.
    # ``eur_amount`` may replace the EUR leg (a deposit's own conversion rate).
    native_ccy = (account.native_currency if account else "").upper()
    reinvested_value = _reinvested_dividend_value(t)
    display_net_native = reinvested_value if reinvested_value is not None else t.net_native
    if reinvested_value is not None:
        net_eur, net_usd = dual_currency_amounts(
            native_currency=native_ccy,
            net_native=reinvested_value,
            net_eur=None,
            net_usd=None,
            on=t.date,
            eur_to_usd=eur_to_usd or {},
            fallback_rate=fallback_rate,
        )
        cash_eur, cash_usd = net_eur, net_usd
    else:
        net_eur, net_usd = dual_currency_amounts(
            native_currency=native_ccy,
            net_native=t.net_native,
            net_eur=None,
            net_usd=None,
            on=t.date,
            eur_to_usd=eur_to_usd or {},
            fallback_rate=fallback_rate,
        )
        cash_eur = cashflows.derived_eur(t, eur_to_usd)
        cash_usd = cashflows.derived_usd(t, eur_to_usd)
        resolved = eur_amount(t) if eur_amount is not None else None
        if resolved is not None:
            net_eur = cash_eur = resolved
    is_non_cash = t.kind == kinds.SPLIT or display_net_native is None
    return LedgerRecord(
        id=t.id,
        date=t.date,
        account_label=account.account_label if account else "",
        kind=t.kind,
        symbol=instrument.symbol if instrument else "",
        native_currency=native_ccy,
        quantity=t.quantity,
        price_native=t.price_native,
        fees_native=t.fees_native,
        gross_native=t.gross_native,
        net_native=display_net_native,
        net_eur=net_eur,
        net_usd=net_usd,
        source=t.source,
        account_id=t.account_id,
        instrument_id=t.instrument_id,
        settlement_date=t.settlement_date,
        description=t.description,
        external_id=t.external_id,
        is_settlement_leg=is_settlement_external_id(t.external_id),
        fx_incomplete=False if is_non_cash else (cash_eur is None or cash_usd is None),
        cash_eur=cash_eur,
        cash_usd=cash_usd,
        is_estimate=bool(t.is_estimate) and t.kind not in recurring_repo.NEEDS_NO_INPUT_KINDS,
        is_auto=t.estimate_plan_id is not None or t.estimate_due_date is not None,
        plan_id=t.estimate_plan_id,
        plan_due_date=t.estimate_due_date.isoformat() if t.estimate_due_date else None,
        plan_run_open=bool(t.is_estimate) and t.estimate_plan_id is not None,
        plan_name=(plan_names or {}).get(t.estimate_plan_id) if t.estimate_plan_id else None,
    )


def _format_record(r: LedgerRecord) -> dict[str, Any]:
    ccy = r.native_currency
    return {
        "id": r.id,
        "date": r.date.isoformat(),
        "account": r.account_label,
        "kind": r.kind,
        "symbol": r.symbol,
        "qty": fmt_shares(r.quantity),
        "price": _fmt_money(r.price_native, ccy),
        "fees": _fmt_money(r.fees_native, ccy),
        "gross": _fmt_money(r.gross_native, ccy),
        "net": _fmt_money(r.net_native, ccy),
        "net_eur": _fmt_money(r.net_eur, "EUR"),
        "net_usd": _fmt_money(r.net_usd, "USD"),
        "source": r.source,
    }
