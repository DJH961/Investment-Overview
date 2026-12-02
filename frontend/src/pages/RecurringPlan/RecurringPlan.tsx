import { ArrowLeftRight, Banknote, ChevronLeft, CircleCheck, CirclePause, CirclePlay, CircleSlash, Clock, ExternalLink, Pencil, Receipt } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { Button } from "../../components/Button";
import { Card } from "../../components/Card";
import { Chip } from "../../components/Chip";
import { type Column, DataTable } from "../../components/DataTable";
import { EmptyState } from "../../components/EmptyState";
import { ErrorState } from "../../components/ErrorState";
import { PageHeader } from "../../components/PageHeader";
import { ReminderCard } from "../../components/ReminderCard";
import { Skeleton } from "../../components/Skeleton";
import { useToast } from "../../components/Toast";
import { formatDate, formatMoney, formatNumber } from "../../lib/format";
import { usePrefs } from "../../lib/prefs";
import { useHoldings } from "../../lib/queries/holdings";
import { usePlanAction, usePlanHistory, type PlanHistory, type PlanHistoryRow, type PlanNextRun } from "../../lib/queries/recurring";
import { ToConfirmChip } from "../CurrencyConversions/AutoBadge";
import { PlanEditSheet } from "../Recurring/PlanEditSheet";
import { cadenceText, formatEtTime, priceBasisText, titleText } from "../Recurring/planFormat";
import { nextRunFigures } from "./nextRun";
import "./RecurringPlan.scss";

const KIND_ICON = { conversion: ArrowLeftRight, deposit: Banknote, buy: Receipt } as const;
const KIND_WORD = { conversion: "Conversion", deposit: "Deposit", buy: "Buy" } as const;
const STATUS = {
  active: { label: "Active", icon: <CircleCheck aria-hidden />, tone: "neutral" as const },
  paused: { label: "Paused", icon: <CirclePause aria-hidden />, tone: "warn" as const },
  ended: { label: "Ended", icon: <CircleSlash aria-hidden />, tone: "neutral" as const },
};

const ccyOf = (c: string | null | undefined): "USD" | "EUR" => (c === "EUR" ? "EUR" : "USD");
const money = (v: string | null, c: string | null | undefined) => (v == null ? "–" : formatMoney(Number(v), ccyOf(c)));

/** Where a run lives in the ledger: a buy or deposit opens its edit form, a conversion its card. */
export function runHref(r: Pick<PlanHistoryRow, "row_type" | "id">): string {
  return r.row_type === "transaction" ? `/transactions?edit=${r.id}` : `/conversions?open=${r.id}#conversion-${r.id}`;
}

function StatusCell({ row }: { row: PlanHistoryRow }) {
  if (!row.is_estimate) {
    return (
      <Chip size="sm" tone="pos" icon={<CircleCheck aria-hidden />}>
        Confirmed
      </Chip>
    );
  }
  return (
    <span className="recurring-plan__status">
      {row.kind === "deposit" ? (
        <Chip size="sm" tone="estimate" icon={<Clock aria-hidden />}>
          Estimate
        </Chip>
      ) : (
        <ToConfirmChip />
      )}
      {row.kind === "buy" && <span className="recurring-plan__basis">Priced {priceBasisText(row.price_time)}</span>}
    </span>
  );
}

function whatText(r: PlanHistoryRow): string {
  if (r.kind === "buy") return `Bought ${r.symbol ?? ""}`.trim();
  if (r.kind === "deposit") return "Deposited";
  return "Converted";
}

function amountText(r: PlanHistoryRow): string {
  if (r.kind === "conversion") return `${money(r.sent, "EUR")} to ${money(r.received, "USD")}`;
  return money(r.total, r.currency);
}

const COLUMNS: Column<PlanHistoryRow>[] = [
  { key: "date", header: "Date", primary: true, sortValue: (r) => r.date, cell: (r) => formatDate(r.date) },
  { key: "what", header: "What", phone: "sub", cell: whatText },
  { key: "amount", header: "Amount", align: "right", phone: "headline", emphasis: true, cell: amountText },
  {
    key: "shares",
    header: "Shares",
    align: "right",
    cell: (r) => (r.quantity == null ? "–" : formatNumber(Number(r.quantity), 4)),
  },
  { key: "price", header: "Price", align: "right", cell: (r) => (r.price == null ? "–" : money(r.price, r.currency)) },
  { key: "status", header: "Status", phone: "inline", cell: (r) => <StatusCell row={r} /> },
  {
    key: "open",
    header: "Entry",
    phone: "inline",
    cell: (r) => (
      <Link className="recurring-plan__open" to={runHref(r)} aria-label={`Open the ${KIND_WORD[r.kind].toLowerCase()} of ${formatDate(r.date)}`}>
        Open <ExternalLink aria-hidden />
      </Link>
    ),
  },
];

