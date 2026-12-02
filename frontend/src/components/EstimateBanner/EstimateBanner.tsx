import { Ban, Check, Clock } from "lucide-react";
import { useSettle, type EstimateRow } from "../../lib/queries/recurring";
import { Button } from "../Button";
import { useSkipWithUndo } from "../SkipRun/useSkipWithUndo";
import { useToast } from "../Toast";
import "./EstimateBanner.scss";

export interface EstimateBannerProps {
  rowType: EstimateRow["row_type"];
  id: number;
  planId: number | null;
  dueDate: string | null;
  /** The plan's label ("Buy plan, every month"): the one line names it. */
  planName?: string | null;
  /** Called once the entry was confirmed or skipped (the form behind it closes). */
  onDone: () => void;
}

/** "Added by your monthly buy plan" as "Estimated by your monthly buy plan". */
export function estimatedBy(planName: string | null | undefined): string {
  const m = /^(\w+) plan, every (day|week|month)$/i.exec(planName ?? "");
  if (m) return `Estimated by your ${{ day: "daily", week: "weekly", month: "monthly" }[m[2]!.toLowerCase() as "day" | "week" | "month"]} ${m[1]!.toLowerCase()} plan`;
  return "Estimated by a recurring plan";
}

/**
 * The top of an opened estimate: one line saying it is an estimate and who made it, then the two
 * things to do with it, side by side: confirm it as it stands, or say the run did not happen.
 */
export function EstimateBanner({ rowType, id, planId, dueDate, planName, onDone }: EstimateBannerProps) {
  const settle = useSettle();
  const skipper = useSkipWithUndo();
  const { toast } = useToast();
  const confirm = () =>
    settle.mutate(
      { rows: [{ row_type: rowType, id }] },
      {
        onSuccess: () => {
          toast({ title: "Confirmed", tone: "success" });
          onDone();
        },
        onError: (e) => toast({ title: "Could not confirm", description: e.message, tone: "error" }),
      },
    );
  return (
    <div className="estimate-banner">
      <p className="estimate-banner__text">
        <Clock aria-hidden /> {estimatedBy(planName)}
      </p>
      <div className="estimate-banner__actions">
        <Button size="sm" variant="primary" leftIcon={<Check aria-hidden />} loading={settle.isPending} onClick={confirm}>
          Confirm
        </Button>
        {planId != null && dueDate && (
          <Button size="sm" variant="secondary" leftIcon={<Ban aria-hidden />} loading={skipper.pending} onClick={() => skipper.skipRun(planId, dueDate, onDone)}>
            Didn&apos;t happen
          </Button>
        )}
      </div>
    </div>
  );
}
