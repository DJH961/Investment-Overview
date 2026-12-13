import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { ExtendedHours } from "../../lib/queries/extendedHours";
import { extendedHoursFixture } from "../../fixtures/extendedHours";

const state = vi.hoisted(() => ({ data: null as ExtendedHours | null, run: vi.fn() }));
vi.mock("../../lib/queries/extendedHours", () => ({
  useExtendedHours: () => ({ data: state.data, isPending: false, isError: false, refetch: vi.fn() }),
  useRunExtendedHours: () => ({ mutate: state.run, isPending: false }),
}));
vi.mock("../../components/Toast", () => ({ useToast: () => ({ toast: vi.fn() }) }));

import { ExtendedHoursCard, summaryLine, tiingoLine } from "./ExtendedHoursCard";

describe("ExtendedHoursCard", () => {
  it("says in words how many symbols got overnight data and shows Yes/No with words", () => {
    state.data = extendedHoursFixture("nice") as unknown as ExtendedHours;
    render(<ExtendedHoursCard />);
    expect(
      screen.getByText(/Overnight prices for 4 of 8 symbols in the last 8 days \(Yahoo bars 0, Yahoo quote 3, Tiingo 3\)/),
    ).toBeInTheDocument();
    // Each provider stays apart: a cell names the sources that delivered.
    expect(screen.getAllByText("from Yahoo quote, Tiingo").length).toBe(2);
    expect(screen.getAllByText("from Tiingo").length).toBe(1);
    expect(screen.getByText(/Tiingo: asked 8 symbols, 3 answered\./)).toBeInTheDocument();
    expect(screen.getByText("skipped: mutual fund")).toBeInTheDocument();
    expect(screen.getByText(/5m bars: RuntimeError/)).toBeInTheDocument();
    // Never colour alone: every cell carries the word.
    expect(screen.getAllByText("Yes").length).toBeGreaterThan(10);
    expect(screen.getAllByText("No").length).toBeGreaterThan(10);
    for (const head of ["Pre", "Post", "Break", "Overnight", "Weekend", "Regular (control)"]) {
      expect(screen.getAllByText(head).length).toBeGreaterThan(0);
    }
  });

  it("starts a run from the button", () => {
    state.data = extendedHoursFixture("nice") as unknown as ExtendedHours;
    render(<ExtendedHoursCard />);
    fireEvent.click(screen.getByRole("button", { name: /Run now/ }));
    expect(state.run).toHaveBeenCalled();
  });

  it("asks for a first run when nothing has been probed", () => {
    state.data = extendedHoursFixture("empty") as unknown as ExtendedHours;
    render(<ExtendedHoursCard />);
    expect(screen.getByText("No probe run yet.")).toBeInTheDocument();
    expect(screen.getByText(/first probe run has not finished/)).toBeInTheDocument();
    expect(summaryLine(state.data)).toBe("No probe run yet.");
  });

  it("says plainly why Tiingo was not asked", () => {
    expect(tiingoLine("skipped: no Tiingo token")).toBe("Tiingo: not asked (no Tiingo token).");
    expect(tiingoLine(null)).toBe("");
  });
});