function Stat({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="recurring-plan__stat">
      <dt className="recurring-plan__stat-label">{label}</dt>
      <dd className="recurring-plan__stat-value">{children}</dd>
    </div>
  );
}

function SummaryCard({ data }: { data: PlanHistory }) {
  const s = data.summary;
  const kind = data.plan.kind;
  const totalLabel = kind === "buy" ? "Bought so far" : kind === "deposit" ? "Deposited so far" : "Converted so far";
  return (
    <Card title="So far" className="recurring-plan__summary">
      {s.runs === 0 ? (
        <p className="recurring-plan__muted">Nothing has run yet. The first run adds an estimated entry here.</p>
      ) : (
        <dl className="recurring-plan__stats">
          <Stat label="Runs">{s.runs}</Stat>
          <Stat label="Confirmed">{s.confirmed}</Stat>
          <Stat label="Estimates">{s.estimates}</Stat>
          <Stat label={totalLabel}>
            <span className="recurring-plan__money">{money(s.total, s.currency)}</span>
          </Stat>
          {s.received_total != null && (
            <Stat label="Received">
              <span className="recurring-plan__money">{money(s.received_total, "USD")}</span>
            </Stat>
          )}
        </dl>
      )}
    </Card>
  );
}

function NextRunCard({ run, livePrices }: { run: PlanNextRun; livePrices: Map<number, string> }) {
  const fig = nextRunFigures(run, livePrices);
  const ccy = ccyOf(run.currency);
  return (
    <Card
      title="Next run"
      meta={formatDate(run.due_date)}
      className="recurring-plan__next"
      aria-label="Next run"
    >
      <div className="recurring-plan__next-body">
        {run.kind === "buy" && (
          <>
            <ul className="recurring-plan__legs">
              {fig.legs.map((l) => (
                <li key={l.instrumentId} className="recurring-plan__leg">
                  <span className="recurring-plan__leg-name">{l.symbol}</span>
                  <span className="recurring-plan__leg-figs">
                    {l.shares == null ? "no price yet" : `about ${formatNumber(l.shares, 4)} sh`}
                    <span className="recurring-plan__money">{l.cost == null ? "–" : formatMoney(l.cost, ccy)}</span>
                  </span>
                  {l.price != null && (
                    <span className="recurring-plan__leg-price">
                      at {formatMoney(l.price, ccy)} {l.live ? "now" : "(last price)"}
                    </span>
                  )}
                </li>
              ))}
            </ul>
            {fig.legs.length > 1 && fig.cost != null && (
              <p className="recurring-plan__next-total">
                Total <span className="recurring-plan__money">{formatMoney(fig.cost, ccy)}</span>
              </p>
            )}
            <p className="recurring-plan__muted">
              Estimated from today&apos;s price. When it runs it is priced{" "}
              {run.buy_time
                ? `at about ${formatEtTime(run.buy_time)} ET (${run.buy_time_source === "learned" ? "learned from your confirmed buys" : "the time you set"})`
                : "at the close. Set a buy time in Edit, or the app learns it after three confirmed buys"}
              .
            </p>
          </>
        )}
        {run.kind === "deposit" && (
          <p className="recurring-plan__next-line">
            <span className="recurring-plan__money">{money(run.amount, "USD")}</span> goes into the account. No price involved.
          </p>
        )}
        {run.kind === "conversion" && (
          <>
            <p className="recurring-plan__next-line">
              <span className="recurring-plan__money">{money(run.amount, run.currency)}</span>
              {run.est_received != null ? (
                <>
                  {" "}
                  becomes about <span className="recurring-plan__money">{money(run.est_received, "USD")}</span>
                </>
              ) : null}
            </p>
            <p className="recurring-plan__muted">
              {run.est_rate != null ? `At about ${formatNumber(Number(run.est_rate), 4)}: the ECB rate plus your provider's usual difference.` : "No rate yet to estimate with."}
            </p>
          </>
        )}
      </div>
    </Card>
  );
}

