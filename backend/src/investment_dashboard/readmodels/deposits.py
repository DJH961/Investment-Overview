"""Deposits read-model — contribution KPIs + raw cash-flow rows."""

from __future__ import annotations

from bisect import bisect_right
from collections import defaultdict
from collections.abc import Callable
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session

from investment_dashboard.domain import dividends as dividends_domain
from investment_dashboard.readmodels import auto_origin
from investment_dashboard.readmodels._context import ReadModelContext, build_context
from investment_dashboard.readmodels._serialize import dec
from investment_dashboard.readmodels.queries.deposits_query import (
    DepositRecord,
    DepositSummary,
    compute_summary,
    list_deposit_records,
)
from investment_dashboard.repositories import transactions_repo
from investment_dashboard.services import (
    cashflows,
    fx_conversion_service,
    fx_service,
    positions_service,
)
from investment_dashboard.services.metrics_service import compute_portfolio_metrics

ZERO = Decimal(0)

#: ``kind`` filter values; ``transfer`` covers both directions.
KIND_FILTERS: dict[str, frozenset[str]] = {
    "deposit": frozenset({"deposit"}),
    "withdrawal": frozenset({"withdrawal"}),
    "transfer": frozenset({"transfer_in", "transfer_out"}),
}


def _conversion_info(session: Session) -> dict[int, dict[str, Any]]:
    """Per USD deposit id: the conversion batches it was paid from and its rate.

    Empty when no conversions are recorded (then no deposit claims a source).
    ``effective_rate`` is USD per EUR actually obtained; ``rate_source`` is
    ``"conversions"``, ``"ecb"`` (pool did not cover it) or ``"mixed"``.
    """
    report = fx_conversion_service.pool_report(session)
    if not report.conversions:
        return {}
    dates = {c.id: c.date for c in report.conversions}
    info: dict[int, dict[str, Any]] = {}
    for m in report.result.deposits:
        if not m.matched:
            source = "ecb"
        elif m.is_fallback:
            source = "mixed"
        else:
            source = "conversions"
        info[m.deposit_id] = {
            "effective_rate": None if m.rate_missing else dec(m.blended_rate),
            "rate_source": source,
            "conversion_batches": [
                {
                    "conversion_id": sl.conversion_id,
                    "date": dates[sl.conversion_id].isoformat(),
                    "usd": dec(sl.usd),
                    "eur": dec(sl.eur),
                }
                for sl in m.matched
            ],
        }
    return info


def _ecb_lookup(session: Session) -> Callable[[date], dict[str, Any]]:
    """``on -> {"ecb_rate", "ecb_rate_date"}`` for a USD row, from one load of the fixings.

    Same rule as a conversion's benchmark (``fx_conversion_service.ecb_fixing_for``): the
    fixing dated that day, else the last settled one at most a week before. A reference
    for the reader only; nothing is computed from it here.
    """
    rates = {
        d: r
        for d, r in fx_service.get_settled_rates(session, base="EUR", quote="USD").items()
        if r > 0
    }
    days = sorted(rates)
    lookback = timedelta(days=fx_conversion_service.FIXING_LOOKBACK_DAYS)

    def lookup(on: date) -> dict[str, Any]:
        i = bisect_right(days, on)
        if i == 0 or days[i - 1] < on - lookback:
            return NO_ECB
        day = days[i - 1]
        return {"ecb_rate": dec(rates[day]), "ecb_rate_date": day.isoformat()}

    return lookup


NO_ECB: dict[str, Any] = {"ecb_rate": None, "ecb_rate_date": None}


def _summary_dict(s: DepositSummary) -> dict[str, Any]:
    return {
        "total_contrib_eur": dec(s.total_contrib_eur),
        "ytd_contrib_eur": dec(s.ytd_contrib_eur),
        "mtd_contrib_eur": dec(s.mtd_contrib_eur),
        "total_contrib_usd": dec(s.total_contrib_usd),
        "ytd_contrib_usd": dec(s.ytd_contrib_usd),
        "mtd_contrib_usd": dec(s.mtd_contrib_usd),
    }


def _record_dict(r: DepositRecord) -> dict[str, Any]:
    return {
        "id": r.id,
        "date": r.date.isoformat(),
        "account": r.account_label,
        "kind": r.kind,
        "amount_native": dec(r.amount_native),
        "currency": r.native_currency,
        "amount_eur": dec(r.amount_eur),
        "amount_usd": dec(r.amount_usd) if r.amount_usd is not None else None,
        "description": r.description,
    }


