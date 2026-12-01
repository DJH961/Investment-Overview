import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { dayWords } from "../Freshness/useScreenPhase";
import { DaySplit } from "./DaySplit";

describe("a US market holiday reads as one long night", () => {
  it("the split's night part says Holiday, the move stays visible", () => {
    const { container } = render(<DaySplit sessionPct={0.0081} overnightPct={-0.0045} currency="EUR" holiday />);
    expect(container).toHaveTextContent("Holiday");
    expect(container).not.toHaveTextContent("Overnight");
    expect(container).toHaveTextContent("0.45");
    expect(container.querySelector("[title*='holiday']")).not.toBeNull();
  });

  it("an ordinary night still says Overnight", () => {
    const { container } = render(<DaySplit sessionPct={0.0081} overnightPct={-0.0045} currency="EUR" />);
    expect(container).toHaveTextContent("Overnight");
  });

  it("the night chip shows on a holiday (a weekday holiday has a gap over a day)", () => {
    expect(dayWords("holiday", "2026-11-25", "UTC", false)).toMatchObject({ night: true, holiday: true });
    expect(dayWords("closed", "2026-11-27", "UTC", false)).toMatchObject({ night: false, holiday: false });
    expect(dayWords("closed", "2026-11-24", "UTC", true)).toMatchObject({ night: true, holiday: false });
  });

});
