"""Schemas for ``GET /api/overview``."""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from investment_dashboard.api.deps import Ccy
from investment_dashboard.api.schemas.common import ApiModel, DecStr
from investment_dashboard.api.schemas.graphs import GraphRange

_FRAC = "fraction, 0.01 = 1%"


class EstimateFund(ApiModel):
    """One fund currently valued from its ETF twin."""

    symbol: str = Field(description="The mutual fund's ticker")
    twin: str = Field(description="The ETF twin's ticker")


class OverviewEstimate(ApiModel):
    """The book valued with every pending mutual fund at its ETF-twin estimate.

    Present only while at least one fund's NAV for the last session has not posted
    and has a twin with data. ``adjustment`` is ``total_value - kpis.total_value``,
    i.e. ``sum(shares x (est_price - previous NAV))`` over ``funds`` valued at one
    EUR/USD rate; it equals the 1D graph's last point and the tick's
    ``total_value_est_*``. XIRR / TWR / gains stay official (``kpis``).
    """

    total_value: DecStr
    daily_move: DecStr | None = Field(
        default=None,
        description=(
            "Total change of the estimated book since the previous close (market open: "
            "official move + adjustment; market shut: frozen at the close, "
            "``last_session.move_est`` + last night's currency move, the currency since "
            "the close not included)"
        ),
    )
    daily_growth_pct: DecStr | None = Field(
        default=None, description=f"Day move of the estimated book ({_FRAC})"
    )
    funds: list[EstimateFund]
    adjustment: DecStr


class OverviewKpis(ApiModel):
    """KPIs in the requested ccy. Ratios are fractions (``0.12`` = 12 %)."""

    total_value: DecStr | None = None
    total_invested: DecStr | None = None
    capital_gain: DecStr | None = Field(
        default=None, description="total_value - total_invested (excludes dividends)"
    )
    total_return: DecStr | None = Field(
        default=None, description="capital_gain + realized cash dividends"
    )
    dividend_income: DecStr | None = None
    dividends_ttm: DecStr | None = None
    xirr: DecStr | None = Field(
        default=None, description=f"Money-weighted annualised return ({_FRAC})"
    )
    total_growth_compounded: DecStr | None = Field(
        default=None, description=f"(1 + XIRR)^years - 1 ({_FRAC})"
    )
    ytd_growth: DecStr | None = Field(default=None, description=f"Year-to-date growth ({_FRAC})")
    ytd_xirr: DecStr | None = Field(default=None, description=f"Year-to-date XIRR ({_FRAC})")
    mtd_growth: DecStr | None = Field(default=None, description=f"Month-to-date growth ({_FRAC})")
    daily_growth_pct: DecStr | None = Field(
        default=None, description=f"Latest daily move ({_FRAC})"
    )
    daily_move: DecStr | None = None
    daily_growth_as_of: str | None = None
    weighted_expense_ratio: DecStr | None = Field(
        default=None, description=f"Weighted expense ratio ({_FRAC})"
    )
    annual_expense_cost: DecStr | None = None
    dividend_yield_pct: DecStr | None = Field(
        default=None, description=f"Dividend yield on income to date ({_FRAC})"
    )
    dividend_yield_ttm_pct: DecStr | None = Field(
        default=None, description=f"Trailing-12-month dividend yield ({_FRAC})"
    )
    estimate: OverviewEstimate | None = Field(
        default=None,
        description=(
            "The same book with pending mutual funds at their ETF-twin estimate "
            "(null when none is estimating). Everything above stays official."
        ),
    )


class CurrencyLifetime(ApiModel):
    avg_invest_rate: DecStr | None = None
    current_rate: DecStr | None = None
    rate_change_pct: DecStr | None = Field(
        default=None, description=f"Current rate vs average invest rate ({_FRAC})"
    )
    fx_pnl_eur: DecStr | None = None
    repatriation_value_eur: DecStr | None = None
    #: 7.4: your rate once the cash pool is on (``fx_pnl_eur`` is then the journey
    #: bridge total, the same figure as ``/currency/journey``'s ``bridge.total_eur``).
    breakeven_rate: DecStr | None = None
    #: 7.4: your conversions' blend (USD per EUR, 4 decimals).
    your_rate: DecStr | None = None
    #: 7.4: the ECB fixing over the same conversions.
    ecb_avg: DecStr | None = None
    #: 7.4: conversion cost so far, both directions (``<= 0`` is a cost).
    conversion_cost_eur: DecStr | None = None
    #: 7.4: realised in euros over every cash-out; null until the first one.
    realised_eur: DecStr | None = None
    #: 7.4: why this card and the Currency page's Impact differ (one sentence).
    vs_impact_note: str | None = None


