import { Check, Pencil, Route } from "lucide-react";
import { type ReactNode, useState } from "react";
import { Link } from "react-router";
import { Button } from "../../components/Button";
import { CashOutCard } from "../../components/CashOutCard";
import { Money } from "../../components/Money";
import { TrailPanel } from "../../components/MoneyTrail";
import type { CashOutOut } from "../../lib/journey-types";
import { formatNumber, getFormatPrefs } from "../../lib/format";
import type { FxConversion } from "../../lib/queries/manage";
import { autoCaption } from "./AutoBadge";
import { directionOf } from "./directionOf";
import { offPctText } from "./matching";
import {
  Receipt,
  ReceiptActions,
  ReceiptCaption,
  ReceiptFact,
  type ReceiptLayout,
  ReceiptLine,
  ReceiptLines,
  ReceiptPanel,
  ReceiptRule,
} from "./Receipt";

/** "Fri 27 Nov": the ECB fixing's day. */
function weekdayDay(iso: string): string {
  return new Intl.DateTimeFormat(getFormatPrefs().locale, {
    weekday: "short",
    day: "numeric",
    month: "short",
    timeZone: "UTC",
  }).format(new Date(`${iso}T00:00:00Z`));
}

/** "Your monthly conversion plan": who added an auto row, as a fact's value. */
function addedBy(planName: string | null | undefined): string {
  const words = autoCaption(planName).replace(/^Added by /, "");
  return words.charAt(0).toUpperCase() + words.slice(1);
}

/** "20 Oct": a deposit's short day. */
function shortDay(iso: string): string {
  return new Intl.DateTimeFormat(getFormatPrefs().locale, { day: "numeric", month: "short", timeZone: "UTC" }).format(
    new Date(`${iso}T00:00:00Z`),
  );
}

/** Where a conversion's dollars went, or (a conversion back) what it brought back. */
export function ConversionTrail({ c, cashOut }: { c: FxConversion; cashOut?: CashOutOut | null }) {
  if (directionOf(c) !== "to_eur") return <TrailPanel kind="conversion" id={c.id} label="Where these dollars went" />;
  return cashOut ? (
    <CashOutCard out={cashOut} />
  ) : (
    <ReceiptCaption>The result shows once the server has matched these dollars.</ReceiptCaption>
  );
}

/**
 * The opened conversion. Phone (owner-approved receipt): one column, the fees, the rates with the
 * ECB rate as their last line in muted italics (owner 2026-12-02: no box), then the cost and what
 * it paid for, and one row of buttons. Panel (desktop, like the Holdings peek): the rates as a
 * small scale with the ECB on it | cost, fees and use as label-over-value facts | the buttons
 * stacked on the right.
 */
