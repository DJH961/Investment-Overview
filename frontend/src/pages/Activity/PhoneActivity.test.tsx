import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { AutoBadge } from "../CurrencyConversions/AutoBadge";
import { PhoneActivityList, type PhoneActivityItem } from "./PhoneActivity";

const LONG = "Monthly savings plan top-up, standing order reference 2026-11 carried over from the previous broker account";

const items: PhoneActivityItem[] = [
  {
    key: "1",
    date: "2026-11-02",
    title: "Nov 2, 2026",
    badge: <AutoBadge isAuto planName="Deposit plan, every month" />,
    sub: "Main",
    amount: "250",
    amountOther: "270",
    pill: "Deposit",
    pillSub: "Converted",
    details: [
      { label: "Native", value: "$270.00" },
      { label: "Added by plan", value: "Deposit plan, every month" },
      { label: "Description", value: LONG, text: true },
    ],
  },
];

describe("PhoneActivityList", () => {
  it("marks an auto row with the word Auto", () => {
    render(<PhoneActivityList items={items} currency="EUR" totalLabel="Net" />);
    expect(screen.getByText("Auto")).toBeInTheDocument();
    expect(screen.queryByText("Converted")).toBeNull(); // the badge takes the line under the pill
  });

  it("shows a long description in full, on its own full-width line, once the row is open", () => {
    render(<PhoneActivityList items={items} currency="EUR" totalLabel="Net" />);
    expect(screen.queryByText(LONG)).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: /Nov 2, 2026/ }));
    const value = screen.getByText(LONG);
    expect(value).toHaveClass("phone-act-row__value--text");
    expect(value.closest(".phone-act-row__detail")).toHaveClass("phone-act-row__detail--wide");
    expect(screen.getByText("Deposit plan, every month")).toBeInTheDocument();
  });
});
