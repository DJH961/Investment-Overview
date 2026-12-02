import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { AutoBadge, autoNote } from "./AutoBadge";

describe("AutoBadge", () => {
  it("is a word, with the plan in the hover text", () => {
    render(<AutoBadge isAuto planName="Deposit plan, every 2 weeks" />);
    const badge = screen.getByText("Auto").closest(".chip");
    expect(badge).toHaveAttribute("title", "Added by plan: Deposit plan, every 2 weeks");
  });

  it("renders nothing for a hand-entered row", () => {
    const { container } = render(<AutoBadge isAuto={false} planName={null} />);
    expect(container).toBeEmptyDOMElement();
  });

  it("says so when the plan was deleted", () => {
    expect(autoNote(null)).toBe("Added by a recurring plan");
  });
});
