import { CircleCheck, CircleMinus, Play, TriangleAlert } from "lucide-react";
import { Button } from "../../components/Button";
import { Card } from "../../components/Card";
import { ErrorState } from "../../components/ErrorState";
import { Skeleton } from "../../components/Skeleton";
import { useToast } from "../../components/Toast";
import { formatNumber, formatWeekdayTime } from "../../lib/format";
import {
  useExtendedHours,
  useRunExtendedHours,
  type ExtendedCell,
  type ExtendedHours,
  type ExtendedRow,
} from "../../lib/queries/extendedHours";
import { errorMessage } from "../../lib/queries/settings";
import { toNum } from "../../lib/queries/portfolio";

/** Column heading and plain-English name per phase (the regular session is the control). */
const PHASE_LABEL: Record<string, { head: string; plain: string }> = {
  pre: { head: "Pre", plain: "pre-market" },
  regular: { head: "Regular (control)", plain: "the regular session" },
  post: { head: "Post", plain: "after hours" },
  break: { head: "Break", plain: "the 8-9 PM break" },
  overnight: { head: "Overnight", plain: "overnight" },
  weekend: { head: "Weekend", plain: "the weekend" },
};
const label = (phase: string) => PHASE_LABEL[phase] ?? { head: phase, plain: phase };

const SOURCE_LABEL: Record<string, string> = { held: "held", extra: "extra", reference: "reference" };

/** Plain name per price source (7.5.1: the matrix keeps them apart). */
const PROVIDER_LABEL: Record<string, string> = {
  yahoo_bars: "Yahoo bars",
  yahoo_quote: "Yahoo quote",
  tiingo: "Tiingo",
};
const provider = (p: string) => PROVIDER_LABEL[p] ?? p;

/** "Overnight prices for 4 of 8 symbols in the last 8 days (Yahoo bars 0, Yahoo quote 3, Tiingo 3). ..." */
export function summaryLine(d: ExtendedHours): string {
  const probed = d.summary.overnight?.probed ?? 0;
  if (!d.last_run_at) return "No probe run yet.";
  if (probed === 0) return "No symbol to probe yet.";
  const n = (phase: string) => d.summary[phase]?.seen ?? 0;
  const by = d.summary.overnight?.by_provider ?? {};
  const sources = d.providers.map((p) => `${provider(p)} ${by[p] ?? 0}`).join(", ");
  return (
    `Overnight prices for ${n("overnight")} of ${probed} symbols in the last ${d.keep_days} days (${sources}). ` +
    `Pre-market ${n("pre")}, after hours ${n("post")}, the break ${n("break")}.`
  );
}

/** "Tiingo: not asked (no Tiingo token)." from the latest run's status. */
export function tiingoLine(status: string | null | undefined): string {
  if (!status) return "";
  if (status.startsWith("skipped: ")) return `Tiingo: not asked (${status.slice(9)}).`;
  return `Tiingo: ${status}.`;
}

function Cell({ phase, cell, providers }: { phase: string; cell: ExtendedCell; providers: string[] }) {
  const price = toNum(cell.price ?? null);
  const from = providers.filter((p) => cell.providers?.[p]).map(provider);
  return (
    <td className={`extended__cell extended__cell--${cell.seen ? "yes" : "no"}`}>
      <span className="extended__cell-phase">{label(phase).head}</span>
      <span className="extended__cell-state">
        {cell.seen ? <CircleCheck aria-hidden size={14} /> : <CircleMinus aria-hidden size={14} />}
        {cell.seen ? "Yes" : "No"}
      </span>
      {cell.seen && cell.last_time ? (
        <span className="extended__cell-detail">
          {price === null ? "" : `${formatNumber(price, 2)} · `}
          {formatWeekdayTime(cell.last_time)}
        </span>
      ) : null}
      {from.length > 0 ? <span className="extended__cell-source">from {from.join(", ")}</span> : null}
    </td>
  );
}

function Row({ row, phases, providers }: { row: ExtendedRow; phases: string[]; providers: string[] }) {
  return (
    <tr className="extended__row">
      <th className="extended__symbol" scope="row">
        <strong>{row.symbol}</strong>
        <span className="extended__tag">{SOURCE_LABEL[row.source] ?? row.source}</span>
        {row.skipped ? <span className="extended__note">{row.skipped}</span> : null}
        {row.error ? (
          <span className="extended__note extended__note--error">
            <TriangleAlert aria-hidden size={12} /> {row.error}
          </span>
        ) : null}
        {row.daily_after_today ? (
          <span className="extended__note extended__note--error">
            <TriangleAlert aria-hidden size={12} /> daily bar dated after today
          </span>
        ) : null}
      </th>
      {row.skipped
        ? null
        : phases.map((p) => row.cells[p] ? <Cell key={p} phase={p} cell={row.cells[p]} providers={providers} /> : null)}
    </tr>
  );
}

function Body({ d }: { d: ExtendedHours }) {
  if (d.rows.length === 0) {
    return <p className="extended__muted">The first probe run has not finished yet. Press Run now to start one.</p>;
  }
  return (
    <table className="extended__table" aria-label="Extended-hours data by symbol and session phase">
      <thead className="extended__group">
        <tr className="extended__row extended__row--head">
          <th className="extended__symbol" scope="col">
            Symbol
          </th>
          {d.phases.map((p) => (
            <th key={p} className="extended__cell" scope="col">
              {label(p).head}
            </th>
          ))}
        </tr>
      </thead>
      <tbody className="extended__group">
        {d.rows.map((r) => (
          <Row key={r.symbol} row={r} phases={d.phases} providers={d.providers} />
        ))}
      </tbody>
    </table>
  );
}

/** Health tab: what Yahoo actually serves before, after and outside the regular session. */
export function ExtendedHoursCard() {
  const q = useExtendedHours();
  const run = useRunExtendedHours();
  const { toast } = useToast();
  const d = q.data;
  const busy = run.isPending || Boolean(d?.running);
  return (
    <Card
      title="Extended-hours data"
      collapsibleId="diagnostics.extended-hours"
      actions={
        <Button
          variant="secondary"
          leftIcon={<Play aria-hidden />}
          loading={busy}
          onClick={() =>
            run.mutate(undefined, {
              onError: (e) => toast({ title: "Could not start the probe", description: errorMessage(e), tone: "error" }),
            })
          }
        >
          Run now
        </Button>
      }
    >
      {q.isPending ? (
        <Skeleton height="160px" />
      ) : d ? (
        <div className="extended">
          <p className="extended__lead">{summaryLine(d)}</p>
          <p className="extended__muted">
            {d.last_run_at
              ? `Last run ${formatWeekdayTime(d.last_run_at)} (${label(d.last_run_phase ?? "").plain}). `
              : ""}
            Now: {label(d.current_phase).plain}.{" "}
            {d.enabled
              ? `Runs every ${d.interval_minutes} minutes on weekdays and Sunday evening, ` +
                `and reads Yahoo's overnight quote every ${d.overnight_minutes} minutes at night.`
              : "The probe is switched off in Settings."}{" "}
            {tiingoLine(d.tiingo_status)} Diagnostics only: nothing here is used in your figures.
          </p>
          <Body d={d} />
        </div>
      ) : (
        <ErrorState onRetry={() => void q.refetch()} />
      )}
    </Card>
  );
}
