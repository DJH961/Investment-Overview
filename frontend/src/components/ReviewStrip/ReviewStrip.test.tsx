import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";

const estimates = vi.hoisted(() => ({ data: undefined as unknown }));

vi.mock("../../lib/queries/recurring", () => ({ useEstimates: () => estimates }));
vi.mock("../SettleSheet", () => ({ SettleSheet: () => null }));

import { ReviewStrip } from "./ReviewStrip";

const row = (id: number) => ({ id, plan_id: 1, row_type: "transaction" });

describe("ReviewStrip", () => {
  beforeEach(() => {
    estimates.data = undefined;
  });

  it("shows nothing when there is nothing to review", () => {
    estimates.data = { count: 0, groups: [], rows: [] };
    const { container } = render(<ReviewStrip />, { wrapper: MemoryRouter });
    expect(container).toBeEmptyDOMElement();
  });

  it("counts the entries the sheet walks and offers Import and Review", () => {
    // Two runs, three entries: the strip counts entries, as the sheet does ("1 of 3").
    estimates.data = { count: 2, groups: [{ plan_id: 1, kind: "buy", count: 2 }], rows: [row(1), row(2), row(3)] };
    render(<ReviewStrip />, { wrapper: MemoryRouter });
    expect(screen.getByRole("region", { name: "Entries to review" })).toHaveTextContent("3 entries to review");
    expect(screen.getByRole("link", { name: "Import" })).toHaveAttribute("href", "/import");
    expect(screen.getByRole("button", { name: "Review" })).toBeInTheDocument();
  });
});
