/**
 * Fixture answer for `GET /api/diagnostics/extended-hours` (7.5.0 probe, sources 7.5.1)
 * until the recorder writes it: a realistic mix on the recording day (Tue 30 Jun 2026,
 * shifted to this week by `installFixtures`). Made-up tickers only. Yahoo bars cover pre
 * and after hours, the overnight price comes from Yahoo's quote or Tiingo, nobody got the
 * break or the weekend, one symbol errored, one is a mutual fund.
 */

type Obj = Record<string, unknown>;

const PHASES = ["pre", "regular", "post", "break", "overnight", "weekend"];
const PROVIDERS = ["yahoo_bars", "yahoo_quote", "tiingo"] as const;
type Provider = (typeof PROVIDERS)[number];
const LABEL: Record<Provider, string> = { yahoo_bars: "yahoo bars", yahoo_quote: "yahoo quote", tiingo: "tiingo" };

/** A sighting: time, price, provider. */
type Hit = [string, string, Provider];
type Seen = Partial<Record<string, Hit[]>>;

function row(symbol: string, source: string, seen: Seen, extra: Obj = {}): Obj {
  const cells: Record<string, Obj> = {};
  for (const p of PHASES) {
    const hits = seen[p] ?? [];
    const newest = [...hits].sort((a, b) => b[0].localeCompare(a[0]))[0];
    cells[p] = {
      seen: Boolean(newest),
      last_time: newest ? newest[0] : null,
      price: newest ? newest[1] : null,
      source: newest ? LABEL[newest[2]] : null,
      bars_latest: hits.some((h) => h[2] === "yahoo_bars") ? 12 : 0,
      providers: Object.fromEntries(
        PROVIDERS.map((prov) => {
          const hit = hits.find((h) => h[2] === prov);
          return [prov, hit ? { last_time: hit[0], price: hit[1] } : null];
        }),
      ),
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
    market_state: "POST",
    tiingo: null,
    newest_daily: "2026-06-30",
    daily_after_today: false,
    cells,
    ...extra,
  };
}

const PRE: Hit[] = [["2026-06-30T12:55:00+00:00", "101.05", "yahoo_bars"]];
const REG: Hit[] = [["2026-06-30T19:55:00+00:00", "101.40", "yahoo_bars"]];
const POST: Hit[] = [["2026-06-30T23:55:00+00:00", "101.20", "yahoo_bars"]];
const NIGHT_Q: Hit = ["2026-06-30T05:40:00+00:00", "100.75", "yahoo_quote"];
const NIGHT_T: Hit = ["2026-06-30T05:45:00+00:00", "100.78", "tiingo"];
const POST_T: Hit = ["2026-06-30T20:10:00+00:00", "101.22", "tiingo"];

export function extendedHoursFixture(dataset: string): Obj {
  const base = {
    enabled: true,
    interval_minutes: 15,
    overnight_minutes: 5,
    running: false,
    current_phase: "post",
    phases: PHASES,
    providers: [...PROVIDERS],
    keep_days: 8,
  };
  if (dataset === "empty") {
    return {
      ...base,
      last_run_at: null,
      last_run_phase: null,
      last_run_trigger: null,
      last_run_ms: null,
      tiingo_status: null,
      summary: Object.fromEntries(
        PHASES.map((p) => [p, { seen: 0, probed: 0, by_provider: Object.fromEntries(PROVIDERS.map((x) => [x, 0])) }]),
      ),
      rows: [],
    };
  }
  const tiingo = { price: "101.22", time: POST_T[0], phase: "post", moved: true, new_time: true };
  const rows = [
    row("FAKEA", "held", { pre: PRE, regular: REG, post: [...POST, POST_T], overnight: [NIGHT_Q, NIGHT_T] }, { tiingo }),
    row("FAKEB", "held", { pre: PRE, regular: REG, post: POST, overnight: [NIGHT_Q] }),
    row("FAKEC", "held", { pre: PRE, regular: REG, post: POST }),
    row("FAKED", "held", { pre: PRE, regular: REG }),
    row("FAKEE", "extra", { regular: REG, post: POST }),
    row("FAKEF", "held", {}, { error: "5m bars: RuntimeError", newest_bar: null, fast_price: null }),
    row("FAKEMF", "held", {}, { skipped: "skipped: mutual fund", newest_bar: null, fast_price: null }),
    row("QQQ", "reference", { pre: PRE, regular: REG, post: [...POST, POST_T], overnight: [NIGHT_Q, NIGHT_T] }, { tiingo }),
    row("SPY", "reference", { pre: PRE, regular: REG, post: [...POST, POST_T], overnight: [NIGHT_T] }, { tiingo }),
  ];
  const summary: Record<string, Obj> = {};
  for (const p of PHASES) {
    const probed = rows.filter((r) => r.skipped === null);
    const cell = (r: Obj) => (r.cells as Record<string, Obj>)[p];
    summary[p] = {
      probed: probed.length,
      seen: probed.filter((r) => cell(r).seen as boolean).length,
      by_provider: Object.fromEntries(
        PROVIDERS.map((prov) => [prov, probed.filter((r) => (cell(r).providers as Obj)[prov] !== null).length]),
      ),
    };
  }
  return {
    ...base,
    last_run_at: "2026-06-30T20:15:00+00:00",
    last_run_phase: "post",
    last_run_trigger: "schedule",
    last_run_ms: 9_400,
    tiingo_status: "asked 8 symbols, 3 answered",
    summary,
    rows,
  };
}
