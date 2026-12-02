/**
 * Optional-UI switches for the fixture dev server (never in the production build:
 * `install.ts` is imported only behind `VITE_FIXTURES=1`).
 *
 * One convention: `?show=brief,summary` forces items on, `?hide=brief,tour` forces
 * them off, `?clean=1` turns every optional item off first (what the shots tool
 * sends), so a shot never depends on leftover storage or the real clock. Without any
 * of the three the fixture keeps its older defaults (see `DEFAULTS`). The result is
 * remembered for the tab, like the other fixture switches.
 */

export const ITEMS = ["brief", "summary", "tour", "setup", "reminders", "warnings"] as const;
export type Item = (typeof ITEMS)[number];

/** What an item is, for `--help` style messages and the AGENTS.md table. */
export const ITEM_HELP: Record<Item, string> = {
  brief: "Daily Brief card on the Overview",
  summary: "recap / since-you-last-looked card (Overview, Periods)",
  tour: "guided onboarding tour",
  setup: "Setup guide card on the Overview",
  reminders: "'N to review' card (Transactions) and the Overview review strip for estimated recurring rows",
  warnings: "data-quality warning banner (hide only; the fixtures record none)",
};

/** With no switch in the URL: the fixture's historic behavior. */
export const DEFAULTS: Record<Item, boolean> = { brief: true, summary: true, tour: false, setup: true, reminders: true, warnings: true };

const ALIASES: Record<string, Item> = { recap: "summary", since: "summary", onboarding: "setup", review: "reminders", estimates: "reminders", banner: "warnings" };

/** Parse a comma list; unknown names are returned separately so a typo is loud, not silent. */
export function parseList(raw: string | null | undefined): { items: Item[]; unknown: string[] } {
  const items: Item[] = [];
  const unknown: string[] = [];
  for (const part of (raw ?? "").split(",")) {
    const name = part.trim().toLowerCase();
    if (!name) continue;
    if (name === "all") {
      items.push(...ITEMS);
      continue;
    }
    const item = (ITEMS as readonly string[]).includes(name) ? (name as Item) : ALIASES[name];
    if (item) items.push(item);
    else unknown.push(name);
  }
  return { items, unknown };
}

export type Resolved = Record<Item, boolean>;

/**
 * Resolve the switches. `stored` is the tab's remembered answer (used when the URL
 * has no switch at all). Order: clean (all off) then show, then hide (hide wins).
 */
export function resolveSwitches(search: string, stored: Resolved | null): Resolved {
  const q = new URLSearchParams(search);
  const clean = q.get("clean");
  const show = q.get("show");
  const hide = q.get("hide");
  const touched = clean === "1" || clean === "true" || show !== null || hide !== null;
  if (!touched) return stored ?? { ...DEFAULTS };
  const out = { ...(clean === "1" || clean === "true" ? Object.fromEntries(ITEMS.map((i) => [i, false])) : (stored ?? DEFAULTS)) } as Resolved;
  for (const i of parseList(show).items) out[i] = true;
  for (const i of parseList(hide).items) out[i] = false;
  return out;
}

/** Items that are on, in a stable order: what the shots tool prints. */
export const onItems = (r: Resolved): Item[] => ITEMS.filter((i) => r[i]);

const KEY = "iv.fixtures.switches";

export function readStored(storage: Pick<Storage, "getItem">): Resolved | null {
  try {
    const raw = JSON.parse(storage.getItem(KEY) ?? "null") as Partial<Resolved> | null;
    if (!raw) return null;
    return Object.fromEntries(ITEMS.map((i) => [i, raw[i] ?? DEFAULTS[i]])) as Resolved;
  } catch {
    return null;
  }
}

/** Resolve from the page URL and remember it for the tab. */
export function pickSwitches(): Resolved {
  try {
    const res = resolveSwitches(window.location.search, readStored(window.sessionStorage));
    window.sessionStorage.setItem(KEY, JSON.stringify(res));
    return res;
  } catch {
    return resolveSwitches("", null);
  }
}

type Obj = Record<string, unknown>;
const isObj = (v: unknown): v is Obj => !!v && typeof v === "object" && !Array.isArray(v);

/** Make a recorded answer show nothing optional: setup done, nothing to review, no warnings. */
export function applyHidden(path: string, body: unknown, on: Resolved): unknown {
  if (!isObj(body)) return body;
  if (path === "/api/onboarding" && !on.setup) return { ...body, complete: true };
  if (path === "/api/recurring/estimates" && !on.reminders) return { ...body, count: 0, groups: [], rows: [] };
  if (path.startsWith("/api/overview") && !on.warnings) {
    const clear = (o: Obj): Obj => (isObj(o.warnings) ? { ...o, warnings: { ...o.warnings, zero_value: [], bad_history: [], missing_fx: [] } } : o);
    const sides = Object.fromEntries(Object.entries(body).map(([k, v]) => [k, (k === "EUR" || k === "USD") && isObj(v) ? clear(v) : v]));
    return clear(sides);
  }
  return body;
}
