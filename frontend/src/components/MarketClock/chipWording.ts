import { formatTime, parseInstant } from "../../lib/format";
import { countdownWindow, getCountdownMode } from "../../lib/countdownPref";
import type { MarketPhase } from "../../lib/marketPhase";

const MINUTE = 60_000;
const HOUR = 60 * MINUTE;
const DAY = 24 * HOUR;


/** "4 PM" / "9:30 AM" (12-hour style, the full hour drops its ":00"), or "16:00" in 24-hour style. */
export function anchorTime(at: number | Date, timeZone?: string): string {
  return formatTime(new Date(at), timeZone).replace(/:00 (AM|PM)$/, " $1");
}

/** "Mon": the weekday of an instant in `timeZone`. */
export function anchorDay(at: number | Date, timeZone?: string): string {
  return new Intl.DateTimeFormat("en-US", { weekday: "short", timeZone }).format(at);
}

/** "42 min", "1 h 46 min", "2 d 3 h": rounded up, never 0 before the moment. */
function spanWord(ms: number): string {
  const mins = Math.max(1, Math.ceil(ms / MINUTE));
  if (mins < 60) return `${mins} min`;
  if (mins < 24 * 60) return mins % 60 ? `${Math.floor(mins / 60)} h ${mins % 60} min` : `${mins / 60} h`;
  const hours = Math.floor((mins % 1440) / 60);
  return hours ? `${Math.floor(mins / 1440)} d ${hours} h` : `${Math.floor(mins / 1440)} d`;
}

/**
 * The four widths of the market state wording, widest first. One pattern: the state, the
 * word "until" and the shortest unambiguous anchor ("Open until 4 PM", "Closed until Mon").
 * - `full`: wide screens, a day anchor also carries the time ("Closed until Mon 9:30 AM");
 * - `short`: phones ("Closed until Mon");
 * - `brief`: the fallback when even "until" does not fit ("Closed · Mon"), the only
 *   variant with a "·";
 * - `word`: the state alone ("Open").
 * Every variant starts with the state, so the first word says where the market stands. Under
 * an hour to a bell it counts live ("Open for 42 min" / "Closed for 42 min"); from the bell
 * until the server settles the close it says "Closing" (or "Opening"). The "simple" setting
 * says only "Open" or "Closed".
 */
export interface StateWording {
  full: string;
  short: string;
  brief: string;
  word: string;
}

export interface WordingInput {
  /** "Open", "Closed", "Holiday". */
  state: string;
  open: boolean;
  phase: MarketPhase | null;
  /** Milliseconds to the next bell, null when unknown or already past. */
  remaining: number | null;
  /** The bell being counted to (ISO). */
  target: string | null;
  now: Date;
  timeZone?: string;
  /** Counts down within this long of the bell (default: the "Market status wording" setting). */
  countdownMs?: number;
  /** Only "Open" / "Closed" (default: the setting's "simple" choice). */
  simple?: boolean;
  /** The extended session running now (from the server's phases); the chip names it instead of "Closed". */
  extended?: { label: string; endsAt: string } | null;
}

export function stateWording(o: WordingInput): StateWording {
  const all = (text: string): StateWording => ({ full: text, short: text, brief: text, word: text });
  if (o.simple ?? getCountdownMode() === "simple") {
    return all(o.phase === "opening" || (o.open && o.phase !== "closing") ? "Open" : "Closed");
  }
  if (o.phase === "closing") return all("Closing");
  if (o.phase === "opening") return all("Opening");
  const at = o.target ? parseInstant(o.target).getTime() : Number.NaN;
  if (o.remaining == null || Number.isNaN(at)) return all(o.state);
  if (o.remaining <= (o.countdownMs ?? countdownWindow())) {
    // State first (owner 2026-12-13): "Opens in" read as open at a glance.
    const text = `${o.open ? "Open" : "Closed"} for ${spanWord(o.remaining)}`;
    return { full: text, short: text, brief: text, word: o.state };
  }
  if (o.extended && !o.open && o.state !== "Holiday") {
    // "After hours until 8 PM": the session running now and when it ends; the word alone when tight.
    const end = parseInstant(o.extended.endsAt).getTime();
    if (!Number.isNaN(end)) {
      const t = anchorTime(end, o.timeZone);
      const text = `${o.extended.label} until ${t}`;
      return { full: text, short: text, brief: `${o.extended.label} · ${t}`, word: o.extended.label };
    }
  }
  const time = anchorTime(at, o.timeZone);
  // A bell within a day (tonight's wait, today's close) reads as a time; a holiday and
  // anything further (a weekend) as the day.
  if (o.open || (o.state !== "Holiday" && o.remaining < DAY)) {
    return { full: `${o.state} until ${time}`, short: `${o.state} until ${time}`, brief: `${o.state} · ${time}`, word: o.state };
  }
  const day = anchorDay(at, o.timeZone);
  return { full: `${o.state} until ${day} ${time}`, short: `${o.state} until ${day}`, brief: `${o.state} · ${day}`, word: o.state };
}
