import { Check } from "lucide-react";
import { useSettle, type EstimateRow } from "../../lib/queries/recurring";
import { Button } from "../Button";
import { Dialog } from "../Dialog";
import { useToast } from "../Toast";

export interface ConfirmEstimateTarget {
  rowType: EstimateRow["row_type"];
  id: number;
}

/**
 * Saving an edit of an estimated entry does not confirm it. This follow-up asks once, right after
 * the save: "Confirm with these figures?". One tap confirms the row exactly as it was just saved;
 * "Not yet" leaves it as "To confirm".
 */
export function ConfirmEstimate({ target, onClose }: { target: ConfirmEstimateTarget | null; onClose: () => void }) {
  const settle = useSettle();
  const { toast } = useToast();
  const confirm = () => {
    if (!target) return;
    settle.mutate(
      { rows: [{ row_type: target.rowType, id: target.id }] },
      {
        onSuccess: () => {
          toast({ title: "Confirmed", tone: "success" });
          onClose();
        },
        onError: (e) => toast({ title: "Could not confirm", description: e.message, tone: "error" }),
      },
    );
  };
  return (
    <Dialog
      open={target !== null}
      onOpenChange={(o) => !o && onClose()}
      title="Confirm with these figures?"
      description="You changed an estimated entry. Saving did not confirm it: it still reads To confirm. If these are the figures your broker or provider shows, confirm it now."
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Not yet
          </Button>
          <Button variant="primary" leftIcon={<Check aria-hidden />} loading={settle.isPending} onClick={confirm}>
            Confirm
          </Button>
        </>
      }
    />
  );
}
