import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { describe, expect, it } from "vitest";
import type { DepositRowDto } from "../../lib/queries/activity";
import { AutoBadge } from "../CurrencyConversions/AutoBadge";
import { ActivityReceipt } from "./ActivityReceipt";
import { PhoneActivityList, type PhoneActivityItem } from "./PhoneActivity";

const LONG = "Monthly savings plan top-up, standing order reference 2026-11 carried over from the previous broker account";

const row: DepositRowDto = {
  id: 7,
  date: "2026-11-02",
  account: "Main",
  kind: "deposit",
  amount_native: "270",
  currency: "USD",
  amount: "250",
  amount_other: "270",
  description: LONG,
  effective_rate: "1.1778",
  rate_source: "conversions",
  conversion_batches: [
    { conversion_id: 11, date: "2026-10-31", usd: "800", eur: "680" },
    { conversion_id: 12, date: "2026-10-30", usd: "100", eur: "85" },
    { conversion_id: 13, date: "2026-10-15", usd: "50", eur: "42" },
    { conversion_id: 14, date: "2026-09-30", usd: "20", eur: "17" },
    { conversion_id: 15, date: "2026-09-15", usd: "10", eur: "8" },
  ],
  is_auto: true,
  plan_run_open: false,
  plan_id: 1,
  plan_name: "Deposit plan, every month",
};

const items: PhoneActivityItem[] = [
  {
    key: "1",
    date: "2026-11-02",
    title: "Nov 2, 2026",
    sub: "Main",
    amount: "250",
    amountOther: "270",
    tags: <AutoBadge isAuto planName="Deposit plan, every month" />,
    panel: <ActivityReceipt r={row} />,
  },
];

const view = (ui: React.ReactNode) => render(<MemoryRouter>{ui}</MemoryRouter>);

describe("PhoneActivityList", () => {
  it("marks an auto row with the word Auto in the tag line", () => {
    view(<PhoneActivityList items={items} currency="EUR" totalLabel="Net" />);
    expect(screen.getByText("Auto")).toBeInTheDocument();
  });

  it("opens the receipt: plan caption, one-line description, three conversions then the rest", async () => {
    view(<PhoneActivityList items={items} currency="EUR" totalLabel="Net" />);
    expect(screen.queryByText("Paid from")).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: /Nov 2, 2026/ }));
    expect(screen.getByText("Added by your monthly deposit plan.")).toBeInTheDocument();
    expect(screen.getByText(LONG)).toHaveClass("receipt__text--clamped");
    await userEvent.click(screen.getByRole("button", { name: "Show more" }));
    expect(screen.getByText(LONG)).not.toHaveClass("receipt__text--clamped");
    // Three conversion links, each to the conversion opened on its page.
    const links = screen.getAllByRole("link");
    expect(links).toHaveLength(3 + 1); // + Edit
    expect(links[0]).toHaveAttribute("href", "/conversions?open=11#conversion-11");
    expect(screen.getByText("2 more conversions")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Show" }));
    expect(screen.getAllByRole("link")).toHaveLength(5 + 1);
    expect(screen.getByText("Average rate")).toBeInTheDocument();
    expect(screen.getByText("1.1778")).toBeInTheDocument();
  });
});
