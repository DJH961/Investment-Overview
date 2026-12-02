"""Schemas for ``/api/deposits``."""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from investment_dashboard.api.schemas.common import ApiModel, Ccy, DecStr


class DepositSummaryOut(ApiModel):
    total_contrib: DecStr | None
    ytd_contrib: DecStr | None
    mtd_contrib: DecStr | None


class ConversionBatchOut(ApiModel):
    """The slice of one currency conversion that paid for (part of) a deposit."""

    conversion_id: int
    date: str
    usd: DecStr
    eur: DecStr


class DepositRowOut(ApiModel):
    id: int | None
    date: str
    account: str
    kind: str
    amount_native: DecStr
    currency: str
    amount: DecStr | None = Field(
        description="Amount in the requested ccy at the transaction date; null when underivable"
    )
    amount_other: DecStr | None = Field(
        default=None, description="Same cashflow in the other reporting currency, trade-date rate"
    )
    description: str
    effective_rate: DecStr | None = Field(
        default=None,
        description="USD per EUR actually paid for a USD deposit; null without conversions",
    )
    rate_source: str | None = Field(
        default=None,
        description='"conversions", "ecb" (pool did not cover it), "mixed"; null without conversions',
    )
    conversion_batches: list[ConversionBatchOut] = Field(default_factory=list)
    is_auto: bool = Field(
        default=False, description="7.4.1: added automatically by a recurring plan."
    )
    plan_id: int | None = Field(default=None, description="7.4.1: the plan that added this row.")
    plan_name: str | None = Field(
        default=None, description="7.4.1: that plan's label (null when the plan was deleted)."
    )
    plan_due_date: str | None = Field(
        default=None, description="7.5.0: the plan's due date this row was written for."
    )
    plan_run_open: bool = Field(
        default=False,
        description="7.5.0: still an estimate of a plan's run (a deposit needs no input, but is unconfirmed).",
    )
    ecb_rate: DecStr | None = Field(
        default=None,
        description="7.5.0: ECB USD per EUR fixing for a USD row's day (or the last one up to a "
        "week before); reference only. Null for other currencies or when none is that close.",
    )
    ecb_rate_date: str | None = Field(default=None, description="7.5.0: the date of that fixing.")


class DepositYearOut(ApiModel):
    year: int
    count: int
    total: DecStr = Field(description="Net contributions that year in ccy (sum of trade-date legs)")
    total_other: DecStr


class DepositsOut(ApiModel):
    ccy: Ccy
    other_ccy: Ccy
    as_of: str
    summary: DepositSummaryOut = Field(description="Whole ledger; ignores the row filters")
    #: 7.4: euros that came back from cash-outs (received minus fees), whole ledger.
    cashed_out_eur: DecStr = "0"
    summary_other: DepositSummaryOut
    years: list[int] = Field(description="Years with cash flows (unfiltered), newest first")
    by_year: list[DepositYearOut] = Field(description="Of the filtered rows, newest year first")
    rows: list[DepositRowOut]


class DividendRowOut(ApiModel):
    id: int | None
    date: str
    symbol: str
    account: str
    kind: Literal["cash", "reinvest", "interest"]
    amount_native: DecStr | None
    currency: str
    amount: DecStr | None = Field(description="In ccy at the payment date's rate")
    amount_other: DecStr | None


class DividendYearOut(ApiModel):
    year: int
    count: int
    dividends: DecStr
    interest: DecStr
    dividends_other: DecStr
    interest_other: DecStr


class DividendHoldingYearOut(ApiModel):
    year: int
    amount: DecStr


class DividendHoldingOut(ApiModel):
    symbol: str
    name: str
    count: int
    lifetime: DecStr
    ttm: DecStr
    lifetime_other: DecStr
    ttm_other: DecStr
    last_date: str
    by_year: list[DividendHoldingYearOut] = Field(
        default_factory=list,
        description="Dividends per year, newest first, each at its own date's rate",
    )
    last_12m: DecStr | None = Field(
        default=None, description="Dividends dated in the last 12 months (equals ttm)"
    )
    yield_ttm: DecStr | None = Field(
        default=None,
        description="last_12m / the holding's current value, fraction; null when not held",
    )


class DividendsOut(ApiModel):
    ccy: Ccy
    other_ccy: Ccy
    as_of: str
    lifetime_total: DecStr
    lifetime_total_other: DecStr
    ttm_total: DecStr = Field(description="Dividends dated in the last 12 months (no interest)")
    ttm_total_other: DecStr
    yield_ttm: DecStr | None = Field(
        default=None, description="Trailing-12-month yield, fraction (same as the Overview)"
    )
    yield_lifetime: DecStr | None = Field(
        default=None, description="Lifetime dividends / value, fraction"
    )
    by_year: list[DividendYearOut]
    by_holding: list[DividendHoldingOut]
    rows: list[DividendRowOut]