/** Manage > Recurring > a plan: every run it made, the next run, and what is waiting to confirm. */
export function RecurringPlan() {
  const { id = "" } = useParams();
  const planId = Number(id);
  const history = usePlanHistory(planId);
  const { currency } = usePrefs();
  const holdings = useHoldings(currency);
  const action = usePlanAction();
  const navigate = useNavigate();
  const { toast } = useToast();
  const [editing, setEditing] = useState(false);

  if (history.isPending) {
    return (
      <div className="recurring-plan" aria-busy="true">
        <Skeleton height="2rem" width="40%" />
        <Skeleton height="14rem" />
      </div>
    );
  }
  if (history.isError || !history.data) {
    return (
      <div className="recurring-plan">
        <Link to="/recurring" className="recurring-plan__back">
          <ChevronLeft aria-hidden size={16} /> Recurring
        </Link>
        <ErrorState title="Could not load this plan" onRetry={() => history.refetch()} />
      </div>
    );
  }
  const data = history.data;
  const plan = data.plan;
  const Icon = KIND_ICON[plan.kind];
  const st = STATUS[plan.status];
  // The live price a tick patched into the holdings the page already holds, else the server's.
  const livePrices = new Map<number, string>();
  for (const h of holdings.data?.holdings ?? []) if (h.price_native) livePrices.set(h.instrument_id, h.price_native);
  const run = (a: "pause" | "resume" | "end", done: string) =>
    action.mutate(
      { id: plan.id, action: a },
      {
        onSuccess: () => toast({ title: done, tone: "success" }),
        onError: (e) => toast({ title: "That did not work", description: e.message, tone: "error" }),
      },
    );

  return (
    <div className="recurring-plan">
      <Link to="/recurring" className="recurring-plan__back">
        <ChevronLeft aria-hidden size={16} /> Recurring
      </Link>
      <PageHeader
        title={titleText(plan)}
        titleOnPhone
        subtitle={
          <span className="recurring-plan__sub">
            <Icon aria-hidden className="recurring-plan__sub-icon" />
            {[cadenceText(plan), plan.account, plan.kind === "buy" ? plan.legs.map((l) => l.symbol).join(", ") : null].filter(Boolean).join(" · ")}
          </span>
        }
        actions={
          <>
            <Chip size="sm" tone={st.tone} icon={st.icon}>
              {st.label}
            </Chip>
            <Button size="sm" variant="secondary" leftIcon={<Pencil aria-hidden />} onClick={() => setEditing(true)}>
              Edit
            </Button>
            {plan.status === "paused" && (
              <Button size="sm" variant="secondary" leftIcon={<CirclePlay aria-hidden />} onClick={() => run("resume", "Plan resumed")}>
                Resume
              </Button>
            )}
            {plan.status === "active" && (
              <Button size="sm" variant="secondary" leftIcon={<CirclePause aria-hidden />} onClick={() => run("pause", "Plan paused")}>
                Pause
              </Button>
            )}
          </>
        }
      />
      <div className="recurring-plan__grid">
        <div className="recurring-plan__confirm">
          <ReminderCard planId={plan.id} />
        </div>
        <Card
          title="Every run"
          meta={`${data.summary.runs} ${data.summary.runs === 1 ? "run" : "runs"}`}
          flush
          className="recurring-plan__history"
        >
          {data.rows.length === 0 ? (
            <EmptyState
              title="No runs yet"
              description={plan.next_due ? `The first run is due ${formatDate(plan.next_due)}. It appears here as an estimate once its price has settled.` : "This plan has not added anything."}
            />
          ) : (
            <DataTable
              caption="Every run of this plan, newest first"
              columns={COLUMNS}
              rows={data.rows}
              rowKey={(r) => `${r.row_type}-${r.id}`}
              onRowClick={(r) => navigate(runHref(r))}
            />
          )}
        </Card>
        <div className="recurring-plan__side">
          {data.next_run ? (
            <NextRunCard run={data.next_run} livePrices={livePrices} />
          ) : (
            <Card title="Next run" className="recurring-plan__next">
              <p className="recurring-plan__muted">{plan.status === "paused" ? "Paused: nothing is scheduled." : "Nothing more is scheduled."}</p>
            </Card>
          )}
          <SummaryCard data={data} />
        </div>
      </div>
      <PlanEditSheet plan={editing ? plan : null} onClose={() => setEditing(false)} />
    </div>
  );
}
