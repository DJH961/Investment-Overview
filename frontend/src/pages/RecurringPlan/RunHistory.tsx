import { Ban, ChevronRight, CircleCheck, CircleOff, Clock, ExternalLink } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate } from "react-router";
import { Button } from "../../components/Button";
import { Chip } from "../../components/Chip";
import { Sheet } from "../../components/Sheet";
import { useSkipWithUndo } from "../../components/SkipRun/useSkipWithUndo";
import { formatDate, formatMoney, formatNumber } from "../../lib/format";
import { useIsPhone } from "../../lib/useMediaQuery";
import type { PlanHistoryRow } from "../../lib/queries/recurring";
import { ToConfirmChip } from "../CurrencyConversions/AutoBadge";
import { priceBasisText } from "../Recurring/planFormat";
import { groupRuns, runHref, type Run } from "./runs";

const ccyOf = (c: string | null | undefined): "USD" | "EUR" => (c === "EUR" ? "EUR" : "USD");
const money = (v: string | number | null, c: string | null | undefined) => (v == null ? "–" : formatMoney(Number(v), ccyOf(c)));

/** "FAKEL 0.7695 sh at $259.90" (long) or "FAKEL 0.77 sh" (short). */
function legText(r: PlanHistoryRow, short: boolean): string {
  if (r.kind === "deposit") return "Deposit";
  if (r.kind === "conversion") return `${money(r.sent, "EUR")} to ${money(r.received, "USD")}`;
  const qty = r.quantity == null ? "–" : formatNumber(Number(r.quantity), short ? 2 : 4);
  return short ? `${r.symbol} ${qty} sh` : `${r.symbol} ${qty} sh at ${money(r.price, r.currency)}`;
}

function runAmount(run: Run): string {
  if (run.skipped) return "–";
  return run.kind === "conversion" ? `${money(run.sent, "EUR")} to ${money(run.received, "USD")}` : money(run.total, run.currency);
}

function RunStatus({ run }: { run: Run }) {
  if (run.skipped) {
    return (
      <Chip size="sm" outline icon={<CircleOff aria-hidden />}>
        Skipped
      </Chip>
    );
  }
  if (!run.estimate) {
    return (
      <Chip size="sm" tone="pos" icon={<CircleCheck aria-hidden />}>
        Confirmed
      </Chip>
    );
  }
  return (
    <span className="recurring-plan__status">
      {run.kind === "deposit" ? (
        <Chip size="sm" tone="estimate" icon={<Clock aria-hidden />}>
          Estimate
        </Chip>
      ) : (
        <ToConfirmChip />
      )}
      {run.kind === "buy" && <span className="recurring-plan__basis">Priced {priceBasisText(run.priceTime)}</span>}
    </span>
  );
}

function OpenLink({ row }: { row: PlanHistoryRow }) {
  return (
    <Link className="recurring-plan__open" to={runHref(row)} aria-label={`Open ${legText(row, true)} of ${formatDate(row.date)}`}>
      <ExternalLink aria-hidden />
    </Link>
  );
}

interface Skipping {
  planId: number;
  skipRun: (planId: number, due: string, onDone?: () => void) => void;
  pending: boolean;
}

/** Only an estimate that a plan wrote can be skipped (a confirmed run is real). */
const skippable = (run: Run) => run.estimate && !run.skipped && run.due !== null;

