import { formatTime, parseInstant } from "../../lib/format";
import { anchorTime, stateWording } from "../MarketClock/chipWording";
import { extendedNow } from "../MarketClock/sessionBands";
import type { LiveStatus } from "../../lib/live";
import type { RefreshState } from "../../lib/refresh";
import type { components } from "../../lib/api-types";
import type { MarketPhase } from "../../lib/marketPhase";
import type { FreshnessStatus } from "./Freshness";
import { closingBell, formatStamp, priceAsOf, relativeDay, type PriceTime, type StampOptions } from "./stamps";

type FreshnessDto = components["schemas"]["Freshness"];

export interface FreshnessView {
  status: FreshnessStatus;
  /** Market state + when the prices are from ("Closed · prices as of yesterday 22:00"). */
  label: string;
  /** Phone top bar: the same facts in fewer words ("Closed · yesterday 22:00"). */
  short?: string;
  /**
   * Phone top bar, widest first: the words to try until one fits without a cut. Shortened by
   * dropping words ("Live, updated 8:02 PM", "Live 8:02 PM", "Live"), never by an ellipsis.
   */
  variants?: string[];
  /** When the app last fetched prices ("Updated today 21:27"); shown beside the chip on wide screens. */
  updated?: string;
}

/** The newest of several server instants (offset-less ones are UTC). */
export const latestInstant = (...values: (string | null | undefined)[]): string | null => {
  let best: string | null = null;
  let bestMs = -Infinity;
  for (const v of values) {
    if (!v) continue;
    const ms = parseInstant(v).getTime();
    if (ms > bestMs) {
      best = v;
      bestMs = ms;
    }
  }
  return best;
};

/** The market state as the phone chip words it ("Closed until 9:30 AM"), widest first, no dot form. */
function stateVariants(f: FreshnessDto, state: string, open: boolean, opts: { phase?: MarketPhase | null } & StampOptions): string[] {
  const target = (open ? f.next_close_at : f.next_open_at) ?? null;
  const now = opts.now ?? new Date();
  const at = target ? parseInstant(target).getTime() : Number.NaN;
  const remaining = Number.isNaN(at) || at <= now.getTime() ? null : at - now.getTime();
  const w = stateWording({ state, open, phase: opts.phase ?? null, remaining, target, now, timeZone: opts.timeZone, extended: extendedNow(f.session_phases, now.getTime()) });
  return [...new Set([w.full, w.short, w.word])];
}

/** The "Updating…" chip while a refresh runs (historic downloads show their progress). */
export function updatingView(refresh: Pick<RefreshState, "historical" | "done" | "total" | "label">): FreshnessView {
  if (refresh.historical && refresh.total > 0) {
    return { status: "updating", label: `Downloading history ${refresh.done}/${refresh.total}` };
  }
  return { status: "updating", label: "Updating…" };
}

/**
 * Top-bar chip for the Overview. "Live" only when the server says a price
 * landed within the live window (`prices_live`). The chip says when the
 * *prices are from*; `updated` says when the app last *fetched* them.
 * All times are in the Settings timezone (`timeZone`).
 */
