/**
 * Fixture answer for `GET /api/diagnostics/extended-hours` (7.5.0 probe) until the recorder
 * writes it: a realistic mix on the recording day (Tue 30 Jun 2026, shifted to this week by
 * `installFixtures`). Made-up tickers only. Some symbols got overnight data, most got pre and
 * after-hours data, nobody got the break or the weekend, one errored, one is a mutual fund.
 */

type Obj = Record<string, unknown>;

const PHASES = ["pre", "regular", "post", "break", "overnight", "weekend"];

type Seen = Partial<Record<string, [string, string, "bar" | "quote"]>>;

function row(symbol: string, source: string, seen: Seen, extra: Obj = {}): Obj {
  const cells: Record<string, Obj> = {};
  for (const p of PHASES) {
    const hit = seen[p];
    cells[p] = {
      seen: Boolean(hit),
      last_time: hit ? hit[0] : null,
      price: hit ? hit[1] : null,
      source: hit ? hit[2] : null,
      bars_latest: hit ? 12 : 0,
    };
  }
  return {
    symbol,
    source,
    skipped: null,
    error: null,
    newest_bar: { time: "2026-06-30T19:55:00+00:00", phase: "post", close: "101.20" },
    fast_price: "101.20",
    info: { marketState: "POST" },
    newest_daily: "2026-06-30",
    daily_after_today: false,
    cells,
    ...extra,
  };
}

const PRE: [string, string, "bar"] = ["2026-06-30T12:55:00+00:00", "101.05", "bar"];
const REG: [string, string, "bar"] = ["2026-06-30T19:55:00+00:00", "101.40", "bar"];
const POST: [string, string, "bar"] = ["2026-06-30T23:55:00+00:00", "101.20", "bar"];
const NIGHT: [string, string, "bar"] = ["2026-06-30T05:55:00+00:00", "100.80", "bar"];
const NIGHT_Q: [string, string, "quote"] = ["2026-06-30T05:40:00+00:00", "100.75", "quote"];

export function extendedHoursFixture(dataset: string): Obj {
  const base = {
    enabled: true,
    interval_minutes: 15,
    running: false,
    current_phase: "post",
    phases: PHASES,
    keep_days: 8,
  };
  if (dataset === "empty") {
    return {
      ...base,
      last_run_at: null,
      last_run_phase: null,
      last_run_trigger: null,
      last_run_ms: null,
      summary: Object.fromEntries(PHASES.map((p) => [p, { seen: 0, probed: 0 }])),
      rows: [],
    };
  }
  const rows = [
    row("FAKEA", "held", { pre: PRE, regular: REG, post: POST, overnight: NIGHT }),
    row("FAKEB", "held", { pre: PRE, regular: REG, post: POST, overnight: NIGHT_Q }),
    row("FAKEC", "held", { pre: PRE, regular: REG, post: POST }),
    row("FAKED", "held", { pre: PRE, regular: REG }),
    row("FAKEE", "extra", { regular: REG, post: POST }),
    row("FAKEF", "held", {}, { error: "5m bars: RuntimeError", newest_bar: null, fast_price: null }),
    row("FAKEMF", "held", {}, { skipped: "skipped: mutual fund", newest_bar: null, fast_price: null }),
    row("QQQ", "reference", { pre: PRE, regular: REG, post: POST, overnight: NIGHT }),
    row("SPY", "reference", { pre: PRE, regular: REG, post: POST, overnight: NIGHT }),
  ];
  const summary: Record<string, { seen: number; probed: number }> = {};
  for (const p of PHASES) {
    const probed = rows.filter((r) => r.skipped === null);
    summary[p] = {
      probed: probed.length,
      seen: probed.filter((r) => ((r.cells as Record<string, Obj>)[p].seen as boolean)).length,
    };
  }
  return {
    ...base,
    last_run_at: "2026-06-30T20:15:00+00:00",
    last_run_phase: "post",
    last_run_trigger: "schedule",
    last_run_ms: 9_400,
    summary,
    rows,
  };
}
