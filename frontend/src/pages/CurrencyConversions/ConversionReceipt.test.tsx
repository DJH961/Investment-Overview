import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { describe, expect, it, vi } from "vitest";
import type { FxConversion } from "../../lib/queries/manage";
import { autoCaption } from "./AutoBadge";
import { ConversionReceipt } from "./ConversionReceipt";

const conv = (over: Record<string, unknown> = {}) =>
  ({
    id: 5,
    date: "2026-11-27",
    eur_sent: "1000",
    usd_received: "1160.45",
    fees_eur: "2.5",
    note: null,
    effective_rate: "1.1605",
    from_ccy: "EUR",
    to_ccy: "USD",
    direction: "to_usd",
    provider: "wise",
    kept_usd: "0",
    rate: "1.1605",
    all_in_rate: "1.1576",
    ecb_rate: "1.1651",
    ecb_rate_date: "2026-11-27",
    off_pct: "-0.0065",
    cost_eur: "6.5",
    used_by: [],
    remaining_usd: "1160.45",
    is_estimate: true,
    is_auto: true,
    plan_id: 1,
    plan_name: "Conversion plan, every month",
    ...over,
  }) as unknown as FxConversion;

const view = (c: FxConversion, onSettle?: () => void) =>
  render(
    <MemoryRouter>
      <ConversionReceipt c={c} onSettle={onSettle} onEdit={() => undefined} />
    </MemoryRouter>,
  );

describe("autoCaption", () => {
  it("turns the plan label into a sentence", () => {
    expect(autoCaption("Deposit plan, every month")).toBe("Added by your monthly deposit plan");
    expect(autoCaption("Conversion plan, every week")).toBe("Added by your weekly conversion plan");
    expect(autoCaption(null)).toBe("Added by a recurring plan");
  });
});

describe("ConversionReceipt", () => {
  it("reads as a receipt with the ECB comparison set apart, and Confirm for an estimate", () => {
    const onSettle = vi.fn();
    view(conv(), onSettle);
    expect(screen.getByText(/Added by your monthly conversion plan\. Figures are estimated until you confirm\./)).toBeInTheDocument();
    for (const label of ["Fees", "Your rate", "After fees", "Cost vs ECB", "Used for"]) {
      expect(screen.getByText(label)).toBeInTheDocument();
    }
    // No boxed comparison (owner 2026-12-02): the ECB rate is a plain line, set in italics.
    expect(screen.queryByRole("region", { name: "Compared with the ECB" })).toBeNull();
    expect(screen.getByText("1.1651").closest(".receipt__line")).toHaveClass("receipt__line--reference");
    expect(screen.getByText(/-€6\.50/)).toBeInTheDocument();
    expect(screen.getByText("Not used yet")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Confirm" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Edit" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Trail" })).toBeInTheDocument();
  });

  it("leaves out the estimate sentence and Confirm once confirmed, and the plan sentence for a hand entry", () => {
    view(conv({ is_estimate: false, is_auto: false, plan_name: null }));
    expect(screen.queryByText(/Added by/)).toBeNull();
    expect(screen.queryByText(/estimated/)).toBeNull();
    expect(screen.queryByRole("button", { name: "Confirm" })).toBeNull();
  });
});
