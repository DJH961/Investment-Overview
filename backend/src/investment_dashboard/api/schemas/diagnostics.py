"""Schemas for ``/api/diagnostics``."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import Field

from investment_dashboard.api.schemas.common import ApiModel, DecStr


class CheckAction(ApiModel):
    """A "Fix" button: run a repair job (``POST /maintenance/jobs/{id}``) or open a page."""

    kind: Literal["job", "link"]
    id: str = Field(description="Job id for kind=job; the check id for kind=link.")
    label: str
    params: dict[str, Any]
    danger: Literal["none", "confirm", "typed"]
    href: str | None


class CheckOut(ApiModel):
    id: str
    title: str
    severity: str
    count: int
    detail: str
    examples: list[str]
    actions: list[CheckAction] = Field(default_factory=list)


class ProviderOut(ApiModel):
    name: str
    status: str | None
    message: str | None
    at: str | None
    last_fetch_at: str | None
    last_fetch_symbols: list[str]


class ProviderEventOut(ApiModel):
    provider: str
    status: str
    message: str
    at: str | None


class ProblemOut(ApiModel):
    id: int
    source: str
    message: str
    severity: str
    at: str | None


class RefreshOut(ApiModel):
    active: bool
    source: str | None
    last_update_at: str | None
    historical: bool
    progress_done: int
    progress_total: int
    progress_label: str | None


class DiagnosticsOut(ApiModel):
    """Data-health report. Provider/problem lists are process-local (empty after a restart)."""

    status: str
    count: int
    generated_at: str
    checks: list[CheckOut]
    providers: list[ProviderOut]
    provider_log: list[ProviderEventOut]
    problems: list[ProblemOut]
    refresh: RefreshOut


class DiagnosticsStatusOut(ApiModel):
    """Cheap headline for the top-bar badge (no full positions walk)."""

    severity: str = Field(
        description="Worst severity of the quick checks: ok, info, warning or error."
    )
    count: int = Field(description="Number of quick checks that found a problem.")
    problems: int = Field(description="Recent background problems not yet dismissed.")


class DismissOut(ApiModel):
    dismissed: int


class ShareCountEntry(ApiModel):
    """One share count typed from the broker's screen."""

    account_id: int
    instrument_id: int
    shares: DecStr = Field(description="Shares the broker shows (zero or more).")


class ShareCountsIn(ApiModel):
    """The whole list of typed counts; an empty list switches the check off."""

    counts: list[ShareCountEntry]


class ShareCountsOut(ApiModel):
    counts: list[ShareCountEntry]


class ExtendedNewestBar(ApiModel):
    time: str
    phase: str
    close: DecStr


class ExtendedSighting(ApiModel):
    """The newest price one provider gave in one phase (last 8 days)."""

    last_time: str
    price: DecStr


class ExtendedCell(ApiModel):
    """What the sources gave for one symbol in one session phase (last 8 days)."""

    seen: bool
    last_time: str | None
    price: DecStr | None
    source: str | None = Field(
        description="Provider of the newest sighting: yahoo bars, yahoo quote or tiingo."
    )
    bars_latest: int = Field(description="Bars of this phase in the latest run's 2-day window.")
    providers: dict[str, ExtendedSighting | None] = Field(
        description="Per provider (yahoo_bars, yahoo_quote, tiingo): its newest sighting."
    )


class ExtendedTiingoQuote(ApiModel):
    """The latest run's Tiingo consolidated-feed answer for one symbol."""

    price: DecStr
    time: str
    phase: str
    moved: bool | None = Field(description="Price changed since the previous Tiingo answer.")
    new_time: bool | None


class ExtendedSymbolRow(ApiModel):
    symbol: str
    source: Literal["held", "extra", "reference"]
    skipped: str | None = Field(description='"skipped: ..." when Yahoo has no extended hours.')
    error: str | None
    newest_bar: ExtendedNewestBar | None
    fast_price: DecStr | None
    info: dict[str, str]
    market_state: str | None = Field(default=None, description="Yahoo's marketState.")
    tiingo: ExtendedTiingoQuote | None = None
    newest_daily: str | None
    daily_after_today: bool | None
    cells: dict[str, ExtendedCell]


class ExtendedPhaseTally(ApiModel):
    seen: int
    probed: int
    by_provider: dict[str, int] = Field(description="Symbols seen per provider.")


class ExtendedHoursProbeOut(ApiModel):
    """Latest probe run plus the per-symbol x per-phase matrix."""

    enabled: bool
    interval_minutes: int
    overnight_minutes: int
    running: bool
    current_phase: str
    phases: list[str]
    providers: list[str]
    tiingo_status: str | None = Field(
        description="What the latest run did with Tiingo (asked / skipped: why)."
    )
    last_run_at: str | None
    last_run_phase: str | None
    last_run_trigger: str | None
    last_run_ms: int | None
    keep_days: int
    summary: dict[str, ExtendedPhaseTally]
    rows: list[ExtendedSymbolRow]
