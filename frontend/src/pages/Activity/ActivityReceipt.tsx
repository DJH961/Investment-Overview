import { ChevronRight, Pencil, Route } from "lucide-react";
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
  ReceiptText,
} from "../CurrencyConversions/Receipt";
import "./PaidSplit.scss";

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

/** The deposit's dollars, when the row says them (a USD deposit): the split bar's whole. */
function depositUsd(r: DepositRowDto): number | null {
  return r.currency === "USD" ? Math.abs(toNum(r.amount_native) ?? 0) || null : null;
}

/**
 * The desktop picture: one bar split by the conversions that paid for the deposit (ink), the rest
 * at the ECB rate hatched, and under it each conversion as a link with its dollars.
 */
function PaidSplit({ r, batches }: { r: DepositRowDto; batches: NonNullable<DepositRowDto["conversion_batches"]> }) {
  const [all, setAll] = useState(false);
  const shown = all ? batches : batches.slice(0, SHOWN);
  const covered = batches.reduce((sum, b) => sum + (toNum(b.usd) ?? 0), 0);
  const total = Math.max(covered, depositUsd(r) ?? 0);
  const rest = r.rate_source === "mixed" || r.rate_source === "ecb" ? Math.max(total - covered, 0) : 0;
  const pct = (v: number) => `${total > 0 ? ((v / total) * 100).toFixed(2) : 0}%`;
  return (
    <div className="paid-split">
      <p className="paid-split__title">Paid from</p>
      <span className="paid-split__bar" aria-hidden>
        {batches.map((b) => (
          <span key={`${b.conversion_id}-${b.usd}`} className="paid-split__part" style={{ width: pct(toNum(b.usd) ?? 0) }} />
        ))}
        {rest > 0 && <span className="paid-split__part paid-split__part--ecb" style={{ width: pct(rest) }} />}
      </span>
      <ul className="paid-split__list">
        {shown.map((b) => (
          <li key={`${b.conversion_id}-${b.usd}`} className="paid-split__item">
            <Link to={conversionLink(b.conversion_id)} className="paid-split__link">
              Conversion {shortDay(b.date)}
              <ChevronRight aria-hidden className="paid-split__chevron" />
            </Link>
            <span className="paid-split__amount">
              <Money amount={toNum(b.usd)} currency="USD" />
            </span>
          </li>
        ))}
        {!all && batches.length > SHOWN && (
          <li className="paid-split__item">
            <span className="paid-split__more">{`${batches.length - SHOWN} more conversion${batches.length - SHOWN === 1 ? "" : "s"}`}</span>
            <button type="button" className="paid-split__show" onClick={() => setAll(true)}>
              Show
            </button>
          </li>
        )}
        {rest > 0 && (
          <li className="paid-split__item paid-split__item--ecb">
            <span>At the ECB rate</span>
            <span className="paid-split__amount">
              <Money amount={rest} currency="USD" />
            </span>
          </li>
        )}
      </ul>
    </div>
  );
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
  const buttons = (
    <>
      {r.id !== null && (
        <LinkButton size="sm" variant="secondary" leftIcon={<Pencil aria-hidden />} to={{ pathname: "/transactions", search: `?edit=${r.id}` }}>
          Edit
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
    return (
      <ReceiptPanel
        caption={r.is_auto ? `${autoCaption(r.plan_name)}.` : undefined}
        graphic={batches.length > 0 ? <PaidSplit r={r} batches={batches} /> : undefined}
        actions={buttons}
        after={trailNode ?? undefined}
      >
        {rate !== null && <ReceiptFact label="Average rate">{formatNumber(rate, 4)}</ReceiptFact>}
        {ecbPart && batches.length === 0 && (
          <ReceiptFact label="Paid from" tone="muted">
            ECB rate
          </ReceiptFact>
        )}
        {odd && (
          <ReceiptFact label="Original amount">
            <Money amount={toNum(r.amount_native)} currency={r.currency} />
          </ReceiptFact>
        )}
        {r.description && (
          <ReceiptFact label="Description" wide>
            <ReceiptText title="Description" text={r.description} threshold={160} />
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
      {(rate !== null || r.rate_source === "ecb" || r.rate_source === "mixed") && (
        <ReceiptLines className={batches.length > 0 ? "receipt__lines--ruled" : undefined}>
          {ecbPart && (
            <ReceiptLine label={batches.length > 0 ? "The rest" : "Paid from"} tone="muted">
              ECB rate
            </ReceiptLine>
          )}
          {rate !== null && <ReceiptLine label="Average rate">{formatNumber(rate, 4)}</ReceiptLine>}
        </ReceiptLines>
      )}
      <ReceiptActions>{buttons}</ReceiptActions>
      {trailNode}
    </Receipt>
  );
}
