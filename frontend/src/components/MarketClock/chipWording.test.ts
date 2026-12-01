import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { getFormatPrefs, setFormatPrefs } from "../../lib/format";
import type { MarketPhase } from "../../lib/marketPhase";
import { anchorTime, stateWording, type StateWording, type WordingInput } from "./chipWording";

const NY = "America/New_York";
let before: ReturnType<typeof getFormatPrefs>;
beforeEach(() => {
  before = getFormatPrefs();
  setFormatPrefs({ hour12: true });
});
afterEach(() => setFormatPrefs({ hour12: before.hour12 }));

/** Late November 2026 is EST: 09:30 ET = 14:30Z, 16:00 ET = 21:00Z, the half day closes 13:00 ET = 18:00Z. */
function wording(o: { state: string; now: string; target: string; open?: boolean; phase?: MarketPhase | null }): StateWording {
  const now = new Date(o.now);
  const at = Date.parse(o.target);
  const input: WordingInput = {
    state: o.state,
    open: o.open ?? o.state === "Open",
    phase: o.phase ?? null,
    remaining: at - now.getTime() > 0 ? at - now.getTime() : null,
    target: o.target,
    now,
    timeZone: NY,
  };
  return stateWording(input);
}

describe("stateWording: state, 'until', the shortest anchor", () => {
  it("open: the close as a time", () => {
    expect(wording({ state: "Open", now: "2026-11-24T18:00:00Z", target: "2026-11-24T21:00:00Z" })).toEqual({
      full: "Open until 4 PM",
      short: "Open until 4 PM",
      brief: "Open · 4 PM",
      word: "Open",
    });
  });

  it("a half day names the early close", () => {
    expect(wording({ state: "Open", now: "2026-11-27T15:00:00Z", target: "2026-11-27T18:00:00Z" }).full).toBe("Open until 1 PM");
  });

  it("closed overnight: the next open as a time", () => {
    const w = wording({ state: "Closed", now: "2026-11-24T23:00:00Z", target: "2026-11-25T14:30:00Z" });
    expect(w.full).toBe("Closed until 9:30 AM");
    expect(w.short).toBe("Closed until 9:30 AM");
    expect(w.brief).toBe("Closed · 9:30 AM");
    expect(w.word).toBe("Closed");
  });

  it("closed over the weekend: the day on phones, with the time on wide screens", () => {
    const w = wording({ state: "Closed", now: "2026-11-20T22:00:00Z", target: "2026-11-23T14:30:00Z" });
    expect(w).toEqual({ full: "Closed until Mon 9:30 AM", short: "Closed until Mon", brief: "Closed · Mon", word: "Closed" });
  });

  it("holiday: always the day", () => {
    const w = wording({ state: "Holiday", now: "2026-11-26T17:00:00Z", target: "2026-11-27T14:30:00Z", phase: "holiday" });
    expect(w).toEqual({ full: "Holiday until Fri 9:30 AM", short: "Holiday until Fri", brief: "Holiday · Fri", word: "Holiday" });
  });

  it("under an hour to a bell it counts live", () => {
    expect(wording({ state: "Open", now: "2026-11-24T20:18:00Z", target: "2026-11-24T21:00:00Z" })).toEqual({
      full: "Closes in 42 min",
      short: "Closes in 42 min",
      brief: "Closes in 42 min",
      word: "Open",
    });
    expect(wording({ state: "Closed", now: "2026-11-25T13:48:00Z", target: "2026-11-25T14:30:00Z" }).full).toBe("Opens in 42 min");
    // Rounded up, never 0 before the bell.
    expect(wording({ state: "Open", now: "2026-11-24T20:59:50Z", target: "2026-11-24T21:00:00Z" }).full).toBe("Closes in 1 min");
    // Exactly an hour out still counts.
    expect(wording({ state: "Open", now: "2026-11-24T20:00:00Z", target: "2026-11-24T21:00:00Z" }).full).toBe("Closes in 60 min");
    expect(wording({ state: "Open", now: "2026-11-24T19:59:59Z", target: "2026-11-24T21:00:00Z" }).full).toBe("Open until 4 PM");
  });

  it("from the bell until the close settles: Closing / Opening", () => {
    expect(wording({ state: "Open", now: "2026-11-24T21:00:10Z", target: "2026-11-24T21:00:00Z", phase: "closing" })).toEqual({
      full: "Closing",
      short: "Closing",
      brief: "Closing",
      word: "Closing",
    });
    expect(wording({ state: "Closed", now: "2026-11-25T14:30:10Z", target: "2026-11-25T14:30:00Z", phase: "opening" }).word).toBe("Opening");
  });

  it("settled: back to 'Closed until 9:30 AM'", () => {
    expect(wording({ state: "Closed", now: "2026-11-24T21:10:00Z", target: "2026-11-25T14:30:00Z", phase: "closed" }).full).toBe("Closed until 9:30 AM");
  });

  it("no instant: the state alone", () => {
    const w = stateWording({ state: "Closed", open: false, phase: "closed", remaining: null, target: null, now: new Date(), timeZone: NY });
    expect(w).toEqual({ full: "Closed", short: "Closed", brief: "Closed", word: "Closed" });
  });

  it("a '·' only ever appears in the brief fallback", () => {
    const cases = [
      wording({ state: "Open", now: "2026-11-24T18:00:00Z", target: "2026-11-24T21:00:00Z" }),
      wording({ state: "Open", now: "2026-11-24T20:18:00Z", target: "2026-11-24T21:00:00Z" }),
      wording({ state: "Closed", now: "2026-11-24T23:00:00Z", target: "2026-11-25T14:30:00Z" }),
      wording({ state: "Closed", now: "2026-11-20T22:00:00Z", target: "2026-11-23T14:30:00Z" }),
      wording({ state: "Holiday", now: "2026-11-26T17:00:00Z", target: "2026-11-27T14:30:00Z" }),
      wording({ state: "Open", now: "2026-11-24T21:00:10Z", target: "2026-11-24T21:00:00Z", phase: "closing" }),
    ];
    for (const w of cases) {
      for (const text of [w.full, w.short, w.word]) expect(text).not.toContain("·");
      expect(w.brief.includes("·") || w.brief === w.full).toBe(true);
      // Never the old "Open · 1h 46m" span.
      expect(w.full).not.toMatch(/\d+h \d+m/);
    }
  });
});

describe("anchorTime", () => {
  it("12-hour: whole hours lose their ':00'", () => {
    expect(anchorTime(Date.parse("2026-11-24T21:00:00Z"), NY)).toBe("4 PM");
    expect(anchorTime(Date.parse("2026-11-24T14:30:00Z"), NY)).toBe("9:30 AM");
  });
  it("24-hour keeps its zeros", () => {
    setFormatPrefs({ hour12: false });
    expect(anchorTime(Date.parse("2026-11-24T21:00:00Z"), NY)).toBe("16:00");
  });
});
