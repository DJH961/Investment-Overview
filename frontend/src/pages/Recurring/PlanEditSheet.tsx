import { Button } from "../../components/Button";
import type { RecurringPlan } from "../../lib/queries/recurring";
import { FormShell } from "./FormShell";
import { PlanForm } from "./PlanForm";

/** The "Edit plan" sheet / dialog, shared by the Recurring list and a plan's own page. */
export function PlanEditSheet({ plan, onClose }: { plan: RecurringPlan | null; onClose: () => void }) {
  return (
    <FormShell
      open={plan !== null}
      onClose={onClose}
      title="Edit plan"
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" form="recurring-plan-form" variant="primary">
            Save plan
          </Button>
        </>
      }
    >
      {plan && (
        <PlanForm
          key={plan.id}
          kind={plan.kind}
          id={plan.id}
          hideActions
          formId="recurring-plan-form"
          learnedBuyTime={plan.learned_buy_time}
          initial={{
            unit: plan.unit,
            every: plan.every,
            anchor: plan.anchor,
            start_date: plan.start_date,
            end_date: plan.end_date,
            account_id: plan.account_id,
            amount: plan.amount,
            legs: plan.legs.map((l) => ({ instrument_id: l.instrument_id, amount: l.amount, shares: l.shares })),
            currency: plan.currency,
            provider: plan.provider,
            expected_fee: plan.expected_fee,
            expected_kept_usd: plan.expected_kept_usd,
            buy_time: plan.buy_time,
          }}
          onSaved={onClose}
        />
      )}
    </FormShell>
  );
}
