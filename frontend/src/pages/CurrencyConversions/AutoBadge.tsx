import { RefreshCw } from "lucide-react";
import { Chip } from "../../components/Chip";

/** What the details say about an auto-added row: which plan added it. */
export function autoNote(planName: string | null | undefined): string {
  return planName ? `Added by plan: ${planName}` : "Added by a recurring plan";
}

/**
 * "Auto" tag on a row a recurring plan added (7.4.1). A word and an icon, never color alone,
 * and a quiet outline so it never reads as the "est." (to confirm) chip. The plan's name is
 * the hover text and the details line (`autoNote`).
 */
export function AutoBadge({ isAuto, planName }: { isAuto?: boolean | null; planName?: string | null }) {
  if (!isAuto) return null;
  return (
    <Chip size="sm" outline icon={<RefreshCw aria-hidden />} title={autoNote(planName)}>
      Auto
    </Chip>
  );
}
