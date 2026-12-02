/**
 * Fixture mode only: makes "Confirm" and "Didn't happen" (and its Undo) change the frozen recurring
 * answers, so a shot can show the state after the tap (the count drops, the run reads Confirmed or
 * Skipped). Nothing here runs in the real app.
 */
type Json = Record<string, any>; // eslint-disable-line @typescript-eslint/no-explicit-any
type Fixtures = Record<string, any>; // eslint-disable-line @typescript-eslint/no-explicit-any

const copy = <T>(v: T): T => JSON.parse(JSON.stringify(v)) as T;

const itemsOf = (rows: Json[]): number =>
  new Set(rows.map((r) => `${r.plan_id}|${r.due_date ?? r.date}|${r.row_type}`)).size;

/** Groups follow the rows: one line per (plan, kind), its count the distinct due dates left. */
function refreshEstimates(est: Json): void {
  est.count = itemsOf(est.rows);
  est.groups = (est.groups as Json[])
    .map((g) => {
      const rows = (est.rows as Json[]).filter((r) => r.plan_id === g.plan_id && (g.kind === "buy") === (r.row_type === "transaction"));
      return { ...g, count: new Set(rows.map((r) => r.due_date ?? r.date)).size };
    })
    .filter((g) => g.count > 0);
}

function refreshHistory(h: Json): void {
  const runs = new Set((h.rows as Json[]).map((r) => r.due_date ?? r.date));
  const open = new Set((h.rows as Json[]).filter((r) => r.is_estimate).map((r) => r.due_date ?? r.date));
  h.summary = { ...h.summary, runs: runs.size, estimates: open.size, confirmed: runs.size - open.size, skipped: (h.skipped as string[]).length };
}

const undoStash = new Map<string, { est: Json; hist: Json }>();

export function recurringMutation(
  method: string,
  path: string,
  body: unknown,
  data: Fixtures,
  shift: <T>(v: T, sign: 1 | -1) => T,
): Json | undefined {
  const est = data["GET /api/recurring/estimates"];
  const skipUrl = /^\/api\/recurring\/plans\/(\d+)\/skip(?:\/(.+))?$/.exec(path);
  if (method === "POST" && path === "/api/recurring/settle" && est) {
    const asked = ((body as Json | undefined)?.rows ?? []) as Json[];
    let settled = 0;
    for (const a of asked) {
      const row = (est.rows as Json[]).find((r) => r.row_type === a.row_type && r.id === a.id);
      if (!row) continue;
      est.rows = (est.rows as Json[]).filter((r) => r !== row);
      settled += 1;
      for (const [key, h] of Object.entries(data)) {
        if (!/^GET \/api\/recurring\/plans\/\d+\/history$/.test(key)) continue;
        for (const hr of h.rows as Json[]) if (hr.row_type === row.row_type && hr.id === row.id) hr.is_estimate = false;
        refreshHistory(h);
      }
    }
    refreshEstimates(est);
    return { settled, remaining: est.count };
  }
  if (skipUrl && est) {
    const planId = Number(skipUrl[1]);
    const hist = data[`GET /api/recurring/plans/${planId}/history`];
    if (!hist) return undefined;
    if (method === "POST") {
      const due = (body as Json).due_date as string;
      const sameDue = (r: Json) => r.plan_id === planId && shift(r.due_date ?? r.date, 1) === due;
      undoStash.set(`${planId}|${due}`, { est: copy(est), hist: copy(hist) });
      const removed = (est.rows as Json[]).filter(sameDue).length;
      est.rows = (est.rows as Json[]).filter((r) => !sameDue(r));
      hist.rows = (hist.rows as Json[]).filter((r) => shift(r.due_date ?? r.date, 1) !== due);
      (hist.skipped as string[]).unshift(shift(due, -1));
      refreshEstimates(est);
      refreshHistory(hist);
      return { removed };
    }
    if (method === "DELETE") {
      const stash = undoStash.get(`${planId}|${skipUrl[2]}`);
      if (stash) {
        data["GET /api/recurring/estimates"] = stash.est;
        data[`GET /api/recurring/plans/${planId}/history`] = stash.hist;
      }
      return { removed: 0 };
    }
  }
  return undefined;
}
