import { Check, ChevronRight, Pencil, Route } from "lucide-react";
import { Link } from "react-router";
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
  ReceiptFact,
  type ReceiptLayout,
  ReceiptPanel,
  ReceiptLine,
  ReceiptLines,
  ReceiptLink,
  ReceiptLinks,
  ReceiptMore,
  ReceiptPanelText,
  ReceiptText,
} from "../CurrencyConversions/Receipt";
import "./PaidSplit.scss";

/** How many conversions "Paid from" lists before "N more". */
const SHOWN = 3;
/** On desktop the strip has room for more links before "N more". */
const SHOWN_WIDE = 6;

/** "Fri, Nov 27": the ECB fixing's day. */
function weekdayDay(iso: string): string {
  return new Intl.DateTimeFormat(getFormatPrefs().locale, {
    weekday: "short",
    day: "numeric",
    month: "short",
    timeZone: "UTC",
  }).format(new Date(`${iso}T00:00:00Z`));
}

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

/** The deposit's dollars, when the row says them (a USD deposit): the split bar's whole. */
function depositUsd(r: DepositRowDto): number | null {
  return r.currency === "USD" ? Math.abs(toNum(r.amount_native) ?? 0) || null : null;
}

/**
 * "Paid from" on desktop: each conversion as a compact link ("Nov 3 · $1,501.63 ›") on one
 * wrapping line, then the part at the ECB rate in muted italics. The amounts say the split.
 */
function PaidSplit({ r, batches }: { r: DepositRowDto; batches: NonNullable<DepositRowDto["conversion_batches"]> }) {
  const [all, setAll] = useState(false);
  const shown = all ? batches : batches.slice(0, SHOWN_WIDE);
  const covered = batches.reduce((sum, b) => sum + (toNum(b.usd) ?? 0), 0);
  const total = Math.max(covered, depositUsd(r) ?? 0);
  const rest = r.rate_source === "mixed" || r.rate_source === "ecb" ? Math.max(total - covered, 0) : 0;
  return (
    <ul className="paid-split">
      {shown.map((b) => (
        <li key={`${b.conversion_id}-${b.usd}`} className="paid-split__item">
          <Link to={conversionLink(b.conversion_id)} className="paid-split__link">
            <span className="u-sr-only">Conversion </span>
            {shortDay(b.date)}
            <span className="paid-split__dot" aria-hidden>
              ·
            </span>
            <Money amount={toNum(b.usd)} currency="USD" />
            <ChevronRight aria-hidden className="paid-split__chevron" />
          </Link>
        </li>
      ))}
      {!all && batches.length > SHOWN_WIDE && (
        <li className="paid-split__item">
          <button type="button" className="paid-split__show" onClick={() => setAll(true)}>
            {`${batches.length - SHOWN_WIDE} more`}
          </button>
        </li>
      )}
      {rest > 0 && (
        <li className="paid-split__item paid-split__item--ecb">
          Rest at the ECB rate
          <span className="paid-split__dot" aria-hidden>
            ·
          </span>
          <Money amount={rest} currency="USD" />
        </li>
      )}
    </ul>
  );
}

/** "Your monthly deposit plan": who added an auto row, as a fact's value. */
function addedBy(planName: string | null | undefined): string {
  const words = autoCaption(planName).replace(/^Added by /, "");
  return words.charAt(0).toUpperCase() + words.slice(1);
}

/**
 * The opened contribution (owner-approved receipt): who added it, the description, the
 * conversions that paid for it (each a link), the average rate, then Edit and Trail.
 * Nothing the row header already says is repeated.
 */
