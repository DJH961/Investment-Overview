import { ArrowLeftRight, Banknote, ChevronRight, CirclePause, CirclePlay, CircleCheck, CircleSlash, Clock, Pencil, Plus, Receipt, Sparkles, Trash2 } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";
import { Button } from "../../components/Button";
import { Card } from "../../components/Card";
import { Chip } from "../../components/Chip";
import { Dialog } from "../../components/Dialog";
import { EmptyState } from "../../components/EmptyState";
import { ErrorState } from "../../components/ErrorState";
import { PageHeader } from "../../components/PageHeader";
import { ReminderCard } from "../../components/ReminderCard";
import { Skeleton } from "../../components/Skeleton";
import { useToast } from "../../components/Toast";
import { formatDate } from "../../lib/format";
import { useEstimates, usePlanAction, usePlans, type RecurringPlan } from "../../lib/queries/recurring";
import { KIND_LABEL, PlanForm } from "./PlanForm";
import { cadenceText, titleText } from "./planFormat";
import { FormShell } from "./FormShell";
import { PlanEditSheet } from "./PlanEditSheet";
import { SetupFlow } from "./SetupFlow";
import "./Recurring.scss";

const KIND_ICON = { conversion: ArrowLeftRight, deposit: Banknote, buy: Receipt } as const;

const STATUS = {
  active: { label: "Active", icon: <CircleCheck aria-hidden />, tone: "neutral" as const },
  paused: { label: "Paused", icon: <CirclePause aria-hidden />, tone: "warn" as const },
  ended: { label: "Ended", icon: <CircleSlash aria-hidden />, tone: "neutral" as const },
};

