import { Ban, Clock, Upload } from "lucide-react";
import type { To } from "react-router";
import { useSettle, type EstimateRow } from "../../lib/queries/recurring";
import { Button, LinkButton } from "../Button";
import { useSkipWithUndo } from "../SkipRun/useSkipWithUndo";
import { useToast } from "../Toast";
import "./EstimateBanner.scss";

export interface EstimateBannerProps {
  /** The plan's label ("Buy plan, every month"): the one line names it. */
  planName?: string | null;
  /** Where the broker's file is imported: shows an import button on the banner. */
  importTo?: To;
  importLabel?: string;
}

/** "Your monthly buy plan" as the banner sentence. */
export function estimatedBy(planName: string | null | undefined): string {
  const m = /^(\w+) plan, every (day|week|month)$/i.exec(planName ?? "");
  if (m) return `Added automatically by your ${{ day: "daily", week: "weekly", month: "monthly" }[m[2]!.toLowerCase() as "day" | "week" | "month"]} ${m[1]!.toLowerCase()} plan: check the figures`;
  return "Added automatically by a recurring plan: check the figures";
}

/**
 * The top of an entry opened for review: one line saying who added it and to check the figures.
 * The decision sits in the form's footer: Skip on the left, Cancel and Confirm on the right.
 */
export function EstimateBanner({ planName, importTo, importLabel = "Import file" }: EstimateBannerProps) {
  return (
    <div className="estimate-banner">
      <Clock aria-hidden />
      <p className="estimate-banner__text">{estimatedBy(planName)}</p>
      {/* Owner 2026-12-02: the real figures are often in the broker's file, one tap away. */}
      {importTo && (
        <LinkButton size="sm" variant="secondary" className="estimate-banner__import" to={importTo} leftIcon={<Upload aria-hidden />}>
          {importLabel}
        </LinkButton>
      )}
    </div>
  );
}

/** "Skip" for an entry under review: removes the plan's run for good (with Undo), then closes the form. */
export function ReviewSkipButton({ planId, dueDate, onDone }: { planId: number | null; dueDate: string | null; onDone: () => void }) {
  const skipper = useSkipWithUndo();
  if (planId == null || !dueDate) return null;
  return (
    <Button
      type="button"
      variant="secondary"
      className="estimate-banner__skip"
      leftIcon={<Ban aria-hidden />}
      loading={skipper.pending}
      onClick={() => skipper.skipRun(planId, dueDate, onDone)}
    >
      Skip
    </Button>
  );
}

/** Confirms an entry as it now stands (call after its edited figures are saved), with one toast. */
export function useConfirmReviewed() {
  const settle = useSettle();
  const { toast } = useToast();
  return {
    pending: settle.isPending,
    confirm: (rowType: EstimateRow["row_type"], id: number, onDone: () => void) =>
      settle.mutate(
        { rows: [{ row_type: rowType, id }] },
        {
          onSuccess: () => {
            toast({ title: "Confirmed", tone: "success" });
            onDone();
          },
          onError: (e) => toast({ title: "Could not confirm", description: e.message, tone: "error" }),
        },
      ),
  };
}