export function ActivityReceipt({ r, layout = "phone" }: { r: DepositRowDto; layout?: ReceiptLayout }) {
  const [all, setAll] = useState(false);
  const [trail, setTrail] = useState(false);
  // Newest first: the conversion closest to the deposit leads.
  const batches = [...(r.conversion_batches ?? [])].sort((a, b) => (a.date < b.date ? 1 : a.date > b.date ? -1 : 0));
  const shown = all ? batches : batches.slice(0, SHOWN);
  const rate = toNum(r.effective_rate);
  const trailKind = r.kind === "deposit" || r.kind === "withdrawal" ? r.kind : null;
  const odd = r.currency !== "EUR" && r.currency !== "USD";
  const ecbPart = r.rate_source === "ecb" || r.rate_source === "mixed";
  // The day's ECB fixing (server-sent, USD rows only): a reference beside the rate, never a figure.
  const ecb = r.ecb_rate ? toNum(r.ecb_rate) : null;
  const ecbDay = r.ecb_rate_date ? weekdayDay(r.ecb_rate_date) : null;
  const buttons = (
    <>
      {r.id !== null && (
        <LinkButton size="sm" variant="secondary" leftIcon={r.plan_run_open ? <Check aria-hidden /> : <Pencil aria-hidden />} to={{ pathname: "/transactions", search: `?edit=${r.id}` }}>
          {r.plan_run_open ? "Review" : "Edit"}
        </LinkButton>
      )}
      {r.id !== null && trailKind && (
        <Button size="sm" variant="secondary" leftIcon={<Route aria-hidden />} aria-expanded={trail} onClick={() => setTrail((t) => !t)}>
          Trail
        </Button>
      )}
    </>
  );
  const trailNode = trail && r.id !== null && trailKind ? <TrailPanel kind={trailKind} id={r.id} label="Where this deposit went" /> : null;

  if (layout === "panel") {
    // One strip: where the dollars came from, who added it, the description, the rate, buttons.
    return (
      <ReceiptPanel actions={buttons} after={trailNode ?? undefined}>
        {batches.length > 0 ? (
          <ReceiptFact label="Paid from" wide>
            <PaidSplit r={r} batches={batches} />
          </ReceiptFact>
        ) : (
          ecbPart && (
            <ReceiptFact label="Paid from" tone="reference">
              ECB rate
            </ReceiptFact>
          )
        )}
        {r.is_auto && <ReceiptFact label="Added by">{addedBy(r.plan_name)}</ReceiptFact>}
        {r.description && (
          <ReceiptFact label="Description" wide>
            <ReceiptPanelText text={r.description} />
          </ReceiptFact>
        )}
        {(rate !== null || odd) && (
          <ReceiptFact
            label={rate !== null ? "Average rate" : "Original amount"}
            sub={rate !== null && odd ? <Money amount={toNum(r.amount_native)} currency={r.currency} /> : undefined}
          >
            {rate !== null ? formatNumber(rate, 4) : <Money amount={toNum(r.amount_native)} currency={r.currency} />}
          </ReceiptFact>
        )}
        {ecb !== null && (
          <ReceiptFact label="ECB rate" tone="reference" sub={ecbDay ?? undefined}>
            {formatNumber(ecb, 4)}
          </ReceiptFact>
        )}
      </ReceiptPanel>
    );
  }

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
      {(rate !== null || ecb !== null || r.rate_source === "ecb" || r.rate_source === "mixed") && (
        <ReceiptLines className={batches.length > 0 ? "receipt__lines--ruled" : undefined}>
          {ecbPart && (
            <ReceiptLine label={batches.length > 0 ? "The rest" : "Paid from"} tone="muted">
              ECB rate
            </ReceiptLine>
          )}
          {rate !== null && <ReceiptLine label="Average rate">{formatNumber(rate, 4)}</ReceiptLine>}
          {/* Owner 2026-12-02: the ECB rate of the day, for reference (muted italics, like Conversions). */}
          {ecb !== null && (
            <ReceiptLine label={ecbDay ? `ECB rate, ${ecbDay}` : "ECB rate"} tone="reference">
              {formatNumber(ecb, 4)}
            </ReceiptLine>
          )}
        </ReceiptLines>
      )}
      <ReceiptActions>{buttons}</ReceiptActions>
      {trailNode}
    </Receipt>
  );
}
