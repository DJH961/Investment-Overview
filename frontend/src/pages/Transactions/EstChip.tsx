import { Clock, Repeat } from "lucide-react";
import { useState } from "react";
import { Chip } from "../../components/Chip";
import "./EstChip.scss";
import { useEstimates, type EstimateRow } from "../../lib/queries/recurring";

/** "est." tag on an estimated row (icon plus text, never color alone); one tap opens quick-settle. */
export function EstChip({ onOpen }: { onOpen: () => void }) {
  return (
    <button type="button" className="est-chip" aria-label="Estimated row: settle it" onClick={onOpen}>
      <Chip size="sm" tone="accent" outline icon={<Clock aria-hidden />}>
        To review
      </Chip>
    </button>
  );
}

/** The tooltip / detail text of an auto row: which plan added it. */
export const autoTitle = (planName: string | null | undefined) =>
  planName ? `Added by plan ${planName}` : "Added by a recurring plan";

/**
 * The caption of an Auto row: "Added by your monthly deposit plan" from the server's plan label
 * ("Deposit plan, every month"); an odd cadence reads "Added by your deposit plan, every 2 weeks".
 */
export function autoCaption(planName: string | null | undefined): string {
  const m = /^(\w+) plan, every (day|week|month)$/.exec(planName ?? "");
  if (m) return `Added by your ${{ day: "daily", week: "weekly", month: "monthly" }[m[2]]} ${m[1].toLowerCase()} plan`;
  const odd = /^(\w+) plan, (every .+)$/.exec(planName ?? "");
  if (odd) return `Added by your ${odd[1].toLowerCase()} plan, ${odd[2]}`;
  return "Added by a recurring plan";
}

/** "Auto" tag on a row a recurring plan added (estimate or confirmed): a word plus an icon, never color alone. */
export function AutoBadge({ planName }: { planName?: string | null }) {
  return (
    <Chip size="sm" tone="neutral" outline icon={<Repeat aria-hidden />} title={autoTitle(planName)} className="auto-badge">
      Auto
    </Chip>
  );
}

/**
 * The quick-settle queue for a tapped est. row: that row first, then the other drafts of
 * the same plan, so one Save moves on to the next.
 */
export function useEstimateQueue(rowType: EstimateRow["row_type"] = "transaction") {
  const { data } = useEstimates();
  const [queue, setQueue] = useState<readonly EstimateRow[]>([]);
  return {
    queue,
    /** Opens the sheet on that row; false when it is not in the queue (then use the form). */
    open: (id: number): boolean => {
      const rows = (data?.rows ?? []).filter((r) => r.row_type === rowType);
      const tapped = rows.find((r) => r.id === id);
      if (!tapped) return false;
      // The tapped row, then the rest of its due date (a plan's other holdings), then its other dates.
      const rest = rows
        .filter((r) => r.id !== id && r.plan_id === tapped.plan_id)
        .sort((a, b) => Number(b.due_date === tapped.due_date) - Number(a.due_date === tapped.due_date));
      setQueue([tapped, ...rest]);
      return true;
    },
    close: () => setQueue([]),
  };
}
