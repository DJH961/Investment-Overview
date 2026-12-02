import { describe, expect, it } from "vitest";
import type { PlanHistoryRow } from "../../lib/queries/recurring";
import { groupRuns } from "./runs";

const row = (over: Partial<PlanHistoryRow>): PlanHistoryRow => ({
  row_type: "transaction",
  id: 1,
  due_date: "2026-11-25",
  date: "2026-11-26",
  kind: "buy",
  is_estimate: false,
  label: "A",
  symbol: "A",
  currency: "USD",
  quantity: "1",
  price: "10",
  total: "10",
  fees: null,
  sent: null,
  received: null,
  price_time: null,
  ...over,
});

describe("groupRuns", () => {
  it("makes one run per due date with summed totals and the least settled status", () => {
    const runs = groupRuns([
      row({ id: 1, total: "100", is_estimate: true, price_time: "10:30" }),
      row({ id: 2, total: "200", is_estimate: false }),
      row({ id: 3, due_date: "2026-10-25", date: "2026-10-27", total: "50" }),
    ]);
    expect(runs.map((r) => [r.rows.length, r.total, r.estimate, r.priceTime])).toEqual([
      [2, 300, true, "10:30"],
      [1, 50, false, null],
    ]);
  });
});