function DesktopRuns({ runs, skipping }: { runs: Run[]; skipping: Skipping }) {
  return (
    <table className="recurring-plan__table">
      <caption className="recurring-plan__sr">Every run of this plan, newest first</caption>
      <thead>
        <tr>
          <th scope="col">Date</th>
          <th scope="col">What</th>
          <th scope="col" className="recurring-plan__num">
            Amount
          </th>
          <th scope="col">Status</th>
          <th scope="col">
            <span className="recurring-plan__sr">Actions</span>
          </th>
        </tr>
      </thead>
      <tbody>
        {runs.map((run) => (
          <tr key={run.key}>
            <td className="recurring-plan__date">{formatDate(run.date)}</td>
            <td>
              {run.skipped ? (
                <span className="recurring-plan__basis">Didn&apos;t happen</span>
              ) : (
                <ul className="recurring-plan__run-legs">
                  {run.rows.map((r) => (
                    <li key={`${r.row_type}-${r.id}`} className="recurring-plan__run-leg">
                      <span>{legText(r, false)}</span>
                      <OpenLink row={r} />
                    </li>
                  ))}
                </ul>
              )}
            </td>
            <td className="recurring-plan__num recurring-plan__money">{runAmount(run)}</td>
            <td>
              <RunStatus run={run} />
            </td>
            <td className="recurring-plan__num">
              {skippable(run) && (
                <Button size="sm" variant="ghost" leftIcon={<Ban aria-hidden />} loading={skipping.pending} onClick={() => skipping.skipRun(skipping.planId, run.due!)}>
                  Didn&apos;t happen
                </Button>
              )}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function PhoneRuns({ runs, skipping }: { runs: Run[]; skipping: Skipping }) {
  const navigate = useNavigate();
  const [open, setOpen] = useState<Run | null>(null);
  // A confirmed single-leg run goes straight to its entry; an estimate opens the choices (entry, skip).
  const tap = (run: Run) => (!run.estimate && run.rows.length === 1 ? navigate(runHref(run.rows[0]!)) : setOpen(run));
  return (
    <>
      <ul className="recurring-plan__runs" aria-label="Every run of this plan, newest first">
        {runs.map((run) => {
          const body = (
            <>
              <span className="recurring-plan__run-top">
                <span className="recurring-plan__run-date">{formatDate(run.date)}</span>
                <span className="recurring-plan__money">{runAmount(run)}</span>
              </span>
              {run.kind === "buy" && !run.skipped && (
                <span className="recurring-plan__run-legs-short">{run.rows.map((r) => legText(r, true)).join(" · ")}</span>
              )}
              <span className="recurring-plan__run-status">
                <RunStatus run={run} />
                {!run.skipped && <ChevronRight aria-hidden className="recurring-plan__run-chevron" />}
              </span>
            </>
          );
          return (
            <li key={run.key} className="recurring-plan__run">
              {run.skipped ? (
                <div className="recurring-plan__run-btn">{body}</div>
              ) : (
                <button type="button" className="recurring-plan__run-btn" onClick={() => tap(run)} aria-label={`Open the run of ${formatDate(run.date)}`}>
                  {body}
                </button>
              )}
            </li>
          );
        })}
      </ul>
      <Sheet open={open !== null} onOpenChange={(o) => !o && setOpen(null)} title={open ? `Run of ${formatDate(open.date)}` : "Run"}>
        <ul className="recurring-plan__pick">
          {open?.rows.map((r) => (
            <li key={`${r.row_type}-${r.id}`}>
              <Link className="recurring-plan__pick-link" to={runHref(r)}>
                <span>{legText(r, false)}</span>
                <ExternalLink aria-hidden />
              </Link>
            </li>
          ))}
        </ul>
        {open && skippable(open) && (
          <Button
            variant="secondary"
            fullWidth
            leftIcon={<Ban aria-hidden />}
            loading={skipping.pending}
            onClick={() => skipping.skipRun(skipping.planId, open.due!, () => setOpen(null))}
          >
            Didn&apos;t happen
          </Button>
        )}
      </Sheet>
    </>
  );
}

/** The plan's runs, one row per run: a table on desktop, a compact tappable list on phones. */
export function RunHistory({ planId, rows, skipped }: { planId: number; rows: readonly PlanHistoryRow[]; skipped: readonly string[] }) {
  const phone = useIsPhone();
  const { skipRun, pending } = useSkipWithUndo();
  const skipping: Skipping = { planId, skipRun, pending };
  const runs = groupRuns(rows, skipped);
  return phone ? <PhoneRuns runs={runs} skipping={skipping} /> : <DesktopRuns runs={runs} skipping={skipping} />;
}
