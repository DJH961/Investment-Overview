import { act, renderHook } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

const rows = [
  { id: 1, row_type: "transaction", plan_id: 7, due_date: "2026-11-26" },
  { id: 2, row_type: "transaction", plan_id: 7, due_date: "2026-10-27" },
  { id: 3, row_type: "transaction", plan_id: 7, due_date: "2026-11-26" },
  { id: 4, row_type: "fx_conversion", plan_id: 8, due_date: "2026-11-29" },
];
vi.mock("../../lib/queries/recurring", () => ({ useEstimates: () => ({ data: { rows } }) }));

import { useEstimateQueue } from "./EstChip";

describe("useEstimateQueue: Review opens the +/- sheet", () => {
  it("queues the tapped row, then its due date's others, then the plan's other dates", () => {
    const { result } = renderHook(() => useEstimateQueue());
    let opened = false;
    act(() => {
      opened = result.current.open(1);
    });
    expect(opened).toBe(true);
    expect(result.current.queue.map((r) => r.id)).toEqual([1, 3, 2]);
  });

  it("reports false for a row it does not hold, so the page opens the form", () => {
    const { result } = renderHook(() => useEstimateQueue());
    let opened = true;
    act(() => {
      opened = result.current.open(4); // a conversion, not a transaction
    });
    expect(opened).toBe(false);
    expect(result.current.queue).toEqual([]);
  });
});
