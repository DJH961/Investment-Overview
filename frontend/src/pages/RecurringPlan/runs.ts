import type { PlanHistoryRow } from "../../lib/queries/recurring";

/** One run of a plan: every row written for one due date (a buy plan has a row per holding). */
export interface Run {
  key: string;
  date: string;
  /** The plan's due date (what a skip names); null for none. */
  due: string | null;
  /** The owner marked this run as not happened: no rows, only the record. */
  skipped: boolean;
  kind: PlanHistoryRow["kind"];
  rows: PlanHistoryRow[];
  /** Any row still an estimate: the run shows its least settled state. */
  estimate: boolean;
  currency: string | null;
  /** Sum of the rows' totals (buys, deposits); a conversion shows sent and received instead. */
  total: number | null;
  sent: number | null;
  received: number | null;
  /** How the estimate was priced: HH:MM New York, or null for the close. */
  priceTime: string | null;
}

/** Where a run lives in the ledger: a buy or deposit opens its edit form, a conversion its card. */
export function runHref(r: Pick<PlanHistoryRow, "row_type" | "id">): string {
  return r.row_type === "transaction" ? `/transactions?edit=${r.id}` : `/conversions?open=${r.id}#conversion-${r.id}`;
}

/** Group history rows (newest first) by due date, with the skipped due dates among them. */
export function groupRuns(rows: readonly PlanHistoryRow[], skipped: readonly string[] = []): Run[] {
  const runs = new Map<string, Run>();
  for (const r of rows) {
    const key = `${r.kind}-${r.due_date ?? r.date}`;
    let run = runs.get(key);
    if (!run) {
      run = { key, date: r.date, due: r.due_date, skipped: false, kind: r.kind, rows: [], estimate: false, currency: r.currency, total: null, sent: null, received: null, priceTime: null };
      runs.set(key, run);
    }
    run.rows.push(r);
    if (r.is_estimate) {
      run.estimate = true;
      if (r.kind === "buy" && run.priceTime === null) run.priceTime = r.price_time;
    }
    if (r.total != null) run.total = (run.total ?? 0) + Number(r.total);
    if (r.sent != null) run.sent = (run.sent ?? 0) + Number(r.sent);
    if (r.received != null) run.received = (run.received ?? 0) + Number(r.received);
  }
  const out = [...runs.values()];
  for (const due of skipped) {
    out.push({ key: `skip-${due}`, date: due, due, skipped: true, kind: "buy", rows: [], estimate: false, currency: null, total: null, sent: null, received: null, priceTime: null });
  }
  return out.sort((a, b) => b.date.localeCompare(a.date));
}
