import clsx from "clsx";
import { ChevronDown, Undo2 } from "lucide-react";
import { useId, useState, type ReactNode } from "react";
import { Chip } from "../../components/Chip";
import { Money } from "../../components/Money";
import type { CashOutOut } from "../../lib/journey-types";
import { formatDate } from "../../lib/format";
import type { FxConversion } from "../../lib/queries/manage";
import { AutoBadge, ToConfirmChip } from "./AutoBadge";
import { ConversionReceipt } from "./ConversionReceipt";
import { directionOf } from "./directionOf";
import "./PhoneConversions.scss";
import { keptDigits } from "./ConversionRow";
import { providerLabel } from "./matching";

/** A year group on a phone: chevron + year left, the received dollars right, one muted summary line. */
export function PhoneFold({
  open,
  onToggle,
  title,
  meta,
  figureLabel,
  figure,
  children,
}: {
  open: boolean;
  onToggle: () => void;
  title: ReactNode;
  meta: ReactNode;
  figureLabel?: string;
  figure?: ReactNode;
  children: ReactNode;
}) {
  const bodyId = useId();
  return (
    <section className={clsx("phone-fold", open && "phone-fold--open")}>
      <button type="button" className="phone-fold__head" aria-expanded={open} aria-controls={bodyId} onClick={onToggle}>
        <ChevronDown aria-hidden className="phone-fold__chevron" />
        <span className="phone-fold__title">{title}</span>
        {figure && (
          <span className="phone-fold__figure">
            {figureLabel && <span className="phone-fold__label">{figureLabel}</span>}
            <span className="phone-fold__amount">{figure}</span>
          </span>
        )}
        <span className="phone-fold__meta">{meta}</span>
      </button>
      <div id={bodyId} hidden={!open}>
        {open ? children : null}
      </div>
    </section>
  );
}

function PhoneConversionRow({
  c,
  menu,
  open,
  onToggle,
  onEdit,
  cashOut,
  initialTrail,
}: {
  c: FxConversion;
  menu: ReactNode;
  open: boolean;
  onToggle: () => void;
  onEdit?: () => void;
  cashOut?: CashOutOut | null;
  initialTrail: boolean;
}) {
  const back = directionOf(c) === "to_eur";
  const mainCcy = back ? "EUR" : "USD";
  const fromCcy = back ? "USD" : "EUR";
  const mainAmt = Number(back ? c.eur_sent : c.usd_received);
  const fromAmt = Number(back ? c.usd_received : c.eur_sent);
  const date = formatDate(c.date);
  const kept = Number(c.kept_usd);
  return (
    <li className={clsx("phone-conv", open && "phone-conv--open")} id={`conversion-${c.id}`}>
      <button
        type="button"
        className="phone-conv__row"
        aria-expanded={open}
        aria-label={`Details of the ${date} conversion`}
        onClick={onToggle}
      >
        <span className="phone-conv__date">{date}</span>
        <span className="phone-conv__main">
          <Money amount={mainAmt} currency={mainCcy} />
        </span>
        {/* Owner 2026-12-02: the chips sit on the provider line, not a line of their own. The row tap
            opens the receipt with its Review button, so the chip is a plain label here (no nested button). */}
        <span className="phone-conv__who">
          <span className="phone-conv__provider">{c.provider ? providerLabel(c.provider) : "Conversion"}</span>
          {back && (
            <Chip size="sm" outline icon={<Undo2 aria-hidden />}>
              Back to euros
            </Chip>
          )}
          {/* An estimate is always a plan's (its receipt says which): "To review" alone keeps one line at 360. */}
          {c.is_estimate ? <ToConfirmChip /> : <AutoBadge isAuto={c.is_auto} planName={c.plan_name} />}
        </span>
        <span className="phone-conv__from">
          from <Money amount={fromAmt} currency={fromCcy} />
          {/* Nearly every conversion keeps some dollars: a few words on the line it already has. */}
          {!back && kept > 0.005 && (
            <>
              {" · "}
              <Money amount={kept} currency="USD" digits={keptDigits(kept)} /> kept
            </>
          )}
        </span>
      </button>
      {open && (
        <div className="phone-conv__panel">
          <ConversionReceipt
            c={c}
            onEdit={onEdit}
            cashOut={cashOut}
            initialTrail={initialTrail}
            extra={menu}
          />
        </div>
      )}
    </li>
  );
}

/** Phone list of one year's conversions: two-line rows, one open at a time. */
export function PhoneConversionList({
  rows,
  menuFor,
  cashOuts,
  trailId,
  openId: openParam = null,
  onEdit,
}: {
  rows: readonly FxConversion[];
  menuFor: (c: FxConversion) => ReactNode;
  cashOuts: Map<number | null, CashOutOut>;
  trailId: string | null;
  /** `?open=<id>`: that row starts open (a link from Activity's "Paid from"). */
  openId?: string | null;
  onEdit?: (c: FxConversion) => void;
}) {
  const [openId, setOpenId] = useState<number | null>(() => {
    const t = rows.find((r) => String(r.id) === trailId || String(r.id) === openParam);
    return t ? t.id : null;
  });
  return (
    <ul className="phone-convs" aria-label="Currency conversions">
      {rows.map((c) => (
        <PhoneConversionRow
          key={c.id}
          c={c}
          menu={menuFor(c)}
          open={openId === c.id}
          onToggle={() => setOpenId((cur) => (cur === c.id ? null : c.id))}
          onEdit={onEdit ? () => onEdit(c) : undefined}
          cashOut={cashOuts.get(c.id) ?? null}
          initialTrail={trailId === String(c.id)}
        />
      ))}
    </ul>
  );
}
