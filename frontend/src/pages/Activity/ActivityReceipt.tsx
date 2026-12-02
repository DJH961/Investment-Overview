import { Pencil, Route } from "lucide-react";
import { useState } from "react";
import { Button, LinkButton } from "../../components/Button";
import { Money } from "../../components/Money";
import { TrailPanel } from "../../components/MoneyTrail";
import { formatNumber, getFormatPrefs } from "../../lib/format";
import type { DepositRowDto } from "../../lib/queries/activity";
import { toNum } from "../../lib/queries/portfolio";
import { autoCaption } from "../CurrencyConversions/AutoBadge";
import {
  Receipt,
  ReceiptActions,
  ReceiptCaption,
  ReceiptLine,
  ReceiptLines,
  ReceiptLink,
  ReceiptLinks,
  ReceiptMore,
  ReceiptText,
} from "../CurrencyConversions/Receipt";

/** How many conversions "Paid from" lists before "N more". */
const SHOWN = 3;

/** "31 Oct": the day of a conversion. */
function shortDay(iso: string): string {
  return new Intl.DateTimeFormat(getFormatPrefs().locale, { day: "numeric", month: "short", timeZone: "UTC" }).format(
    new Date(`${iso}T00:00:00Z`),
  );
}

/** The link to one conversion on the Conversions page: scrolled to, opened, with its Edit at hand. */
export const conversionLink = (id: number) => ({
  pathname: "/conversions",
  search: `?open=${id}`,
  hash: `#conversion-${id}`,
});

/**
 * The opened contribution (owner-approved receipt): who added it, the description, the
 * conversions that paid for it (each a link), the average rate, then Edit and Trail.
 * Nothing the row header already says is repeated.
 */
export function ActivityReceipt({ r }: { r: DepositRowDto }) {
  const [all, setAll] = useState(false);
  const [trail, setTrail] = useState(false);
  // Newest first: the conversion closest to the deposit leads.
  const batches = [...(r.conversion_batches ?? [])].sort((a, b) => (a.date < b.date ? 1 : a.date > b.date ? -1 : 0));
  const shown = all ? batches : batches.slice(0, SHOWN);
  const rate = toNum(r.effective_rate);
  const trailKind = r.kind === "deposit" || r.kind === "withdrawal" ? r.kind : null;
  const odd = r.currency !== "EUR" && r.currency !== "USD";
  return (
    <Receipt>
      {r.is_auto && <ReceiptCaption>{`${autoCaption(r.plan_name)}.`}</ReceiptCaption>}
      {r.description && <ReceiptText title="Description" text={r.description} />}
      {odd && (
        <ReceiptLines>
          <ReceiptLine label="Original amount">
            <Money amount={toNum(r.amount_native)} currency={r.currency} />
          </ReceiptLine>
        </ReceiptLines>
      )}
      {batches.length > 0 && (
        <ReceiptLinks title="Paid from">
          {shown.map((b) => (
            <ReceiptLink
              key={`${b.conversion_id}-${b.usd}`}
              to={conversionLink(b.conversion_id)}
              label={`Conversion ${shortDay(b.date)}`}
              value={<Money amount={toNum(b.usd)} currency="USD" />}
            />
          ))}
          {!all && batches.length > SHOWN && (
            <ReceiptMore
              label={`${batches.length - SHOWN} more conversion${batches.length - SHOWN === 1 ? "" : "s"}`}
              action="Show"
              onClick={() => setAll(true)}
            />
          )}
        </ReceiptLinks>
      )}
      {(rate !== null || r.rate_source === "ecb" || r.rate_source === "mixed") && (
        <ReceiptLines title="Rate" className={batches.length > 0 ? "receipt__lines--ruled" : undefined}>
          {(r.rate_source === "ecb" || r.rate_source === "mixed") && (
            <ReceiptLine label={batches.length > 0 ? "The rest" : "Paid from"} tone="muted">
              ECB rate
            </ReceiptLine>
          )}
          {rate !== null && <ReceiptLine label="Average rate">{formatNumber(rate, 4)}</ReceiptLine>}
        </ReceiptLines>
      )}
      <ReceiptActions>
        {r.id !== null && (
          <LinkButton
            size="sm"
            variant="secondary"
            leftIcon={<Pencil aria-hidden />}
            to={{ pathname: "/transactions", search: `?edit=${r.id}` }}
          >
            Edit
          </LinkButton>
        )}
        {r.id !== null && trailKind && (
          <Button
            size="sm"
            variant="secondary"
            leftIcon={<Route aria-hidden />}
            aria-expanded={trail}
            onClick={() => setTrail((t) => !t)}
          >
            Trail
          </Button>
        )}
      </ReceiptActions>
      {trail && r.id !== null && trailKind && <TrailPanel kind={trailKind} id={r.id} label="Where this deposit went" />}
    </Receipt>
  );
}
