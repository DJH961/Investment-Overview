import clsx from "clsx";
import { useState } from "react";
import type { ReportingCurrency } from "../../lib/prefs";
import { HeroIntraday } from "../HeroIntraday";
import { Sheet } from "../Sheet";
import { stateWording } from "./chipWording";
import { extendedNow } from "./sessionBands";
import { MarketClock, useClockModel, type ClockFreshness } from "./MarketClock";
import { useBlip, useMarketPhase, usePrevious } from "./marketPhase";
import "./MarketChip.scss";

export interface MarketChipProps {
  freshness: ClockFreshness | null | undefined;
  /** Live prices are streaming: the dot keeps its "live" color. */
  live?: boolean;
  currency: ReportingCurrency;
  /** Fixed clock (tests). */
  now?: Date;
}

/**
 * The phone's quiet market chip in the hero's corner: "● Open until 4 PM" (see
 * chipWording.ts). A button: tapping opens a bottom sheet with the full statement clock
 * (seconds, session progress bar) and the day's Low / High / Prev close. It never asks
 * for fresh instants itself (the hero's compact band does that).
 */
export function MarketChip({ freshness, live = false, currency, now }: MarketChipProps) {
  const [open, setOpen] = useState(false);
  const model = useClockModel(freshness, undefined, now, false);
  const { phase } = useMarketPhase(freshness, live, now);
  const prev = usePrevious(phase);
  const pulse = useBlip(phase === "live" && prev === "opening", 1400);
  if (!model || !freshness) return null;
  const { view, remaining, sentence, progress, open: marketOpen, timeZone, now: at } = model;
  // From the bell until the server's word the chip says what is happening; after that the
  // state, "until" and the shortest anchor ("Open until 4 PM", "Closed until Mon"), live
  // minutes under an hour to a bell. Four widths, widest first: full, short (phones),
  // brief ("Closed · Mon", only when even "until" does not fit) and the state word alone.
  const settled = phase === "closed" || phase === "holiday";
  const state = phase === "closed" ? "Closed" : phase === "holiday" ? "Holiday" : view.state;
  const wording = stateWording({ state, open: marketOpen && !settled, phase, remaining, target: view.target, now: at, timeZone, extended: extendedNow(freshness.session_phases, at.getTime()) });
  // The mini progress bar is for the open intraday session only (a half-shaded fill behind
  // closed/holiday text splits the label in two).
  const fill = marketOpen && progress != null ? `${(Math.min(1, Math.max(0, progress)) * 100).toFixed(1)}%` : null;
  return (
    <>
      <button
        type="button"
        className={clsx(
          "market-chip",
          phase === "live" && "market-chip--live",
          (phase === "closing" || phase === "opening") && "market-chip--pending",
          pulse && "market-chip--pulse",
        )}
        data-phase={phase ?? undefined}
        aria-label={`${sentence} Show the market clock`}
        aria-haspopup="dialog"
        onClick={() => setOpen(true)}
      >
        {fill && <span className="market-chip__fill" data-testid="market-chip-fill" style={{ width: fill }} aria-hidden />}
        <span className="market-chip__dot" aria-hidden />
        <span className="market-chip__text" aria-hidden>
          {wording.full}
        </span>
        <span className="market-chip__short" aria-hidden>
          {wording.short}
        </span>
        <span className="market-chip__brief" aria-hidden>
          {wording.brief}
        </span>
        {/* Tightest widths: one word, never a bare dot (state is not colour alone). */}
        <span className="market-chip__word" aria-hidden>
          {wording.word}
        </span>
      </button>
      <Sheet open={open} onOpenChange={setOpen} title="Market clock">
        <HeroIntraday currency={currency} now={now} holiday={freshness.market_state === "holiday"} clock={<MarketClock freshness={freshness} now={now} variant="sheet" fire={false} />} />
      </Sheet>
    </>
  );
}