class ReturnSplit(ApiModel):
    """Investment return (USD wallet) vs currency effect; independent, never converted."""

    total_return_eur: DecStr | None = Field(
        default=None, description=f"Compounded EUR return ({_FRAC})"
    )
    investment_return: DecStr | None = Field(
        default=None, description=f"Investment return in the USD wallet ({_FRAC})"
    )
    currency_effect_pp: DecStr | None = Field(
        default=None, description="EUR return minus USD return, in percentage points"
    )
    #: P12. The same in both views: the EUR return minus the USD return (fractional
    #: points, two FX-aware returns subtracted, never converted). Positive: the
    #: holdings are worth that much more in euros than in dollars since you bought.
    #: Null when either return is missing. (``currency_effect_pp`` stays 0 in USD.)
    eur_minus_usd_pp: DecStr | None = Field(
        default=None,
        description=f"EUR return minus USD return, same in both views ({_FRAC} points)",
    )
    #: P12. The dollar's move against the euro from your average invest rate to now:
    #: ``avg_invest_rate / current_rate - 1``. Positive: the dollar is stronger now.
    usd_vs_eur_pct: DecStr | None = Field(
        default=None,
        description=f"Dollar vs euro, average invest rate to now ({_FRAC})",
    )


class FxRegime(ApiModel):
    market_open: bool
    forex_open: bool
    holiday: bool
    forex_frozen: bool
    weekend_overnight: bool
    single_overnight: bool
    session_view: bool


class FxLegs(ApiModel):
    net: DecStr | None = None
    market_hours: DecStr | None = None
    overnight: DecStr | None = None


class InvestingPower(FxLegs):
    amount_eur: DecStr | None = None
    amount_usd: DecStr | None = Field(
        default=None,
        description="``amount_eur`` valued at the live EUR/USD rate (USD).",
    )


class FxMove(ApiModel):
    """The box's headline rate move, regime-aware (as the NiceGUI currency box)."""

    pct: DecStr | None = Field(
        default=None,
        description=(
            f"Move of the pair shown in ``pair`` ({_FRAC}); positive = the foreign "
            "currency (EUR in USD display, USD in EUR display) got stronger"
        ),
    )
    #: What the move is measured from: the previous close (market open), the
    #: previous close as one overnight drift (US-only holiday), or the session open
    #: (every other closed-market view).
    anchor_kind: Literal["prev_close", "overnight", "session_open"]
    #: Stat label: "Today", or - while forex is frozen for the weekend - "Yesterday"
    #: / the weekday of ``session_date`` (viewer's clock).
    label_kind: Literal["today", "yesterday", "weekday"]
    session_date: str


class FxSince(ApiModel):
    pct: DecStr | None = Field(default=None, description=f"Same convention as move ({_FRAC})")
    #: "open": since this session's open (market open); "close": since its close.
    kind: Literal["open", "close"]


class FxAsOf(ApiModel):
    #: Calendar date the displayed rate belongs to.
    as_of: str
    #: "live": an intraday spot (``observed_at`` set); "eod": the ECB end-of-day rate.
    source: Literal["live", "eod"]
    observed_at: str | None = None


class FxSincePhrase(ApiModel):
    """The "Currency effect …" / "Investing power …" title phrase.

    since_yesterday -> "since yesterday"; yesterday -> "yesterday" (frozen weekend,
    one day on); on_day -> "on <weekday of session_date>" (frozen weekend);
    since_day -> "since <weekday of session_date>" (Sunday-evening spill-over).
    """

    kind: Literal["since_yesterday", "yesterday", "on_day", "since_day"]
    session_date: str


