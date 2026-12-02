import { Check, ChevronDown, ChevronRight, Route, Undo2, Wallet } from "lucide-react";
import { Button } from "../../components/Button";
import { IconButton } from "../../components/IconButton";
import { useIsWide } from "../../lib/useMediaQuery";
import { useState, type ReactNode } from "react";
import { Link } from "react-router";
import { Chip } from "../../components/Chip";
import type { CashOutOut } from "../../lib/journey-types";
import { Money } from "../../components/Money";
import { formatDate, formatNumber, getFormatPrefs } from "../../lib/format";
import type { FxConversion } from "../../lib/queries/manage";
import { AutoBadge, ToConfirmChip } from "./AutoBadge";
import { ConversionReceipt, ConversionTrail } from "./ConversionReceipt";
import { directionOf } from "./directionOf";
import { ecbCell, offPctText, offPctWords, providerLabel } from "./matching";

/** "20 Oct": the short day a deposit chip shows (the year is the fold's title). */
function shortDay(iso: string): string {
  return new Intl.DateTimeFormat(getFormatPrefs().locale, { day: "numeric", month: "short", timeZone: "UTC" }).format(
    new Date(`${iso}T00:00:00Z`),
  );
}

/**
 * The deposits a conversion paid for. Wide: pills that jump to them (under the "Paid for deposits"
 * column). Phones: one labelled line of plain links ("Paid for deposits on 20 Oct · 22 Sep +1 more").
 */
export function PaidChips({ c }: { c: FxConversion }) {
  const n = c.used_by.length;
  const left = Number(c.remaining_usd);
  const kept = Number(c.kept_usd);
  return (
    <span className="conv__chips">
      {n === 0 ? (
        <>
          <span className="conv__paid-label">Not used yet ·</span>
          <span className="conv__paid-date conv__paid-date--pool">In the pool</span>
        </>
      ) : (
        <>
          <span className="conv__paid-label">Paid for deposits on</span>
          {c.used_by.slice(0, 2).map((u, i) => (
            <span key={`${u.deposit_id}-${u.pinned}`} className="conv__paid-item">
              {i > 0 && <span className="conv__paid-sep"> · </span>}
              <Link to={{ hash: `#deposit-${u.deposit_id}` }} className="conv__chip-link">
                <span className="conv__paid-date">{shortDay(u.date)}</span>
              </Link>
            </span>
          ))}
        </>
      )}
      {n > 2 && <span className="conv__sub">+{n - 2} more</span>}
      {n > 0 && left > 0.005 && (
        <span className="conv__sub">
          · <Money amount={left} currency="USD" /> left
        </span>
      )}
      {/* Owner 2026-12-02: nearly every conversion keeps some dollars: a compact chip where the
          dollars went, never a line of its own. */}
      {kept > 0.005 && (
        <span className="conv__paid-date conv__paid-date--kept" title="Kept in your USD account">
          <Wallet aria-hidden className="conv__kept-icon" />
          <Money amount={kept} currency="USD" digits={keptDigits(kept)} /> kept
        </span>
      )}
    </span>
  );
}

/** "$200 kept", not "$200.00 kept": cents only when there are some. */
export function keptDigits(kept: number): number {
  return Math.abs(kept - Math.round(kept)) < 0.005 ? 0 : 2;
}

/**
 * One conversion. Wide screens: a single line of columns (labels sit in the list's header
 * row). Narrower: the title line (date, provider, dollars, menu), one summary line that opens
 * the rest (all-in rate, the ECB fixing, fees, note), and the chips of the deposits it paid for.
 */
export { directionOf };