export function describeFreshness(
  freshness: FreshnessDto,
  opts: {
    live: LiveStatus;
    refresh: RefreshState;
    /** Session date of the headline move, so a closed market names its close ("yesterday's close"). */
    sessionDate?: string | null;
    /** The one market phase the whole screen follows (`useMarketPhase`); closing / opening word the chip. */
    phase?: MarketPhase | null;
  } & StampOptions,
): FreshnessView {
  const { live, refresh } = opts;
  const stamp = { timeZone: opts.timeZone, now: opts.now, bell: closingBell(freshness.last_close_at) };
  // Quiet by default: a run nobody asked for (scheduled, another device) only spins the
  // top-bar icon. The chip says "Updating…" for the owner's own refresh and for a historic
  // download, which has real progress to show.
  if ((refresh.running && (refresh.explicit || refresh.historical)) || (!refresh.running && freshness.refresh_running && freshness.historical)) {
    return updatingView(
      refresh.running
        ? refresh
        : {
            historical: freshness.historical,
            done: freshness.progress_done,
            total: freshness.progress_total,
            label: freshness.progress_label ?? null,
          },
    );
  }
  if (live === "reconnecting") return { status: "stale", label: "Reconnecting…" };
  if (live === "offline" && typeof navigator !== "undefined" && navigator.onLine === false) {
    return { status: "stale", label: "Offline" };
  }
  const fetched = latestInstant(freshness.last_price_update_at, freshness.price_observed_at, refresh.lastUpdateAt);
  const updated = fetched ? `Updated ${formatStamp(fetched, stamp)}` : undefined;
  const pricesLive = refresh.pricesLive ?? freshness.prices_live;
  // The same moment twice says nothing new: show "Updated" only when it differs.
  const unlessSame = (when: string | null) => (when && updated === `Updated ${when}` ? undefined : updated);
  // The bell rang and the server has not settled it yet: say what is happening, never "Open" / "Live".
  if (opts.phase === "closing") {
    return { status: "closed", label: "Closing · settling the closing prices", short: "Closing…", variants: ["Closing"], updated };
  }
  if (opts.phase === "opening") {
    return { status: "closed", label: "Market open · first prices in a moment", short: "Opening", variants: ["Opening"], updated };
  }
  const shut = opts.phase === "closed" || opts.phase === "holiday";
  if (freshness.market_state === "open" && !shut) {
    // When the newest price was struck on the exchange (falls back to the pull time).
    const struck = latestInstant(freshness.price_market_at, refresh.priceMarketAt);
    if (pricesLive && !freshness.feed_stalled_since) {
      const at = struck ?? fetched;
      const when = at ? formatStamp(at, stamp) : null;
      const clock = at ? formatTime(at, opts.timeZone) : null;
      return {
        status: "live",
        label: when ? `Live · ${when}` : "Live",
        variants: clock ? [`Live, updated ${clock}`, `Live ${clock}`, "Live"] : ["Live"],
        updated: unlessSame(when),
      };
    }
    if (freshness.feed_stalled_since) {
      // The provider answers but its quotes are frozen: say so, never "Live".
      const since = formatStamp(freshness.feed_stalled_since, stamp);
      return {
        status: "stale",
        label: `Delayed · provider prices stuck since ${since}`,
        short: `Delayed · ${since}`,
        variants: [`Delayed since ${formatTime(freshness.feed_stalled_since, opts.timeZone)}`, "Delayed"],
        updated,
      };
    }
    const priceAt = latestInstant(struck, freshness.price_observed_at);
    const when = priceAt ? formatStamp(priceAt, stamp) : null;
    return {
      status: "closed",
      label: when ? `Market open · prices as of ${when}` : "Market open",
      short: when ? `Open · ${when}` : "Market open",
      variants: stateVariants(freshness, "Open", true, opts),
      updated: unlessSame(when),
    };
  }
  // Same wording as the Overview hero: a settled price is named by its close.
  const holiday = freshness.market_state === "holiday" || opts.phase === "holiday";
  // An extended session running now ("After hours") is named instead of plain "Closed".
  const ext = holiday ? null : extendedNow(freshness.session_phases, (opts.now ?? new Date()).getTime());
  const word = holiday ? "Holiday" : (ext ? `${ext.label} until ${anchorTime(parseInstant(ext.endsAt).getTime(), opts.timeZone)}` : "Closed");
  const price: PriceTime = {
    instant: freshness.price_market_at ?? freshness.price_observed_at,
    date: opts.sessionDate,
    marketOpen: false,
  };
  const when = priceAsOf(price, stamp);
  const day = opts.sessionDate ? relativeDay(opts.sessionDate, stamp) : null;
  return {
    status: "closed",
    label: when ? `${word} · prices as of ${when}` : word,
    // Phone: just the day ("Closed · Fri"); today's close needs no date.
    short: !ext && day && day !== "today" && day !== "–" ? `${word} · ${day}` : word,
    variants: stateVariants(freshness, holiday ? "Holiday" : "Closed", false, opts),
    updated: unlessSame(when),
  };
}
