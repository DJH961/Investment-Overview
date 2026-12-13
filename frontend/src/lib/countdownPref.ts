/**
 * The "Market chip countdown" display setting (`display.market_chip_countdown`): when the
 * market chip, the top bar status line and the clock head count down to a bell ("Closed for
 * 42 min") instead of naming a time ("Open until 4 PM"), or ("simple") only say "Open" / "Closed".
 * Module level like the format prefs,
 * so plain functions read it; `lib/displayPrefs.tsx` feeds it.
 */
export type CountdownMode = "hour" | "quarter" | "countdown" | "times" | "simple";

export const COUNTDOWN_MODES: readonly CountdownMode[] = ["hour", "quarter", "countdown", "times", "simple"];

const MINUTE = 60_000;

/** Milliseconds before a bell from which the wording counts down (0: never, Infinity: always). */
export const COUNTDOWN_WINDOWS: Record<CountdownMode, number> = {
  hour: 60 * MINUTE,
  quarter: 15 * MINUTE,
  countdown: Number.POSITIVE_INFINITY,
  times: 0,
  simple: 0,
};

let MODE: CountdownMode = "hour";

export function setCountdownMode(mode: CountdownMode): void {
  MODE = mode;
}

export function getCountdownMode(): CountdownMode {
  return MODE;
}

/** The countdown window of the chosen mode. */
export function countdownWindow(mode: CountdownMode = MODE): number {
  return COUNTDOWN_WINDOWS[mode];
}

/**
 * The "Market sessions" display setting (`display.market_sessions`): "detailed" names
 * pre-market, after hours and overnight (and draws their bands on the clock); "regular"
 * treats everything outside regular hours as plain Closed. Independent of the countdown
 * wording above. `lib/displayPrefs.tsx` feeds it.
 */
export type SessionsMode = "detailed" | "regular";

export const SESSIONS_MODES: readonly SessionsMode[] = ["detailed", "regular"];

let SESSIONS: SessionsMode = "detailed";

export function setSessionsMode(mode: SessionsMode): void {
  SESSIONS = mode;
}

export function getSessionsMode(): SessionsMode {
  return SESSIONS;
}
