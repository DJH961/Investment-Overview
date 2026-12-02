import { describe, expect, it } from "vitest";
import type { PlanNextRun } from "../../lib/queries/recurring";
import { formatEtTime, priceBasisText } from "../Recurring/planFormat";
import { runHref } from "./RecurringPlan";
import { nextRunFigures } from "./nextRun";

const run = (legs: PlanNextRun["legs"]): PlanNextRun => ({
  due_date: "2026-12-07",
  kind: "buy",
  currency: "USD",
  buy_time: "10:30",
  buy_time_source: "manual",
  legs,
  amount: null,
  est_received: null,
  est_rate: null,
});

describe("nextRunFigures", () => {
  it("divides an amount by the live price and multiplies shares by it", () => {
    const r = run([
      { instrument_id: 1, symbol: "A", amount: "200", shares: null, price: "100", est_shares: "2", est_cost: "200" },
      { instrument_id: 2, symbol: "B", amount: null, shares: "3", price: "10", est_shares: "3", est_cost: "30" },
    ]);
    const stale = nextRunFigures(r, new Map());
    expect(stale.legs.map((l) => [l.shares, l.cost, l.live])).toEqual([[2, 200, false], [3, 30, false]]);
    const live = nextRunFigures(r, new Map<number, string>([[1, "125"], [2, "20"]]));
    expect(live.legs.map((l) => [l.shares, l.cost, l.live])).toEqual([[1.6, 200, true], [3, 60, true]]);
    expect(live.cost).toBe(260);
  });

  it("has no shares without a price", () => {
    const r = run([{ instrument_id: 1, symbol: "A", amount: "200", shares: null, price: null, est_shares: null, est_cost: null }]);
    expect(nextRunFigures(r, new Map()).legs[0]).toMatchObject({ shares: null, cost: 200, price: null });
  });
});

describe("plan formatting", () => {
  it("writes New York times and the price basis in words", () => {
    expect(formatEtTime("10:30")).toBe("10:30 AM");
    expect(formatEtTime("15:05")).toBe("3:05 PM");
    expect(formatEtTime("12:00")).toBe("12:00 PM");
    expect(priceBasisText("10:30")).toBe("at about 10:30 AM ET");
    expect(priceBasisText(null)).toBe("at the close");
  });

  it("links a run to its transaction or conversion", () => {
    expect(runHref({ row_type: "transaction", id: 7 })).toBe("/transactions?edit=7");
    expect(runHref({ row_type: "fx_conversion", id: 3 })).toBe("/conversions?open=3#conversion-3");
  });
});
