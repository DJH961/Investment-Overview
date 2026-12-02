"""Schemas for ``/api/recurring`` (recurring plans and their est. rows; Decimal as strings)."""

from __future__ import annotations

from datetime import date as date_type
from decimal import Decimal
from typing import Literal

from pydantic import Field

from investment_dashboard.api.schemas.common import ApiModel, DecStr

PlanKind = Literal["buy", "deposit", "conversion"]
Unit = Literal["days", "weeks", "months"]
ConversionCurrency = Literal["EUR", "USD"]
Provider = Literal["wise", "revolut", "other"]
PlanStatus = Literal["active", "paused", "ended"]
RowType = Literal["transaction", "fx_conversion"]


class LegIn(ApiModel):
    instrument_id: int
    amount: Decimal | None = Field(default=None, gt=0, description="Native amount per run.")
    shares: Decimal | None = Field(default=None, gt=0, description="Or shares per run.")


class LegOut(ApiModel):
    id: int
    instrument_id: int
    symbol: str
    amount: DecStr | None
    shares: DecStr | None


class PlanIn(ApiModel):
    kind: PlanKind
    unit: Unit
    every: int = Field(ge=1, le=366)
    anchor: int | None = Field(
        default=None,
        description="Weekday 0-6 (Monday = 0) for weeks, day of month 1-31 for months.",
    )
    start_date: date_type
    end_date: date_type | None = None
    account_id: int | None = Field(default=None, description="Buy plans.")
    amount: Decimal | None = Field(
        default=None,
        gt=0,
        description="Deposit: USD per run; conversion: EUR sent or USD arriving.",
    )
    legs: list[LegIn] = Field(
        default_factory=list,
        description="Buy plans: the holdings bought together on every due date (same account).",
    )
    currency: ConversionCurrency | None = Field(
        default=None,
        description="Conversion plans: which side amount fixes ('EUR' converted or 'USD' arriving; defaults to 'EUR').",
    )
    provider: Provider | None = Field(default=None, description="Conversion plans.")
    expected_fee: Decimal | None = Field(
        default=None,
        ge=0,
        description=(
            "Conversion plans: EUR fee per run. Defaults to the last real conversion's fee "
            "with that provider."
        ),
    )
    expected_kept_usd: Decimal | None = Field(
        default=None,
        ge=0,
        description="Conversion plans: USD per run kept in the USD account instead of sent to the broker.",
    )
    buy_time: str | None = Field(
        default=None,
        pattern=r"^([01]\d|2[0-3]):[0-5]\d$",
        description=(
            "Buy plans: the time of day (HH:MM, New York) the broker usually executes. "
            "Estimates use the price then; empty = the learned time, else the close."
        ),
    )


class PlanOut(ApiModel):
    id: int
    kind: PlanKind
    unit: Unit
    every: int
    anchor: int | None
    start_date: str
    end_date: str | None
    status: PlanStatus
    paused: bool
    account_id: int | None
    account: str | None
    legs: list[LegOut]
    amount: DecStr | None
    currency: ConversionCurrency | None = Field(
        default=None,
        description="Conversion plans: which side amount fixes ('EUR' converted or 'USD' arriving; defaults to 'EUR').",
    )
    provider: Provider | None
    expected_fee: DecStr | None
    expected_kept_usd: DecStr | None = Field(
        default=None, description="Conversion plans: USD kept per run."
    )
    next_due: str | None = Field(description="Next due date still to be handled; null if none.")
    note: str | None = Field(
        default=None,
        description="One-line caution, e.g. a buy plan whose account has no settlement fund.",
    )
    buy_time: str | None = Field(
        default=None, description="Buy plans: the typed usual execution time (HH:MM, New York)."
    )
    learned_buy_time: str | None = Field(
        default=None, description="Buy plans: the time learned from confirmed fills (>= 3)."
    )
    buy_time_source: Literal["manual", "learned"] | None = Field(
        default=None, description="Which of the two estimates are priced at; null = the close."
    )


class HistoryRowOut(ApiModel):
    row_type: RowType
    id: int = Field(
        description="The transaction id (link: /transactions?edit=<id>) or conversion id."
    )
    due_date: str | None
    date: str
    kind: PlanKind
    is_estimate: bool
    label: str = Field(description="Account for a buy or deposit, provider for a conversion.")
    symbol: str | None
    currency: str | None
    quantity: DecStr | None
    price: DecStr | None
    total: DecStr | None
    fees: DecStr | None
    sent: DecStr | None
    received: DecStr | None
    price_time: str | None = Field(
        description="An estimate's price basis: HH:MM (New York) it was priced at; null = the close."
    )


class HistorySummaryOut(ApiModel):
    runs: int
    confirmed: int
    estimates: int
    skipped: int = Field(description="Runs the owner marked as not happened.")
    currency: str | None
    total: DecStr | None = Field(description="Bought / deposited, or EUR sent for a conversion.")
    received_total: DecStr | None = Field(description="Conversions: USD received in all.")


class NextLegOut(ApiModel):
    instrument_id: int
    symbol: str
    amount: DecStr | None
    shares: DecStr | None
    price: DecStr | None = Field(
        description="The latest stored price (native); the client may use a live one."
    )
    est_shares: DecStr | None
    est_cost: DecStr | None


class NextRunOut(ApiModel):
    due_date: str
    kind: PlanKind
    currency: str | None
    buy_time: str | None
    buy_time_source: Literal["manual", "learned"] | None
    legs: list[NextLegOut]
    amount: DecStr | None
    est_received: DecStr | None = Field(description="Conversions: the dollars expected.")
    est_rate: DecStr | None