/** Manage > Recurring: the plans that write estimated rows, plus the one quiet reminder. */
export function Recurring() {
  const plans = usePlans();
  const estimates = useEstimates();
  /** Items waiting for this plan (the same count the "To confirm" card lists). */
  const toConfirm = (planId: number) =>
    (estimates.data?.groups ?? []).filter((g) => g.plan_id === planId).reduce((n, g) => n + g.count, 0);
  const action = usePlanAction();
  const { toast } = useToast();
  const [editing, setEditing] = useState<RecurringPlan | null>(null);
  const [adding, setAdding] = useState<RecurringPlan["kind"] | null>(null);
  const [setup, setSetup] = useState(false);
  const [deleting, setDeleting] = useState<RecurringPlan | null>(null);

  const run = (id: number, a: "pause" | "resume" | "end" | "delete", done?: string) =>
    action.mutate(
      { id, action: a },
      {
        onSuccess: () => done && toast({ title: done, tone: "success" }),
        onError: (e) => toast({ title: "That did not work", description: e.message, tone: "error" }),
      },
    );

  let body;
  if (plans.isPending) body = <Skeleton height="8rem" />;
  else if (plans.isError) body = <ErrorState title="Could not load the plans" onRetry={() => plans.refetch()} />;
  else if (plans.data.length === 0)
    body = (
      <EmptyState
        title="No recurring plans yet"
        description="Set up your routine once and the app adds each conversion, deposit and buy for you, flagged est. until you settle it."
        action={
          <Button variant="primary" leftIcon={<Sparkles aria-hidden />} onClick={() => setSetup(true)}>
            Set up your routine
          </Button>
        }
      />
    );
  else
    body = (
      <ul className="recurring-page__list">
        {plans.data.map((p) => {
          const Icon = KIND_ICON[p.kind];
          const st = STATUS[p.status];
          return (
            <li key={p.id} className="recurring-page__plan">
              <div className="recurring-page__plan-main">
                <span className="recurring-page__plan-icon">
                  <Icon aria-hidden />
                </span>
                <div className="recurring-page__plan-text">
                  <Link className="recurring-page__plan-title" to={`/recurring/${p.id}`} aria-label={`Open plan: ${titleText(p)}`}>
                    {titleText(p)}
                    <ChevronRight aria-hidden className="recurring-page__plan-chevron" />
                  </Link>
                  <span className="recurring-page__plan-sub">
                    {[
                      cadenceText(p),
                      p.next_due ? `Next ${formatDate(p.next_due)}` : null,
                      p.end_date ? `until ${formatDate(p.end_date)}` : null,
                    ]
                      .filter(Boolean)
                      .join(" · ")}
                  </span>
                  {p.account && (
                    <span className="recurring-page__plan-account" data-truncate-ok title={p.account}>
                      {p.account}
                    </span>
                  )}
                  {p.kind === "buy" && p.legs.length > 0 && (
                    <span className="recurring-page__plan-account" data-truncate-ok title={p.legs.map((l) => l.symbol).join(", ")}>
                      Holdings: {p.legs.map((l) => l.symbol).join(", ")}
                    </span>
                  )}
                  {p.kind === "buy" && p.legs.length === 0 && (
                    <span className="recurring-page__plan-empty">No holdings chosen, so this plan buys nothing. Edit it to add some.</span>
                  )}
                  {p.note && <span className="recurring-page__plan-note">{p.note}</span>}
                </div>
                <span className="recurring-page__plan-chips">
                  {toConfirm(p.id) > 0 && (
                    <Link to={`/recurring/${p.id}`} className="recurring-page__plan-confirm" aria-label={`${toConfirm(p.id)} to confirm for this plan`}>
                      <Chip size="sm" tone="estimate" icon={<Clock aria-hidden />}>
                        {toConfirm(p.id)} to confirm
                      </Chip>
                    </Link>
                  )}
                  <Chip className="recurring-page__plan-status" size="sm" tone={st.tone} icon={st.icon}>
                    {st.label}
                  </Chip>
                </span>
              </div>
              <div className="recurring-page__plan-actions">
                <Button size="sm" variant="ghost" leftIcon={<Pencil aria-hidden />} onClick={() => setEditing(p)}>
                  Edit
                </Button>
                {p.status === "paused" ? (
                  <Button size="sm" variant="ghost" leftIcon={<CirclePlay aria-hidden />} onClick={() => run(p.id, "resume", "Plan resumed")}>
                    Resume
                  </Button>
                ) : (
                  p.status === "active" && (
                    <Button size="sm" variant="ghost" leftIcon={<CirclePause aria-hidden />} onClick={() => run(p.id, "pause", "Plan paused")}>
                      Pause
                    </Button>
                  )
                )}
                {p.status !== "ended" && (
                  <Button size="sm" variant="ghost" leftIcon={<CircleSlash aria-hidden />} onClick={() => run(p.id, "end", "Plan ended")}>
                    End
                  </Button>
                )}
                <Button size="sm" variant="ghost" leftIcon={<Trash2 aria-hidden />} onClick={() => setDeleting(p)}>
                  Delete
                </Button>
              </div>
            </li>
          );
        })}
      </ul>
    );

  return (
    <div className="recurring-page">
      <PageHeader
        title="Recurring"
        subtitle="Plans for conversions, deposits and buys. Each due date adds an est. row once its price has settled."
        actions={
          <>
            <Button variant="secondary" leftIcon={<Sparkles aria-hidden />} onClick={() => setSetup(true)}>
              Set up your routine
            </Button>
            <Button variant="primary" leftIcon={<Plus aria-hidden />} onClick={() => setAdding("buy")}>
              Add plan
            </Button>
          </>
        }
      />
      <ReminderCard />
      <Card flush>{body}</Card>

      <SetupFlow open={setup} onClose={() => setSetup(false)} />
      <FormShell
        open={adding !== null}
        onClose={() => setAdding(null)}
        title="Add a plan"
        footer={
          <>
            <Button variant="ghost" onClick={() => setAdding(null)}>
              Cancel
            </Button>
            <Button type="submit" form="recurring-plan-form" variant="primary">
              Add plan
            </Button>
          </>
        }
      >
        {adding && (
          <>
            <fieldset className="recurring-page__kinds" aria-label="Kind of plan">
              {(["buy", "deposit", "conversion"] as const).map((k) => (
                <Button key={k} size="sm" variant={adding === k ? "primary" : "secondary"} aria-pressed={adding === k} onClick={() => setAdding(k)}>
                  {k === "buy" ? "Buy" : k === "deposit" ? "Deposit" : "Conversion"}
                </Button>
              ))}
            </fieldset>
            <PlanForm key={adding} kind={adding} hideKind hideActions formId="recurring-plan-form" onSaved={() => setAdding(null)} />

          </>
        )}
      </FormShell>
      <PlanEditSheet plan={editing} onClose={() => setEditing(null)} />
      <Dialog
        open={deleting !== null}
        onOpenChange={(o) => !o && setDeleting(null)}
        title="Delete this plan?"
        description={`The rows it already added (${deleting ? KIND_LABEL[deleting.kind] : ""}) stay in your ledger.`}
        footer={
          <>
            <Button variant="ghost" onClick={() => setDeleting(null)}>
              Keep it
            </Button>
            <Button
              variant="danger"
              onClick={() => {
                if (deleting) run(deleting.id, "delete", "Plan deleted");
                setDeleting(null);
              }}
            >
              Delete plan
            </Button>
          </>
        }
      />
    </div>
  );
}
