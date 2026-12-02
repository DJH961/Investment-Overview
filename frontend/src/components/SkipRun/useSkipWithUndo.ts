import { formatDate } from "../../lib/format";
import { useSkipRun } from "../../lib/queries/recurring";
import { useToast } from "../Toast";

/**
 * "Didn't happen": one tap deletes the estimated run for good, then a short toast offers Undo.
 * The one place every "To confirm" entry point (sheet, plan page, opened entries) skips through.
 */
export function useSkipWithUndo() {
  const skip = useSkipRun();
  const { toast } = useToast();
  const undo = (planId: number, due: string) =>
    skip.mutate(
      { planId, due, undo: true },
      {
        onSuccess: () => toast({ title: "Run brought back", tone: "success" }),
        onError: (e) => toast({ title: "Could not undo", description: e.message, tone: "error" }),
      },
    );
  return {
    pending: skip.isPending,
    skipRun: (planId: number, due: string, onDone?: () => void) =>
      skip.mutate(
        { planId, due },
        {
          onSuccess: () => {
            toast({
              title: `Run on ${formatDate(due)} skipped`,
              tone: "success",
              action: { label: "Undo", onClick: () => undo(planId, due) },
            });
            onDone?.();
          },
          onError: (e) => toast({ title: "Could not skip", description: e.message, tone: "error" }),
        },
      ),
  };
}