export function ConversionReceipt({
  c,
  onEdit,
  cashOut,
  initialTrail = false,
  extra,
  layout = "phone",
}: {
  c: FxConversion;
  onEdit?: () => void;
  cashOut?: CashOutOut | null;
  initialTrail?: boolean;
  /** More buttons for the row (the actions menu). */
  extra?: ReactNode;
  layout?: ReceiptLayout;
}) {
  const [trail, setTrail] = useState(initialTrail);
  const back = directionOf(c) === "to_eur";
  const fees = c.fees_eur && Number(c.fees_eur) > 0 ? Number(c.fees_eur) : 0;
  const feesUsd = c.fee_ccy === "USD" && c.fees_usd ? Number(c.fees_usd) : 0;
  const cost = c.cost_eur === null || c.cost_eur === undefined ? null : -Number(c.cost_eur);
  const kept = Number(c.kept_usd);
  const rate = Number(c.rate);
  const allIn = Number(c.all_in_rate) !== rate ? Number(c.all_in_rate) : null;
  const ecbDay = c.ecb_rate ? weekdayDay(c.ecb_rate_date ?? c.date) : null;
  const ecbLabel = ecbDay ? `ECB rate, ${ecbDay}` : "ECB rate";
  const caption = [c.is_auto ? `${autoCaption(c.plan_name)}.` : null, c.is_estimate ? "Check the figures." : null]
    .filter(Boolean)
    .join(" ");
  const note = c.note && !(c.is_estimate && c.note.startsWith("est.")) ? c.note : null;

  const feesNode = fees > 0 ? <Money amount={fees} currency="EUR" /> : <Money amount={feesUsd} currency="USD" />;
  const costNode =
    cost === null ? (
      "–"
    ) : (
      <>
        <Money amount={cost} currency="EUR" signed />
        {c.off_pct !== null && c.off_pct !== undefined && ` (${offPctText(c.off_pct).replace(/^[-+−]/, "")})`}
      </>
    );
  const costTone = cost !== null && cost < 0 ? "neg" : undefined;
  const usedLabel = back ? "Dollars from" : "Used for";
  const usedTone = c.used_by.length === 0 || back ? "muted" : undefined;
  const usedNode = back ? (
    "USD account"
  ) : c.used_by.length === 0 ? (
    "Not used yet"
  ) : (
    <>
      {c.used_by.slice(0, 3).map((u, i) => (
        <span key={`${u.deposit_id}-${u.pinned}`}>
          {i > 0 && ", "}
          <Link to={{ hash: `#deposit-${u.deposit_id}` }}>{shortDay(u.date)}</Link>
        </span>
      ))}
      {c.used_by.length > 3 && ` and ${c.used_by.length - 3} more`}
    </>
  );
  const buttons = (
    <>
      {/* One action in one spot: an estimate opens the form whose banner offers Confirm / Skip. */}
      {onEdit && (
        <Button size="sm" variant="secondary" leftIcon={c.is_estimate ? <Check aria-hidden /> : <Pencil aria-hidden />} onClick={onEdit}>
          {c.is_estimate ? "Review" : "Edit"}
        </Button>
      )}
      <Button size="sm" variant="secondary" leftIcon={<Route aria-hidden />} aria-expanded={trail} onClick={() => setTrail((t) => !t)}>
        {back ? "Result" : "Trail"}
      </Button>
      {extra}
    </>
  );
  const trailNode = trail && <ConversionTrail c={c} cashOut={cashOut} />;

  if (layout === "panel") {
    // One band; the page's stylesheet (`.conv__receipt`) lays the areas on the list's columns:
    // fees | used for | your rate | ECB rate | cost vs ECB | the buttons, under them the caption.
    // One strip, in reading order: your rate, the ECB benchmark, what the gap cost, the fees,
    // what the dollars paid for, then who added it and the note. The "To review" chip in the
    // row header already says it is estimated.
    const hasFees = fees > 0 || feesUsd > 0;
    return (
      <ReceiptPanel actions={buttons} after={trailNode || undefined}>
        <ReceiptFact label="Your rate">{formatNumber(rate, 4)}</ReceiptFact>
        {/* Owner 2026-12-02: the rate after fees is as important as the rate itself. */}
        {allIn !== null && <ReceiptFact label="After fees">{formatNumber(allIn, 4)}</ReceiptFact>}
        <ReceiptFact label="ECB rate" tone="reference" sub={c.ecb_rate ? ecbDay : undefined}>
          {c.ecb_rate ? formatNumber(Number(c.ecb_rate), 4) : "Not published"}
        </ReceiptFact>
        <ReceiptFact label="Cost vs ECB" tone={costTone}>
          {costNode}
        </ReceiptFact>
        <ReceiptFact label="Fees" tone={hasFees ? undefined : "muted"}>
          {hasFees ? feesNode : "None"}
        </ReceiptFact>
        {/* Owner 2026-12-02: the details round out with what stayed in the USD account. */}
        {!back && (
          <ReceiptFact label="Kept in your USD account" tone={kept > 0.005 ? undefined : "muted"}>
            {kept > 0.005 ? <Money amount={kept} currency="USD" /> : "None"}
          </ReceiptFact>
        )}
        <ReceiptFact label={usedLabel} tone={usedTone}>
          {usedNode}
        </ReceiptFact>
        {c.is_auto && <ReceiptFact label="Added by">{addedBy(c.plan_name)}</ReceiptFact>}
        {/* Wide rows show the note in their header already. */}
        {note && (
          <ReceiptFact label="Note" className="conv__receipt-note">
            {note}
          </ReceiptFact>
        )}
      </ReceiptPanel>
    );
  }

  return (
    <Receipt>
      {caption && <ReceiptCaption>{caption}</ReceiptCaption>}
      {/* What was sent and received is the row header's two amounts: not repeated here. */}
      {(fees > 0 || feesUsd > 0 || !back) && (
        <>
          <ReceiptLines>
            {(fees > 0 || feesUsd > 0) && <ReceiptLine label="Fees">{feesNode}</ReceiptLine>}
            {/* Owner 2026-12-02: always a line on a conversion to dollars, "None" when nothing stayed. */}
            {!back && (
              <ReceiptLine label="Kept in your USD account" tone={kept > 0.005 ? undefined : "muted"}>
                {kept > 0.005 ? <Money amount={kept} currency="USD" /> : "None"}
              </ReceiptLine>
            )}
          </ReceiptLines>
          <ReceiptRule />
        </>
      )}
      <ReceiptLines>
        <ReceiptLine label="Your rate">{formatNumber(rate, 4)}</ReceiptLine>
        {allIn !== null && <ReceiptLine label="After fees">{formatNumber(allIn, 4)}</ReceiptLine>}
        <ReceiptLine label={ecbLabel} tone="reference">
          {c.ecb_rate ? formatNumber(Number(c.ecb_rate), 4) : "Not published"}
        </ReceiptLine>
      </ReceiptLines>
      <ReceiptRule />
      <ReceiptLines>
        <ReceiptLine label="Cost vs ECB" tone={costTone}>
          {costNode}
        </ReceiptLine>
        <ReceiptLine label={usedLabel} tone={usedTone}>
          {usedNode}
        </ReceiptLine>
      </ReceiptLines>
      {note && <ReceiptCaption>{note}</ReceiptCaption>}
      <ReceiptActions>{buttons}</ReceiptActions>
      {trailNode}
    </Receipt>
  );
}
