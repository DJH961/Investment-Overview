import { formatTime, parseInstant } from "../../lib/format";
import { getSessionsMode } from "../../lib/countdownPref";

/** One thin labeled stretch under the clock's track: a session phase between the last close and the next open. */
export interface SessionBand {
  phase: string;
  /** Where it starts / how wide it is, in percent of the whole stretch. */
  left: number;
  width: number;
  /** The words for it (also its tooltip); null for a gap nobody trades in (the break) or a plain closed stretch. */
  label: string | null;
  /** The label fits inside the band; otherwise only the tooltip says it. */
  showLabel: boolean;
  /** The current phase. */
  now: boolean;
}

const LABELS: Record<string, string | null> = {
  pre: "Pre-market",
  post: "After hours",
  overnight: "Overnight",
  weekend: "Weekend",
  holiday: "Holiday",
  break: null,
  closed: null,
};

/** The phases that mean extended trading exists; without any of them there is nothing to explain. */
const EXTENDED = new Set(["pre", "post", "overnight", "break"]);

/** Under this share of the stretch (the band plus the unlabeled gap after it) the label would not fit; the tooltip carries it. */
const MIN_LABEL_SHARE = 22;

type Span = { phase: string; starts_at: string; ends_at: string };

/**
 * The server's phases between the last close and the next open as bars. Empty when no
 * extended phase is in them (before the night sessions existed, or while the regular
 * session is open): the track then says what it always did.
 */
export function sessionBands(spans: readonly Span[] | null | undefined, nowMs: number): SessionBand[] {
  // "Market sessions: Open and closed": no extended bands at all.
  if (getSessionsMode() === "regular") return [];
  if (!spans || spans.length === 0 || !spans.some((s) => EXTENDED.has(s.phase))) return [];
  const from = parseInstant(spans[0].starts_at).getTime();
  const to = parseInstant(spans[spans.length - 1].ends_at).getTime();
  const total = to - from;
  if (!(total > 0)) return [];
  return spans.map((s, i) => {
    const a = parseInstant(s.starts_at).getTime();
    const b = parseInstant(s.ends_at).getTime();
    const left = ((a - from) / total) * 100;
    const width = ((b - a) / total) * 100;
    const label = LABELS[s.phase] ?? null;
    // The label may run on over the unlabeled gaps that follow (the 20:00-21:00 break).
    let room = width;
    for (let j = i + 1; j < spans.length && (LABELS[spans[j].phase] ?? null) === null; j += 1) {
      room += ((parseInstant(spans[j].ends_at).getTime() - parseInstant(spans[j].starts_at).getTime()) / total) * 100;
    }
    return { phase: s.phase, left, width, label, showLabel: label !== null && room >= MIN_LABEL_SHARE, now: nowMs >= a && nowMs < b };
  });
}

/** The extended session running now ("After hours" until its end), or null (regular hours, the break, weekend, holiday). */
export interface ExtendedNow {
  label: string;
  /** When it ends (ISO, the server's instant). */
  endsAt: string;
}

const NAMED_EXTENDED = new Set(["pre", "post", "overnight"]);

export function extendedNow(spans: readonly Span[] | null | undefined, nowMs: number): ExtendedNow | null {
  // "Market sessions: Open and closed": outside regular hours is plain Closed.
  if (getSessionsMode() === "regular") return null;
  for (const s of spans ?? []) {
    if (!NAMED_EXTENDED.has(s.phase)) continue;
    if (nowMs >= parseInstant(s.starts_at).getTime() && nowMs < parseInstant(s.ends_at).getTime()) {
      return { label: LABELS[s.phase] as string, endsAt: s.ends_at };
    }
  }
  return null;
}

/** "10:00 PM": when the official close struck, in the same zone as every other time on screen. */
export function closeHourLabel(lastCloseAt: string | null | undefined, timeZone?: string): string | null {
  if (!lastCloseAt) return null;
  const at = parseInstant(lastCloseAt).getTime();
  if (Number.isNaN(at)) return null;
  return formatTime(new Date(at), timeZone);
}

/** The note under the bands, one short line (owner 2026-12-02): money stays on the official close. */
export const bandsCaption = (close: string | null): string =>
  `Values use the ${close ?? "official"} close`;
