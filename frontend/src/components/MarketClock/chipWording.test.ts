import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { setCountdownMode } from "../../lib/countdownPref";
import { getFormatPrefs, setFormatPrefs } from "../../lib/format";
import { clockLabel } from "./MarketClock";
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
      full: "Open for 42 min",
      short: "Open for 42 min",
      brief: "Open for 42 min",
      word: "Open",
    });
    expect(wording({ state: "Closed", now: "2026-11-25T13:48:00Z", target: "2026-11-25T14:30:00Z" }).full).toBe("Closed for 42 min");
    // Rounded up, never 0 before the bell.
    expect(wording({ state: "Open", now: "2026-11-24T20:59:50Z", target: "2026-11-24T21:00:00Z" }).full).toBe("Open for 1 min");
    // Exactly an hour out still counts.
    expect(wording({ state: "Open", now: "2026-11-24T20:00:00Z", target: "2026-11-24T21:00:00Z" }).full).toBe("Open for 1 h");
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

describe("the Market chip countdown setting", () => {
  afterEach(() => setCountdownMode("hour"));
  const at = (now: string, target: string, state = "Open") => wording({ state, now, target }).full;
  const FAR = ["2026-11-24T18:00:00Z", "2026-11-24T21:00:00Z"] as const; // 3 h to the close
  const MID = ["2026-11-24T20:30:00Z", "2026-11-24T21:00:00Z"] as const; // 30 min
  const NEAR = ["2026-11-24T20:50:00Z", "2026-11-24T21:00:00Z"] as const; // 10 min

  it("default: the last hour before a bell", () => {
    expect([at(...FAR), at(...MID), at(...NEAR)]).toEqual(["Open until 4 PM", "Open for 30 min", "Open for 10 min"]);
  });
  it("last 15 minutes", () => {
    setCountdownMode("quarter");
    expect([at(...FAR), at(...MID), at(...NEAR)]).toEqual(["Open until 4 PM", "Open until 4 PM", "Open for 10 min"]);
  });
  it("always: a countdown at any distance", () => {
    setCountdownMode("countdown");
    expect(at(...FAR)).toBe("Open for 3 h");
    expect(at("2026-11-24T19:14:00Z", "2026-11-24T21:00:00Z")).toBe("Open for 1 h 46 min");
    expect(at("2026-11-20T22:00:00Z", "2026-11-23T14:30:00Z", "Closed")).toBe("Closed for 2 d 16 h");
    expect(at(...NEAR)).toBe("Open for 10 min");
  });
  it("never: always times, even in the last minute", () => {
    setCountdownMode("times");
    expect([at(...FAR), at(...MID), at(...NEAR)]).toEqual(["Open until 4 PM", "Open until 4 PM", "Open until 4 PM"]);
    expect(at("2026-11-24T20:59:30Z", "2026-11-24T21:00:00Z")).toBe("Open until 4 PM");
  });
  it("the clock head follows it too", () => {
    setCountdownMode("times");
    const base = { open: true, remaining: 10 * 60_000, bellRang: null, phase: null, target: "2026-11-24T21:00:00Z", now: new Date("2026-11-24T20:50:00Z"), timeZone: NY } as const;
    expect(clockLabel(base).long).toBe("Open until 4 PM");
    setCountdownMode("hour");
    expect(clockLabel(base).long).toBe("Until the closing bell");
  });
});

describe("the extended session names itself", () => {
  const now = new Date("2026-12-07T22:00:00Z"); // 17:00 ET, after hours
  const base = { state: "Closed", open: false, phase: null, remaining: 17 * 3_600_000, target: "2026-12-08T14:30:00Z", now, timeZone: NY } as const;
  it("after hours until its end, the word alone when tight, no dot in the long forms", () => {
    expect(stateWording({ ...base, extended: { label: "After hours", endsAt: "2026-12-08T01:00:00Z" } })).toEqual({
      full: "After hours until 8 PM",
      short: "After hours until 8 PM",
      brief: "After hours · 8 PM",
      word: "After hours",
    });
  });
  it("overnight and pre-market; the break and weekends keep 'Closed until'", () => {
    expect(stateWording({ ...base, extended: { label: "Overnight", endsAt: "2026-12-08T09:00:00Z" } }).full).toBe("Overnight until 4 AM");
    expect(stateWording({ ...base, extended: null }).full).toBe("Closed until 9:30 AM");
  });
  it("pre-market within the countdown window still counts down", () => {
    const soon = { ...base, now: new Date("2026-12-08T14:00:00Z"), remaining: 30 * 60_000, extended: { label: "Pre-market", endsAt: "2026-12-08T14:30:00Z" } };
    expect(stateWording(soon).full).toBe("Closed for 30 min");
  });
  it("every countdown starts with the state, never 'Opens' or 'Closes'", () => {
    for (const open of [true, false]) {
      const w = stateWording({ ...base, open, state: open ? "Open" : "Closed", remaining: 10 * 60_000, extended: null });
      expect(w.full.split(" ")[0]).toBe(open ? "Open" : "Closed");
    }
  });
  it("simple: only Open or Closed, whatever the session, holiday or countdown", () => {
    const simple = { ...base, simple: true };
    expect(stateWording(simple)).toEqual({ full: "Closed", short: "Closed", brief: "Closed", word: "Closed" });
    expect(stateWording({ ...simple, remaining: 5 * 60_000 }).full).toBe("Closed");
    expect(stateWording({ ...simple, state: "Holiday", phase: "holiday", extended: null }).full).toBe("Closed");
    expect(stateWording({ ...simple, state: "Open", open: true, extended: null }).full).toBe("Open");
    expect(stateWording({ ...simple, phase: "opening" }).full).toBe("Open");
    expect(stateWording({ ...simple, state: "Open", open: true, phase: "closing" }).full).toBe("Closed");
  });
});