def build(session: Session, *, context: ReadModelContext | None = None) -> dict[str, Any]:
    """Return the JSON-serializable deposits read-model."""
    ctx = context or build_context(session)
    summary = compute_summary(session, today=ctx.as_of)
    rows = list_deposit_records(session)
    return {
        "summary": _summary_dict(summary),
        "rows": [_record_dict(r) for r in rows],
    }


def _summary_for(summary: DepositSummary, ccy: str) -> dict[str, Any]:
    usd = ccy == "USD"
    return {
        "total_contrib": dec(summary.total_contrib_usd if usd else summary.total_contrib_eur),
        "ytd_contrib": dec(summary.ytd_contrib_usd if usd else summary.ytd_contrib_eur),
        "mtd_contrib": dec(summary.mtd_contrib_usd if usd else summary.mtd_contrib_eur),
    }


def _by_year(records: list[DepositRecord], ccy: str, other: str) -> list[dict[str, Any]]:
    """Per-year count and net total in ``ccy`` and ``other`` (newest year first).

    💱 Each row contributes its own trade-date leg (never a converted total); a
    row whose leg cannot be derived counts toward ``count`` but adds nothing.
    """

    def leg(r: DepositRecord, code: str) -> Decimal:
        value = r.amount_usd if code == "USD" else r.amount_eur
        return value if value is not None else ZERO

    count: dict[int, int] = defaultdict(int)
    total: dict[int, Decimal] = defaultdict(lambda: ZERO)
    total_other: dict[int, Decimal] = defaultdict(lambda: ZERO)
    for r in records:
        count[r.date.year] += 1
        total[r.date.year] += leg(r, ccy)
        total_other[r.date.year] += leg(r, other)
    return [
        {
            "year": y,
            "count": count[y],
            "total": dec(total[y]),
            "total_other": dec(total_other[y]),
        }
        for y in sorted(count, reverse=True)
    ]


def build_for_ccy(
    session: Session,
    *,
    ccy: str,
    account_id: int | None = None,
    kind: str | None = None,
    year: int | None = None,
    context: ReadModelContext | None = None,
) -> dict[str, Any]:
    """Deposits summary + rows in one reporting currency.

    ``amount`` is the per-transaction leg in ``ccy`` at the trade-date rate
    (``None`` when it cannot be derived); ``amount_other`` is the same in the
    other reporting currency (second line on the page). Rows keep the native
    amount. ``kind`` / ``year`` / ``account_id`` filter the rows and ``by_year``;
    ``summary`` stays the whole-ledger KPI block.
    """
    ccy = ccy.upper()
    other = "EUR" if ccy == "USD" else "USD"
    ctx = context or build_context(session)
    summary = compute_summary(session, today=ctx.as_of)
    all_records = list_deposit_records(session, account_id=account_id)
    records = [
        r
        for r in all_records
        if (kind is None or r.kind in KIND_FILTERS[kind]) and (year is None or r.date.year == year)
    ]
    usd = ccy == "USD"
    conv = _conversion_info(session)
    auto = auto_origin.for_transactions(session, [r.id for r in records])
    open_runs = auto_origin.open_runs(session, [r.id for r in records])
    ecb = _ecb_lookup(session)
    no_conv: dict[str, Any] = {
        "effective_rate": None,
        "rate_source": None,
        "conversion_batches": [],
    }
    return {
        "ccy": ccy,
        "other_ccy": other,
        "as_of": ctx.as_of.isoformat(),
        "summary": _summary_for(summary, ccy),
        "summary_other": _summary_for(summary, other),
        "years": sorted({r.date.year for r in all_records}, reverse=True),
        "by_year": _by_year(records, ccy, other),
        # 7.4: euros back from cash-outs, whole ledger (0 when there is none).
        "cashed_out_eur": dec(_cashed_out_eur(session)),
        "rows": [
            {
                "id": r.id,
                "date": r.date.isoformat(),
                "account": r.account_label,
                "kind": r.kind,
                "amount_native": dec(r.amount_native),
                "currency": r.native_currency,
                "amount": dec(r.amount_usd if usd else r.amount_eur),
                "amount_other": dec(r.amount_eur if usd else r.amount_usd),
                "description": r.description,
                **(conv.get(r.id, no_conv) if r.id is not None else no_conv),
                **(
                    auto.get(r.id, auto_origin.NOT_AUTO)
                    if r.id is not None
                    else auto_origin.NOT_AUTO
                ),
                "plan_run_open": r.id in open_runs,
                # 7.5.0: the ECB fixing of a USD row's day, shown beside its rate for reference.
                **(ecb(r.date) if r.native_currency == "USD" else NO_ECB),
            }
            for r in records
        ],
    }