export function ConversionRow({
  c,
  menu,
  onSettle,
  cashOut,
  initialTrail = false,
  initialOpen = false,
  onEdit,
}: {
  c: FxConversion;
  menu: ReactNode;
  onSettle?: () => void;
  onEdit?: () => void;
  /** Open with the receipt showing: a `?open=<id>` link (from Activity's "Paid from"). */
  initialOpen?: boolean;
  /** A conversion back to euros: its result (from the journey), shown when the row opens its trail. */
  cashOut?: CashOutOut | null;
  /** Open with the trail (or result) showing: a `?trail=<id>` link. */
  initialTrail?: boolean;
}) {
  const [open, setOpen] = useState(initialOpen || initialTrail);
  const wide = useIsWide();
  const [trail, setTrail] = useState(initialTrail);
  const back = directionOf(c) === "to_eur";
  const e = ecbCell(c);
  // An estimate already wears the "est." chip: the plan's own "est. (recurring plan)" note would say it twice.
  const note = c.is_estimate && c.note?.startsWith("est.") ? null : c.note;
  const fees = c.fees_eur && Number(c.fees_eur) > 0 ? Number(c.fees_eur) : 0;
  // A dollar fee (conversion back) is inside the dollars sent.
  const feesUsd = c.fee_ccy === "USD" && c.fees_usd ? Number(c.fees_usd) : 0;
  const allIn = Number(c.all_in_rate) !== Number(c.rate);
  // Shown as what it took from you: negative (one sign rule on every currency figure).
  const cost = c.cost_eur === null || c.cost_eur === undefined ? null : -Number(c.cost_eur);
  const kept = Number(c.kept_usd);
  return (
    <li className={open ? "conv conv--open" : "conv"} id={`conversion-${c.id}`}>
      <div className="conv__id">
        <span className="conv__date">{formatDate(c.date)}</span>
        <div className="conv__tags">
          {back && (
            <Chip size="sm" outline icon={<Undo2 aria-hidden />}>
              Back to euros
            </Chip>
          )}
          {c.provider && (
            <Chip size="sm" outline>
              {providerLabel(c.provider)}
            </Chip>
          )}
          {c.is_estimate && <ToConfirmChip onOpen={onSettle} />}
          {/* An estimate is always a plan's: "To review" says it; "Auto" shows once it is confirmed. */}
          {!c.is_estimate && <AutoBadge isAuto={c.is_auto} planName={c.plan_name} />}
          {note && (
            <span className="conv__note conv__note--wide" title={note} data-truncate-ok>
              {note}
            </span>
          )}
        </div>
      </div>
      <div className="conv__hero">
        {/* Back to euros: the euros received lead, from the dollars sent (amounts keep their currency). */}
        <Money amount={Number(back ? c.eur_sent : c.usd_received)} currency={back ? "EUR" : "USD"} className="conv__usd" />
        <span className="conv__sent conv__sent--wide">
          from <Money amount={Number(back ? c.usd_received : c.eur_sent)} currency={back ? "USD" : "EUR"} />
          {fees > 0 && !wide && !open && (
            <>
              {" "}
              + <Money amount={fees} currency="EUR" /> fees
            </>
          )}
          {feesUsd > 0 && !wide && !open && (
            <>
              {" "}
              (incl. <Money amount={feesUsd} currency="USD" /> fees)
            </>
          )}
        </span>
        {/* Narrower rows: the dollars kept in the USD account, one quiet line. Wide rows show it as a chip under "Used for". */}
        {kept > 0 && !wide && !open && (
          <span className="conv__kept">
            <Wallet aria-hidden className="conv__kept-icon" />
            <Money amount={kept} currency="USD" digits={keptDigits(kept)} /> kept in USD
          </span>
        )}
      </div>
      <div className="conv__menu">
        {wide ? (
          // Owner 2026-12-02: on wide rows every figure is a column, so no details panel. An estimate
          // shows its Review button here (Edit's spot); a confirmed row its trail.
          c.is_estimate && onEdit ? (
            <Button size="sm" variant="secondary" leftIcon={<Check aria-hidden />} onClick={onEdit}>
              Review
            </Button>
          ) : (
            <Button size="sm" variant="secondary" leftIcon={<Route aria-hidden />} aria-expanded={trail} onClick={() => setTrail((t) => !t)}>
              {back ? "Result" : "Trail"}
            </Button>
          )
        ) : (
          <IconButton
            label={open ? "Hide the details" : "Show the details"}
            aria-expanded={open}
            icon={open ? <ChevronDown aria-hidden /> : <ChevronRight aria-hidden />}
            onClick={() => setOpen((o) => !o)}
          />
        )}
        <span className="conv__menu-actions">{menu}</span>
      </div>

      {/* Owner 2026-12-02: the rate before fees and the all-in rate are two columns of their own. */}
      {/* Owner 2026-12-02: fees get a column of their own on wide rows (narrower rows keep them
          on the "from" line). A dollar fee (conversion back) is in dollars. */}
      <div className={fees > 0 || feesUsd > 0 ? "conv__cell conv__cell--fees" : "conv__cell conv__cell--fees conv__cell--none"}>
        {fees > 0 ? <Money amount={fees} currency="EUR" /> : feesUsd > 0 ? <Money amount={feesUsd} currency="USD" /> : "None"}
      </div>
      <div className="conv__cell conv__cell--rate">{formatNumber(Number(c.rate), 4)}</div>
      <div className="conv__cell conv__cell--allin" title={allIn ? "Fees included" : "No fees"}>
        {formatNumber(Number(c.all_in_rate), 4)}
      </div>
      <div className="conv__cell conv__cell--ecb" title={e.title}>
        {e.text}
        {/* The year is the fold's title: "Fri 27 Nov" stays on one line in the narrow column. */}
        {e.from && <span className="conv__sub">{e.from.replace(/,?\s\d{4}$/, "")}</span>}
      </div>
      {/* Owner 2026-12-02: the gap in % (any size) and what it cost in euros, each its own column. */}
      <div className="conv__cell conv__cell--off" title={offPctWords(c.off_pct) ?? undefined}>
        {offPctText(c.off_pct)}
      </div>
      <div className="conv__cell conv__cell--cost">
        {cost !== null ? <Money amount={cost} currency="EUR" signed colored /> : "–"}
      </div>

      {/* Wide rows keep the deposits it paid for in their own column; narrower ones read them in the receipt. */}
      <div className="conv__paid">
        <span className="conv__paid-row">
          {back ? (
            <span className="conv__chips">
              <span className="conv__paid-label">Dollars from</span>
              <span className="conv__paid-date conv__paid-date--pool">USD account</span>
            </span>
          ) : (
            <PaidChips c={c} />
          )}
        </span>
      </div>

      {wide && trail && (
        <div className="conv__trail">
          <ConversionTrail c={c} cashOut={cashOut} />
        </div>
      )}

      {!wide && open && (
        <div className="conv__receipt">
          <ConversionReceipt
            c={c}
            layout="panel"
            onEdit={onEdit}
            cashOut={cashOut}
            initialTrail={initialTrail}
            extra={<span className="conv__receipt-menu">{menu}</span>}
          />
        </div>
      )}
    </li>
  );
}

/** Column labels above a month's rows; only shown on wide screens, where the rows are one line. */
export function ConversionHead() {
  return (
    <div className="conv-head" aria-hidden>
      <span>Date</span>
      <span>Received</span>
      <span>Fees</span>
      <span>Before fees</span>
      <span>All-in</span>
      <span>ECB that day</span>
      <span>vs ECB</span>
      <span>Cost</span>
      <span>Used for</span>
      <span />
    </div>
  );
}
