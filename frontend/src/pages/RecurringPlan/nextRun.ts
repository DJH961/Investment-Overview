import type { PlanNextRun } from "../../lib/queries/recurring";

export interface LegFigures {
  instrumentId: number;
  symbol: string;
  /** The price used (native): the live one when the page holds it, else the server's last price. */
  price: number | null;
  live: boolean;
  shares: number | null;
  cost: number | null;
}

/**
 * Today's approximation of the next buy: the plan's amount or shares at the current price.
 * Linear presentation maths only (amount / price, shares x price); the server owns the
 * schedule and the last price, the page swaps in a live price it already holds.
 */
export function nextRunFigures(run: PlanNextRun, livePrices: ReadonlyMap<number, string>): { legs: LegFigures[]; cost: number | null } {
  const legs = run.legs.map((leg): LegFigures => {
    const liveRaw = livePrices.get(leg.instrument_id);
    const live = liveRaw != null && Number(liveRaw) > 0;
    const raw = live ? liveRaw : leg.price;
    const price = raw != null && Number(raw) > 0 ? Number(raw) : null;
    const amount = leg.amount != null ? Number(leg.amount) : null;
    const fixedShares = leg.shares != null ? Number(leg.shares) : null;
    return {
      instrumentId: leg.instrument_id,
      symbol: leg.symbol,
      price,
      live: live && price !== null,
      shares: fixedShares ?? (amount != null && price !== null ? amount / price : null),
      cost: amount ?? (fixedShares != null && price !== null ? fixedShares * price : null),
    };
  });
  const costs = legs.map((l) => l.cost);
  return { legs, cost: costs.every((c) => c !== null) ? costs.reduce<number>((a, c) => a + (c ?? 0), 0) : null };
}