def _cashed_out_eur(session: Session) -> Decimal:
    from investment_dashboard.readmodels import journey_fields  # noqa: PLC0415

    inputs = journey_fields.inputs_for(session)
    return ZERO if inputs is None else journey_fields.cashed_out_eur(inputs)


# -- dividends ------------------------------------------------------------------


def _one_year_before(as_of: date) -> date:
    try:
        return as_of.replace(year=as_of.year - 1)
    except ValueError:  # 29 Feb
        return date(as_of.year - 1, 3, 1)


def _dividend_payment(
    t: Any,
    keys: set[tuple[int, int | None, date]],
    eur_to_usd: dict[date, Decimal],
    ccy: str,
    other: str,
) -> tuple[dict[str, Any], Decimal | None, Decimal | None] | None:
    """``(row, amount in ccy, amount in other)`` for one income transaction, or ``None``."""
    if t.kind == "interest":
        kind = "interest"
        amt = cashflows.txn_amount(t, ccy, eur_to_usd=eur_to_usd)
        amt_o = cashflows.txn_amount(t, other, eur_to_usd=eur_to_usd)
        native = t.net_native
    else:
        eur, usd_leg = dividends_domain.income_dual(t, keys, eur_to_usd=eur_to_usd)
        if eur is None and usd_leg is None:
            return None
        amt, amt_o = (usd_leg, eur) if ccy == "USD" else (eur, usd_leg)
        native = dividends_domain.income_value_native(t, keys)
        kind = "reinvest" if t.kind == "dividend_reinvest" else "cash"
    account: Any = t.account
    row = {
        "id": t.id,
        "date": t.date.isoformat(),
        "symbol": t.instrument.symbol if t.instrument is not None else "",
        "account": account.account_label if account else "",
        "kind": kind,
        "amount_native": dec(native),
        "currency": account.native_currency if account else "",
        "amount": dec(amt),
        "amount_other": dec(amt_o),
    }
    return row, amt, amt_o


def _ratio(part: Decimal, whole: Decimal | None) -> Decimal | None:
    return part / whole if whole is not None and whole > 0 else None


def _holding_values(session: Session, *, ccy: str, as_of: date) -> dict[str, Decimal]:
    """Current value per symbol in ``ccy`` at one instant (for the per-holding yield).

    EUR uses each position's EUR value; USD uses the native dollars of a USD
    account and converts any other currency at ``as_of``'s rate (one instant, a
    valuation, never a converted return). A value that cannot be priced is left out.
    """
    fx = fx_service.get_rate_eur_to_quote(session, as_of, quote="USD") if ccy == "USD" else None
    out: dict[str, Decimal] = {}
    for p in positions_service.compute_positions(session, as_of=as_of):
        if ccy == "EUR":
            value: Decimal | None = p.current_value_eur
        elif p.account.native_currency.upper() == "USD":
            value = p.current_value_native
        else:
            value = p.current_value_eur * fx if fx else None
        if value:
            out[p.instrument.symbol] = out.get(p.instrument.symbol, ZERO) + value
    return out


