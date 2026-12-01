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
  ReceiptCompare,
  ReceiptLine,
  ReceiptLines,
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

/** "20 Oct": a deposit's short day. */
function shortDay(iso: string): string {
  return new Intl.DateTimeFormat(getFormatPrefs().locale, { day: "numeric", month: "short", timeZone: "UTC" }).format(
    new Date(`${iso}T00:00:00Z`),
  );
}

/**
 * The opened conversion (owner-approved receipt): what you sent and got, your rate, the ECB
 * comparison as its own inset, what it paid for, and one row of buttons.
 */
export function ConversionReceipt({
  c,
  onSettle,
  onEdit,
  cashOut,
  initialTrail = false,
  extra,
}: {
  c: FxConversion;
  onSettle?: () => void;
  onEdit?: () => void;
  cashOut?: CashOutOut | null;
  initialTrail?: boolean;
  /** More buttons for the row (the actions menu). */
  extra?: ReactNode;
}) {
  const [trail, setTrail] = useState(initialTrail);
  const back = directionOf(c) === "to_eur";
  const fees = c.fees_eur && Number(c.fees_eur) > 0 ? Number(c.fees_eur) : 0;
  const feesUsd = c.fee_ccy === "USD" && c.fees_usd ? Number(c.fees_usd) : 0;
  const cost = c.cost_eur === null || c.cost_eur === undefined ? null : -Number(c.cost_eur);
  const kept = Number(c.kept_usd);
  const sent = back ? { amount: Number(c.usd_received), ccy: "USD" } : { amount: Number(c.eur_sent), ccy: "EUR" };
  const got = back ? { amount: Number(c.eur_sent), ccy: "EUR" } : { amount: Number(c.usd_received), ccy: "USD" };
  const ecbDay = c.ecb_rate ? weekdayDay(c.ecb_rate_date ?? c.date) : null;
  const caption = [c.is_auto ? `${autoCaption(c.plan_name)}.` : null, c.is_estimate ? "Figures are estimated until you confirm." : null]
    .filter(Boolean)
    .join(" ");
  return (
    <Receipt>
      {caption && <ReceiptCaption>{caption}</ReceiptCaption>}
      <ReceiptLines>
        <ReceiptLine label="You sent">
          <Money amount={sent.amount} currency={sent.ccy} />
        </ReceiptLine>
        {(fees > 0 || feesUsd > 0) && (
          <ReceiptLine label="Fees">
            {fees > 0 ? <Money amount={fees} currency="EUR" /> : <Money amount={feesUsd} currency="USD" />}
          </ReceiptLine>
        )}
        <ReceiptLine label="You received">
          <Money amount={got.amount} currency={got.ccy} />
        </ReceiptLine>
      </ReceiptLines>
      <ReceiptRule />
      <ReceiptLines>
        <ReceiptLine label="Your rate">{formatNumber(Number(c.rate), 4)}</ReceiptLine>
        {Number(c.all_in_rate) !== Number(c.rate) && (
          <ReceiptLine label="After fees">{formatNumber(Number(c.all_in_rate), 4)}</ReceiptLine>
        )}
      </ReceiptLines>
      <ReceiptCompare title="Compared with the ECB">
        <ReceiptLine label={ecbDay ? `ECB rate, ${ecbDay}` : "ECB rate"} tone="muted">
          {c.ecb_rate ? formatNumber(Number(c.ecb_rate), 4) : "Not published"}
        </ReceiptLine>
        <ReceiptLine label="Cost vs ECB" tone={cost !== null && cost < 0 ? "neg" : undefined}>
          {cost === null ? (
            "–"
          ) : (
            <>
              <Money amount={cost} currency="EUR" signed />
              {c.off_pct !== null && c.off_pct !== undefined && ` (${offPctText(c.off_pct).replace(/^[-+−]/, "")})`}
            </>
          )}
        </ReceiptLine>
      </ReceiptCompare>
      <ReceiptLines>
        {kept > 0 && (
          <ReceiptLine label="Kept in your USD account">
            <Money amount={kept} currency="USD" />
          </ReceiptLine>
        )}
        <ReceiptLine label={back ? "Dollars from" : "Used for"} tone={c.used_by.length === 0 || back ? "muted" : undefined}>
          {back ? (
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
          )}
        </ReceiptLine>
      </ReceiptLines>
      {c.note && !(c.is_estimate && c.note.startsWith("est.")) && <ReceiptCaption>{c.note}</ReceiptCaption>}
      <ReceiptActions>
        {c.is_estimate && onSettle && (
          <Button size="sm" variant="secondary" leftIcon={<Check aria-hidden />} onClick={onSettle}>
            Confirm
          </Button>
        )}
        {onEdit && (
          <Button size="sm" variant="secondary" leftIcon={<Pencil aria-hidden />} onClick={onEdit}>
            Edit
          </Button>
        )}
        <Button
          size="sm"
          variant="secondary"
          leftIcon={<Route aria-hidden />}
          aria-expanded={trail}
          onClick={() => setTrail((t) => !t)}
        >
          {back ? "Result" : "Trail"}
        </Button>
        {extra}
      </ReceiptActions>
      {trail &&
        (back ? (
          cashOut ? (
            <CashOutCard out={cashOut} />
          ) : (
            <ReceiptCaption>The result shows once the server has matched these dollars.</ReceiptCaption>
          )
        ) : (
          <TrailPanel kind="conversion" id={c.id} label="Where these dollars went" />
        ))}
    </Receipt>
  );
}
