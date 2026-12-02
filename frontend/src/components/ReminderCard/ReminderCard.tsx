import { ClipboardCheck, Upload } from "lucide-react";
import { useState } from "react";
import { useEstimates, type EstimateRow } from "../../lib/queries/recurring";
import { Button, LinkButton } from "../Button";
import { SettleSheet } from "../SettleSheet";
import "./ReminderCard.scss";

/**
 * The one entry point for estimated rows from recurring plans ("To confirm"): a line per plan
 * that says what input is needed ("Revolut conversion, 1 Dec: type what you received"), never a
 * line per row, and nothing at all for deposits. One sentence says what to do. Each line opens
 * the quick-settle sheet on that plan's drafts: you always see the numbers before they are
 * confirmed. With `planId` only that plan's lines show (the plan page).
 */
export function ReminderCard({ planId }: { planId?: number }) {
  const { data } = useEstimates();
  const [queue, setQueue] = useState<readonly EstimateRow[]>([]);
  const groups = (data?.groups ?? []).filter((g) => planId === undefined || g.plan_id === planId);
  const count = groups.reduce((sum, g) => sum + g.count, 0);
  if (!data || count === 0) return null;
  const rowsOf = (id: number | null, kind: "buy" | "conversion") =>
    data.rows.filter((r) => r.plan_id === id && (kind === "buy") === (r.row_type === "transaction"));
  return (
    <section className="reminder-card" aria-label="Estimated rows to confirm">
      <h2 className="reminder-card__title">
        <ClipboardCheck aria-hidden /> {count} to confirm
      </h2>
      <p className="reminder-card__hint">
        Your plan added {count === 1 ? "this entry" : "these entries"} with estimated figures. Confirm each with what your broker shows, or import the broker&apos;s file.
      </p>
      <ul className="reminder-card__list">
        {groups.map((g) => {
          const rows = rowsOf(g.plan_id, g.kind);
          return (
            <li key={`${g.plan_id}-${g.kind}`} className="reminder-card__line">
              <span className="reminder-card__message">{g.message}</span>
              <span className="reminder-card__actions">
                {g.input === "import" && (
                  <LinkButton
                    className="reminder-card__btn"
                    size="sm"
                    to="/import"
                    leftIcon={<Upload aria-hidden />}
                    aria-label={`Import file for ${g.message}`}
                  >
                    Import file
                  </LinkButton>
                )}
                <Button className="reminder-card__btn" size="sm" variant="primary" onClick={() => setQueue(rows)}>
                  Confirm
                </Button>
              </span>
            </li>
          );
        })}
      </ul>
      <SettleSheet rows={queue} onClose={() => setQueue([])} />
    </section>
  );
}