class PlanHistoryOut(ApiModel):
    plan: PlanOut
    rows: list[HistoryRowOut] = Field(description="Every row the plan wrote, newest first.")
    summary: HistorySummaryOut
    skipped: list[str] = Field(description="Due dates skipped as not happened, newest first.")
    next_run: NextRunOut | None = Field(description="The next scheduled run; null when none.")


class EstimateOut(ApiModel):
    row_type: RowType
    id: int
    plan_id: int | None
    due_date: str | None
    date: str
    label: str = Field(description="Account for a buy, provider for a conversion.")
    symbol: str | None
    currency: str | None
    price: DecStr | None
    quantity: DecStr | None
    total: DecStr | None
    fees: DecStr | None
    sent: DecStr | None
    received: DecStr | None
    kept: DecStr | None = Field(
        default=None, description="Conversions: USD kept in the USD account."
    )
    price_dp: int = Field(
        default=4, description="Decimals the ledger holds for this price (what a stepper moves)."
    )
    quantity_dp: int = Field(default=4, description="Same for the quantity.")
    eur_rate: DecStr | None = Field(
        default=None,
        description=(
            "USD per EUR to value this buy's dollars in EUR: the all-in rate of the plan's "
            "own latest conversion on or before the due date, else the latest real "
            "conversion, else today's settled ECB fixing. Null for non-USD rows."
        ),
    )
    eur_rate_source: Literal["conversion", "ecb"] | None = None
    eur_rate_date: str | None = Field(
        default=None, description="Date of the conversion (or of the ECB fixing) the rate is from."
    )


class ReminderGroupOut(ApiModel):
    plan_id: int | None
    kind: Literal["buy", "conversion"]
    count: int
    input: Literal["type", "import"] = Field(
        description="'import' when a file import can settle them (buys, Wise); 'type' otherwise."
    )
    message: str = Field(description="One short line for this plan; never one per row.")
    provider: Provider | None = Field(
        default=None, description="Conversion groups: the provider (Wise has a statement import)."
    )


class EstimatesOut(ApiModel):
    count: int = Field(
        description=(
            "Estimated rows still to settle (the badge number). A buy and its core-fund "
            "leg are one; deposits need no input and are never counted."
        )
    )
    rows: list[EstimateOut]
    groups: list[ReminderGroupOut] = Field(description="The reminder, one line per plan.")


class SuggestedLegOut(ApiModel):
    instrument_id: int
    symbol: str
    amount: DecStr


class SuggestionOut(ApiModel):
    kind: PlanKind
    unit: Unit
    every: int
    anchor: int | None
    amount: DecStr
    occurrences: int = Field(description="How many past rows the suggestion is based on.")
    account_id: int | None = None
    account: str | None = None
    currency: ConversionCurrency | None = Field(
        default=None,
        description="Conversion plans: which side amount fixes ('EUR' converted or 'USD' arriving; defaults to 'EUR').",
    )
    provider: Provider | None = None
    legs: list[SuggestedLegOut] = Field(default_factory=list, description="Buy plans.")


class SettleRowIn(ApiModel):
    row_type: RowType
    id: int
    price: Decimal | None = Field(default=None, gt=0)
    quantity: Decimal | None = Field(default=None, gt=0)
    total: Decimal | None = Field(default=None, gt=0)
    fees: Decimal | None = Field(default=None, ge=0)
    sent: Decimal | None = Field(default=None, gt=0)
    received: Decimal | None = Field(default=None, gt=0)
    kept: Decimal | None = Field(default=None, ge=0)


class SettleIn(ApiModel):
    rows: list[SettleRowIn] = Field(default_factory=list)
    due_date: date_type | None = Field(
        default=None, description="Also settle (as estimated) every est. row of this due date."
    )


class SkipIn(ApiModel):
    due_date: date_type


class SkipOut(ApiModel):
    removed: int = Field(description="Estimated rows deleted by the skip.")


class SettleOut(ApiModel):
    settled: int
    remaining: int


class ConversionEstimateOut(ApiModel):
    eur: DecStr
    fee_eur: DecStr
    ecb_rate: DecStr
    off_pct: DecStr | None = Field(description="The provider's average distance from the ECB rate.")
    rate: DecStr = Field(description="ecb_rate x (1 + off_pct): USD per EUR.")
    usd: DecStr = Field(description="Whole dollars the conversion yields: (eur - fee) x rate.")
    deposit_usd: DecStr = Field(
        description="What each deposit run takes from it (spread over the deposit cadence)."
    )


class SplitLegOut(ApiModel):
    instrument_id: int
    symbol: str
    amount: DecStr


class BuySplitOut(ApiModel):
    total: DecStr = Field(description="What each buy run invests (whole dollars).")
    deposit_total: DecStr = Field(description="The deposit it is paid from, per deposit run.")
    method: Literal["allocation", "history", "equal", "none"] = Field(
        description="What the split follows: the allocation plan, the recent buys, or equal parts."
    )
    allocation_name: str | None
    has_allocation_plan: bool
    legs: list[SplitLegOut]


class SetupPlanOut(ApiModel):
    conversion: ConversionEstimateOut | None = Field(
        default=None, description="Step 1's dollars (null without an ECB rate)."
    )
    split: BuySplitOut | None = Field(default=None, description="Step 3's holdings split.")
