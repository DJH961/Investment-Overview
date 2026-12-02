import { ChevronRight, Pencil, Route } from "lucide-react";
import { Link } from "react-router";
import { type RefObject, useLayoutEffect, useRef, useState } from "react";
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
 * "Paid from" on desktop: each conversion as a compact link ("Nov 3 · $1,501.63 ›"), then the
 * part at the ECB rate. Only when there are two parts or more does a thin bar under the list
 * show how the deposit splits between them (ink for conversions, hatched for the ECB part);
 * a bar for a single conversion would say nothing.
 */
function PaidSplit({
  r,
  batches,
  row = false,
}: {
  r: DepositRowDto;
  batches: NonNullable<DepositRowDto["conversion_batches"]>;
  /** Lay the links side by side (the band has room to the right of them). */
  row?: boolean;
}) {
  const [all, setAll] = useState(false);
  const shown = all ? batches : batches.slice(0, SHOWN);
  const covered = batches.reduce((sum, b) => sum + (toNum(b.usd) ?? 0), 0);
  const total = Math.max(covered, depositUsd(r) ?? 0);
  const rest = r.rate_source === "mixed" || r.rate_source === "ecb" ? Math.max(total - covered, 0) : 0;
  const pct = (v: number) => `${total > 0 ? ((v / total) * 100).toFixed(2) : 0}%`;
  const parts = batches.length + (rest > 0 ? 1 : 0);
  return (
    <span className={row ? "paid-split paid-split--row" : "paid-split"}>
      <ul className="paid-split__list">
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
        {!all && batches.length > SHOWN && (
          <li className="paid-split__item">
            <button type="button" className="paid-split__show" onClick={() => setAll(true)}>
              {`${batches.length - SHOWN} more conversion${batches.length - SHOWN === 1 ? "" : "s"}`}
            </button>
          </li>
        )}
        {rest > 0 && (
          <li className="paid-split__item paid-split__item--ecb">
            The rest at the ECB rate
            <span className="paid-split__dot" aria-hidden>
              ·
            </span>
            <Money amount={rest} currency="USD" />
          </li>
        )}
      </ul>
      {parts > 1 && (
        <span className="paid-split__bar" aria-hidden>
          {batches.map((b) => (
            <span key={`${b.conversion_id}-${b.usd}`} className="paid-split__part" style={{ width: pct(toNum(b.usd) ?? 0) }} />
          ))}
          {rest > 0 && <span className="paid-split__part paid-split__part--ecb" style={{ width: pct(rest) }} />}
        </span>
      )}
    </span>
  );
}

/**
 * The table's column widths, as `fr` shares: the opened row's facts then sit under the row's own
 * columns (Date | Kind | Account | Native | Amount) at every width. Until measured (and in tests)
 * the band falls back to five even columns.
 */
function useTableColumns(ref: RefObject<HTMLElement | null>): string | undefined {
  const [cols, setCols] = useState<string>();
  useLayoutEffect(() => {
    const table = ref.current?.closest("table");
    const head = table?.querySelector("thead tr");
    if (!table || !head) return;
    const read = () => {
      const widths = Array.from(head.children).map((th) => th.getBoundingClientRect().width);
      if (widths.length !== 5 || widths.some((w) => w <= 0)) return;
      // Date, Native and Amount never shrink below their content (a link, the rate, the
      // buttons): on a narrow table they take a little room from Kind and Account instead.
      const floor = ["min-content", "0", "0", "min-content", "min-content"];
      setCols(widths.map((w, i) => `minmax(${floor[i]}, ${w.toFixed(1)}fr)`).join(" "));
    };
    read();
    if (typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(read);
    ro.observe(table);
    return () => ro.disconnect();
  }, [ref]);
  return cols;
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
  const bandRef = useRef<HTMLDivElement>(null);
  const columns = useTableColumns(bandRef);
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
    // Under the table's columns: Date | Kind | Account | Native | Amount. Who added it and the
    // description share Kind and Account; the rate sits under the native figure it converts.
    // With nothing there, "Paid from" takes their room and lays its links side by side.
    const mid = r.is_auto && r.description ? "added desc" : r.is_auto ? "added added" : r.description ? "desc desc" : "paid paid";
    return (
      <div ref={bandRef}>
        <ReceiptPanel table columns={columns} areas={`"paid ${mid} rate actions"`} actions={buttons} after={trailNode ?? undefined}>
          {batches.length > 0 ? (
            <ReceiptFact label="Paid from" area="paid">
              <PaidSplit r={r} batches={batches} row={mid === "paid paid"} />
            </ReceiptFact>
          ) : (
            ecbPart && (
              <ReceiptFact label="Paid from" area="paid" tone="muted">
                ECB rate
              </ReceiptFact>
            )
          )}
          {r.is_auto && (
            <ReceiptFact label="Added by" area="added">
              {addedBy(r.plan_name)}
            </ReceiptFact>
          )}
          {r.description && (
            <ReceiptFact label="Description" area="desc">
              <ReceiptPanelText text={r.description} />
            </ReceiptFact>
          )}
          {(rate !== null || odd) && (
            <ReceiptFact
              label={rate !== null ? "Average rate" : "Original amount"}
              area="rate"
              end
              sub={rate !== null && odd ? <Money amount={toNum(r.amount_native)} currency={r.currency} /> : undefined}
            >
              {rate !== null ? formatNumber(rate, 4) : <Money amount={toNum(r.amount_native)} currency={r.currency} />}
            </ReceiptFact>
          )}
        </ReceiptPanel>
      </div>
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
