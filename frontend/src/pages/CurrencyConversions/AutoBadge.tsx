import { Clock, Repeat } from "lucide-react";
import { Chip } from "../../components/Chip";
import "../Transactions/EstChip.scss";

/** What the details say about an auto-added row: which plan added it. */
export function autoNote(planName: string | null | undefined): string {
  return planName ? `Added by plan: ${planName}` : "Added by a recurring plan";
}

const ADJECTIVE: Record<string, string> = { day: "daily", week: "weekly", month: "monthly" };

/**
 * "Added by your monthly deposit plan": the server's plan label ("Deposit plan, every month")
 * put into a sentence. A cadence like "every 2 weeks" has no adjective and stays as it is.
 */
export function autoCaption(planName: string | null | undefined): string {
  const m = /^(\w+) plan, every (day|week|month)$/i.exec(planName ?? "");
  if (m) return `Added by your ${ADJECTIVE[m[2]!.toLowerCase()]} ${m[1]!.toLowerCase()} plan`;
  if (planName) return `Added by your ${planName.charAt(0).toLowerCase()}${planName.slice(1)}`;
  return "Added by a recurring plan";
}

/**
 * "Auto" tag on a row a recurring plan added (7.4.1). A word and an icon, never color alone, and a
 * quiet outline so it never reads as the "To confirm" chip. The plan is the hover text.
 */
export function AutoBadge({ isAuto, planName }: { isAuto?: boolean | null; planName?: string | null }) {
  if (!isAuto) return null;
  return (
    <Chip size="sm" outline icon={<Repeat aria-hidden />} title={autoNote(planName)}>
      Auto
    </Chip>
  );
}

/** The estimate tag: the figures are the plan's, not yet yours. With `onOpen` one tap opens quick-settle. */
export function ToConfirmChip({ onOpen }: { onOpen?: () => void }) {
  const chip = (
    <Chip size="sm" tone="estimate" icon={<Clock aria-hidden />}>
      To confirm
    </Chip>
  );
  if (!onOpen) return chip;
  return (
    <button type="button" className="est-chip" aria-label="To confirm: settle it" onClick={onOpen}>
      {chip}
    </button>
  );
}