class CurrencyToday(ApiModel):
    spot: DecStr | None = None
    prev: DecStr | None = None
    rate_move_pct: DecStr | None = Field(
        default=None,
        description=(
            f"Deprecated: naive EUR/USD move vs previous close ({_FRAC}). Use ``move.pct``."
        ),
    )
    #: "EUR/USD" in USD display, "USD/EUR" in EUR display.
    pair: str | None = None
    #: The spot quoted as ``pair`` (the reciprocal of ``spot`` in EUR display).
    spot_display: DecStr | None = None
    move: FxMove | None = None
    #: Null in the single-overnight (US-holiday) regime.
    since: FxSince | None = None
    as_of: FxAsOf | None = None
    since_phrase: FxSincePhrase | None = None
    #: True when a session open/close FX anchor the regime needs was not captured.
    anchor_missing: bool = False
    spot_observed_at: str | None = None
    regime: FxRegime
    reopen_at: str | None = None
    effect_eur: FxLegs | None = None
    investing_power_usd: InvestingPower | None = None


class CurrencyBlock(ApiModel):
    lifetime: CurrencyLifetime
    return_split: ReturnSplit
    today: CurrencyToday


class MarketVerdict(ApiModel):
    benchmark_symbol: str
    portfolio_return: DecStr | None = Field(
        default=None, description=f"Portfolio compounded return ({_FRAC})"
    )
    benchmark_return: DecStr | None = Field(
        default=None, description=f"Benchmark compounded return ({_FRAC})"
    )
    beating: bool | None = None


class Mover(ApiModel):
    symbol: str
    name: str
    move: DecStr | None = None
    pct: DecStr | None = Field(
        default=None, description=f"Move vs previous close in the reporting currency ({_FRAC})"
    )
    reason: str
    twin: str | None = Field(
        default=None,
        description=(
            "ETF twin standing in for a fund whose NAV has not posted: this entry's "
            "move and pct are that twin's estimate, not an official print. Show it as one."
        ),
    )


class Movers(ApiModel):
    basis_date: str | None = None
    eligible_count: int
    winners: list[Mover]
    losers: list[Mover]


class OverviewWarnings(ApiModel):
    zero_value: list[str]
    bad_history: list[str]
    missing_fx: list[str]


class SessionPhaseSpan(ApiModel):
    """One stretch of a session phase (UTC ISO instants)."""

    phase: str
    starts_at: str
    ends_at: str


class Freshness(ApiModel):
    """How fresh the figures are (drives the Live / Updated / Updating... chip)."""

    market_state: Literal["open", "closed", "holiday"]
    #: Market open, a pull landed within 2.5 min, the newest price itself is at
    #: most 2.5 min old and the feed is not serving frozen quotes.
    prices_live: bool
    #: Start of a price-feed stall in progress (quotes frozen), else null.
    feed_stalled_since: str | None = None
    #: When the last refresh brought in new prices (this server process).
    last_price_update_at: str | None = None
    #: Newest provider market time across holdings (when the prices are *from*).
    price_market_at: str | None = None
    #: Newest pull instant across holdings (persisted cache).
    price_observed_at: str | None = None
    refresh_running: bool
    refresh_source: str | None = None
    #: A historic-data download is running (``progress_*`` describe it).
    historical: bool = False
    progress_done: int = 0
    progress_total: int = 0
    progress_label: str | None = None
    #: Market clock (P13), UTC ISO instants from the NYSE calendar (holidays and
    #: half-days included). The browser only counts down; it refetches at zero.
    #: The next regular-session open strictly after now.
    next_open_at: str | None = None
    #: While open: this session's close (13:00 ET on a half-day). While shut: the
    #: close of the session that opens at ``next_open_at``.
    next_close_at: str | None = None
    #: While open: when this session opened; null while shut.
    session_opened_at: str | None = None
    #: The most recent session close at or before now (13:00 ET after a half-day; the
    #: session before a holiday or weekend). The overnight countdown runs from here.
    last_close_at: str | None = None
    #: The 23/5 session phase (labels only; money stays on the regular session):
    #: "pre" | "regular" | "post" | "break" | "overnight" | "weekend" | "holiday" | "closed".
    phase: str | None = None
    #: When the current phase ends (UTC ISO); the next phase starts then.
    phase_ends_at: str | None = None
    #: The next regular-session open and close (same instants as ``next_open_at`` /
    #: ``next_close_at``, named for the phase model).
    next_open: str | None = None
    next_close: str | None = None
    #: While the regular session is shut: the phases from ``last_close_at`` to
    #: ``next_open_at`` (the clock bar's segments); empty while open.
    session_phases: list[SessionPhaseSpan] = []  # noqa: RUF012 - pydantic copies defaults


