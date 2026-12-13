import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { MarketClock, type ClockFreshness } from "./MarketClock";
import { closeHourLabel, extendedNow, sessionBands } from "./sessionBands";
import { setSessionsMode } from "../../lib/countdownPref";
import { stateWording } from "./chipWording";
import { setFormatPrefs } from "../../lib/format";

beforeEach(() => setFormatPrefs({ hour12: true }));

vi.mock("../../lib/timezone", () => ({ useTimeZone: () => "UTC" }));

// Mon 7 Dec 2026 after the close (21:00 UTC) to Tue 8 Dec 14:30 UTC (the open), as the server sends it.
const spans = [
  { phase: "post", starts_at: "2026-12-07T21:00:00Z", ends_at: "2026-12-08T01:00:00Z" },
  { phase: "break", starts_at: "2026-12-08T01:00:00Z", ends_at: "2026-12-08T02:00:00Z" },
  { phase: "overnight", starts_at: "2026-12-08T02:00:00Z", ends_at: "2026-12-08T09:00:00Z" },
  { phase: "pre", starts_at: "2026-12-08T09:00:00Z", ends_at: "2026-12-08T14:30:00Z" },
];
const night: ClockFreshness = {
  market_state: "closed",
  next_close_at: "2026-12-08T21:00:00Z",
  next_open_at: "2026-12-08T14:30:00Z",
  last_close_at: "2026-12-07T21:00:00Z",
  phase: "overnight",
  session_phases: spans,
};

describe("Market sessions: Open and closed", () => {
  it("drops the extended sessions but keeps the countdown", () => {
    const at = new Date("2026-12-08T04:00:00Z");
    expect(extendedNow(spans, at.getTime())?.label).toBeTruthy();
    setSessionsMode("regular");
    try {
      expect(extendedNow(spans, at.getTime())).toBeNull();
      expect(sessionBands(spans, at.getTime())).toEqual([]);
      const extended = extendedNow(spans, at.getTime());
      // Far from the bell: the plain state and its time, no "Overnight".
      expect(stateWording({ state: "Closed", open: false, phase: null, remaining: 10.5 * 3600_000, target: "2026-12-08T14:30:00Z", now: at, timeZone: "UTC", extended, countdownMs: 3600_000 }).short).toBe("Closed until 2:30 PM");
      // Within the countdown window it still counts down.
      expect(stateWording({ state: "Closed", open: false, phase: null, remaining: 42 * 60_000, target: "2026-12-08T14:30:00Z", now: at, timeZone: "UTC", extended, countdownMs: 3600_000 }).short).toBe("Closed for 42 min");
    } finally {
      setSessionsMode("detailed");
    }
  });
});

describe("sessionBands", () => {
  it("tiles the closed stretch in percent and marks the current phase", () => {
    const bands = sessionBands(spans, new Date("2026-12-08T04:00:00Z").getTime());
    expect(bands.map((b) => b.phase)).toEqual(["post", "break", "overnight", "pre"]);
    expect(bands.reduce((sum, b) => sum + b.width, 0)).toBeCloseTo(100, 6);
    expect(bands.map((b) => b.now)).toEqual([false, false, true, false]);
    // Only a band wide enough carries its words; the break is a gap with none.
    expect(bands.map((b) => b.showLabel)).toEqual([true, false, true, true]);
    expect(bands[1].label).toBeNull();
  });
  it("says nothing before the night sessions existed (no extended phase in the stretch)", () => {
    const old = [{ phase: "closed", starts_at: "2026-12-01T21:00:00Z", ends_at: "2026-12-02T14:30:00Z" }];
    expect(sessionBands(old, 0)).toEqual([]);
    expect(sessionBands(null, 0)).toEqual([]);
  });
  it("names the close hour from the server's last close, half days included", () => {
    expect(closeHourLabel("2026-12-07T21:00:00Z", "America/New_York")).toBe("4:00 PM");
    expect(closeHourLabel("2026-12-24T18:00:00Z", "America/New_York")).toBe("1:00 PM");
    expect(closeHourLabel(null)).toBeNull();
  });
});

describe("MarketClock bands", () => {
  it("draws labeled bands and the close caption in the user zone while the session is shut", () => {
    render(<MarketClock freshness={night} now={new Date("2026-12-08T04:00:00Z")} />);
    const bands = screen.getByTestId("market-clock-bands");
    expect(bands).toHaveTextContent("After hours");
    expect(bands).toHaveTextContent("Overnight");
    expect(bands).toHaveTextContent("Pre-market");
    expect(bands.querySelector(".market-clock__band--now")).toHaveAttribute("data-phase", "overnight");
    expect(screen.getByTestId("market-clock-bands-note")).toHaveTextContent(
      "Values use the 9:00 PM close",
    );
  });
  it("says what the big number counts to", () => {
    render(<MarketClock freshness={night} now={new Date("2026-12-08T04:00:00Z")} />);
    expect(screen.getByTestId("market-clock-digits-note")).toHaveTextContent("until the market opens");
  });
  it("draws none while open or without server phases", () => {
    render(<MarketClock freshness={{ ...night, session_phases: null }} now={new Date("2026-12-08T04:00:00Z")} />);
    expect(screen.queryByTestId("market-clock-bands")).toBeNull();
  });
});
