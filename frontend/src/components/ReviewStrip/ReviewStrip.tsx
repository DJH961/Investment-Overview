import { ClipboardCheck, Upload } from "lucide-react";
import { useState } from "react";
import { useEstimates, type EstimateRow } from "../../lib/queries/recurring";
import { Button, LinkButton } from "../Button";
import { SettleSheet } from "../SettleSheet";
import "./ReviewStrip.scss";

/**
 * Overview (owner 2026-12-02): one quiet line when plans have added rows still to review, with
 * one Review button that opens the quick-settle sheet on all of them. It sits above the Daily
 * Brief, which is usually showing too (both mean "you were away"), so it stays a slim line, not a
 * card. Nothing shows when there is nothing to review.
 */
export function ReviewStrip() {
  const { data } = useEstimates();
  const [queue, setQueue] = useState<readonly EstimateRow[]>([]);
  // Entries, as the sheet walks them ("1 of 5"); the plan's runs would say fewer.
  const count = data?.rows.length ?? 0;
  if (!data || count === 0) return null;
  return (
    <section className="review-strip" aria-label="Entries to review">
      <ClipboardCheck aria-hidden className="review-strip__icon" />
      <p className="review-strip__text">
        <span className="review-strip__count">
          {count} <span className="review-strip__long">{count === 1 ? "entry " : "entries "}</span>to review
        </span>
        <span className="review-strip__hint"> · Your plans added {count === 1 ? "it" : "them"} with estimated figures</span>
      </p>
      {/* Owner 2026-12-02: the broker's file is the other way to settle them. */}
      <LinkButton size="sm" variant="secondary" className="review-strip__btn" to="/import" leftIcon={<Upload aria-hidden />}>
        Import
      </LinkButton>
      <Button size="sm" variant="secondary" className="review-strip__btn" onClick={() => setQueue(data.rows)}>
        Review
      </Button>
      <SettleSheet rows={queue} onClose={() => setQueue([])} />
    </section>
  );
}