class DailyCaption(ApiModel):
    """The day the "Today" move lands on (NiceGUI ``build_daily_growth_caption``)."""

    #: "Today" | "Yesterday" | short date such as "Fri 26 Jun".
    title: str
    #: "live", or the settled close clock "16:00" (settings timezone); null for older.
    corner_text: str | None = None
    live: bool
    #: "live" | "today" | "as of Fri 26 Jun" | "awaiting two priced days".
    as_of_text: str
    #: "as of 22:00 · updated 22:05" in the settled-today state.
    updated_text: str | None = None


class LastSessionMove(ApiModel):
    """The day split into day (``move``) and night (``overnight_currency``).

    Day rule of 2026-11-16. Market shut: the day total ``day_move`` is FROZEN at the
    close (close prices x the close rate minus the baseline); ``move`` is its
    market-hours part (the total minus last night's currency move); ``overnight_currency``
    is the currency's move since the close, shown beside the total and NOT part of it.
    Amounts in the response currency (each computed in it, never converted).

    While the market is open (``market_open``): ``overnight_currency`` is LAST NIGHT's
    currency move only (the previous-close book revalued from the previous close rate
    ``fx_close`` to the rate at today's open ``fx_now``) and ``move`` the session
    (everything since the open, prices and intraday FX); ``move + overnight_currency``
    is ``day_move``. No ``*_est`` fields then.
    """

    #: True while the US market trades (``move`` = session since the open, overnight = last night's).
    market_open: bool = False
    session_date: str
    prev_date: str
    move: DecStr
    move_pct: DecStr | None = None
    overnight_currency: DecStr
    #: ``overnight_currency`` as a fraction of the previous-close baseline value (the
    #: base ``day_move_pct`` uses). ``move_pct`` is the session % (net of flows).
    overnight_pct: DecStr | None = None
    value_now: DecStr
    fx_close: DecStr
    fx_now: DecStr
    #: OFFICIAL day total (frozen at the close once the market is shut; the same figure as
    #: ``kpis.daily_move``). Mirrors ``kpis.estimate.daily_move`` /
    #: ``daily_growth_pct``: their difference is exactly ``kpis.estimate.adjustment``.
    day_move: DecStr | None = None
    day_move_pct: DecStr | None = None
    #: The same split on the estimated book (null / empty when no fund is estimating):
    #: ``move_est`` is the session part B+C; ``overnight_currency_est`` the currency since
    #: the close (not in the frozen total).
    move_est: DecStr | None = None
    move_pct_est: DecStr | None = None
    overnight_currency_est: DecStr | None = None
    value_now_est: DecStr | None = None
    estimated_funds: list[str] = []  # noqa: RUF012 - pydantic copies defaults


class DaySplit(ApiModel):
    """The headline day move (since the previous close) and its currency figure.

    ``price_move`` is always the headline day Total (the estimated book's when
    ``estimated``): live while the market is open, frozen at the close while it is
    shut. The name is historical; it is not a prices-only figure. ``overnight``: the
    market is shut and ``currency_move`` is the exchange-rate change since the close,
    shown beside the Total and not added; otherwise ``currency_move`` is the part of
    the Total the rate caused since the previous close. ``*_secondary`` are the same
    figures computed in ``secondary_ccy`` (never converted).
    """

    price_move: DecStr
    currency_move: DecStr
    price_move_secondary: DecStr
    currency_move_secondary: DecStr
    overnight: bool
    estimated: bool = False


class OverviewResponse(ApiModel):
    ccy: Ccy
    as_of: str
    generated_at: str
    fx_eur_usd: DecStr | None = None
    #: Deprecated: NYSE open (not price freshness). Use ``freshness.prices_live``.
    is_live: bool
    position_count: int
    kpis: OverviewKpis
    #: The other currency (USD when ``ccy`` is EUR and vice versa).
    secondary_ccy: Ccy
    #: The same KPIs computed in ``secondary_ccy`` (its own cashflows; never converted).
    kpis_secondary: OverviewKpis
    freshness: Freshness
    daily_caption: DailyCaption
    #: Market-aware range the value graph should open on (1d while the market is open).
    default_range: GraphRange
    #: False when a holding has no price, a corrupt price or EUR/USD is missing.
    total_value_complete: bool
    currency: CurrencyBlock
    market_verdict: MarketVerdict
    movers: Movers
    warnings: OverviewWarnings
    #: Market shut: last session's move + overnight currency (null while it trades).
    last_session: LastSessionMove | None = None
    #: The headline day move split into price and currency (null when not computable).
    day_split: DaySplit | None = None