def build_dividends(
    session: Session, *, ccy: str, context: ReadModelContext | None = None
) -> dict[str, Any]:
    """Dividend + interest income: payments, per-year, per-holding, TTM and yield.

    💱 Income is recognised once per distribution (``domain.dividends``, the same
    rule as the Overview KPIs) and valued at its own trade date's rate in ``ccy``
    (``other`` for the second line). Interest is listed but kept out of the
    dividend totals, as on the Overview. The yield ratios come from
    ``compute_portfolio_metrics`` so they match the Overview exactly.
    """
    ccy = ccy.upper()
    other = "EUR" if ccy == "USD" else "USD"
    ctx = context or build_context(session)
    ttm_start = _one_year_before(ctx.as_of)
    txns = list(
        transactions_repo.list_by_kinds_with_account(
            session, ("dividend_cash", "dividend_reinvest", "interest"), newest_first=True
        )
    )
    eur_to_usd = fx_service.get_rates(session, base="EUR", quote="USD")
    keys = dividends_domain.reinvest_keys(txns)

    rows: list[dict[str, Any]] = []
    # (symbol) -> accumulators in ccy / other
    holding: dict[str, dict[str, Any]] = {}
    year_div: dict[int, Decimal] = defaultdict(lambda: ZERO)
    year_div_other: dict[int, Decimal] = defaultdict(lambda: ZERO)
    year_int: dict[int, Decimal] = defaultdict(lambda: ZERO)
    year_int_other: dict[int, Decimal] = defaultdict(lambda: ZERO)
    year_count: dict[int, int] = defaultdict(int)
    life = ttm = life_o = ttm_o = ZERO
    for t in txns:
        payment = _dividend_payment(t, keys, eur_to_usd, ccy, other)
        if payment is None:
            continue  # cash leg of a reinvested dividend: counted via its pair
        row, amt, amt_o = payment
        is_interest = row["kind"] == "interest"
        symbol = row["symbol"]
        rows.append(row)
        y = t.date.year
        year_count[y] += 1
        if is_interest:
            year_int[y] += amt or ZERO
            year_int_other[y] += amt_o or ZERO
            continue
        year_div[y] += amt or ZERO
        year_div_other[y] += amt_o or ZERO
        life += amt or ZERO
        life_o += amt_o or ZERO
        in_ttm = t.date >= ttm_start
        if in_ttm:
            ttm += amt or ZERO
            ttm_o += amt_o or ZERO
        h = holding.setdefault(
            symbol,
            {
                "symbol": symbol,
                "name": (t.instrument.name if t.instrument is not None else "") or "",
                "count": 0,
                "lifetime": ZERO,
                "ttm": ZERO,
                "lifetime_other": ZERO,
                "ttm_other": ZERO,
                "last_date": t.date,
                "by_year": defaultdict(lambda: ZERO),
            },
        )
        h["count"] += 1
        h["lifetime"] += amt or ZERO
        h["lifetime_other"] += amt_o or ZERO
        h["by_year"][y] += amt or ZERO
        if in_ttm:
            h["ttm"] += amt or ZERO
            h["ttm_other"] += amt_o or ZERO
        h["last_date"] = max(h["last_date"], t.date)

    metrics = compute_portfolio_metrics(session, as_of=ctx.as_of) if txns else None
    by_holding = sorted(holding.values(), key=lambda h: (-h["lifetime"], h["symbol"]))
    values = _holding_values(session, ccy=ccy, as_of=ctx.as_of) if holding else {}
    return {
        "ccy": ccy,
        "other_ccy": other,
        "as_of": ctx.as_of.isoformat(),
        "lifetime_total": dec(life),
        "lifetime_total_other": dec(life_o),
        "ttm_total": dec(ttm),
        "ttm_total_other": dec(ttm_o),
        "yield_ttm": dec(metrics.dividend_yield_ttm_pct if metrics else None),
        "yield_lifetime": dec(metrics.dividend_yield_pct if metrics else None),
        "by_year": [
            {
                "year": y,
                "count": year_count[y],
                "dividends": dec(year_div[y]),
                "interest": dec(year_int[y]),
                "dividends_other": dec(year_div_other[y]),
                "interest_other": dec(year_int_other[y]),
            }
            for y in sorted(year_count, reverse=True)
        ],
        "by_holding": [
            {
                "symbol": h["symbol"],
                "name": h["name"],
                "count": h["count"],
                "lifetime": dec(h["lifetime"]),
                "ttm": dec(h["ttm"]),
                "lifetime_other": dec(h["lifetime_other"]),
                "ttm_other": dec(h["ttm_other"]),
                "last_date": h["last_date"].isoformat(),
                "by_year": [
                    {"year": y, "amount": dec(h["by_year"][y])}
                    for y in sorted(h["by_year"], reverse=True)
                ],
                "last_12m": dec(h["ttm"]),
                "yield_ttm": dec(_ratio(h["ttm"], values.get(h["symbol"]))),
            }
            for h in by_holding
        ],
        "rows": rows,
    }
