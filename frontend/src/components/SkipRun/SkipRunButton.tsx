import { Ban } from "lucide-react";
import { Button } from "../Button";
import { useSkipWithUndo } from "./useSkipWithUndo";

/** "Didn't happen" for an estimated plan run in an opened row: skips it for good, with Undo. */
export function SkipRunButton({ planId, due }: { planId: number; due: string }) {
  const skipper = useSkipWithUndo();
  return (
    <Button size="sm" variant="secondary" leftIcon={<Ban aria-hidden />} loading={skipper.pending} onClick={() => skipper.skipRun(planId, due)}>
      Didn&apos;t happen
    </Button>
  );
}
