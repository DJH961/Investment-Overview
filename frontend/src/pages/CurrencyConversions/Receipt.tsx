import clsx from "clsx";
import { ChevronRight } from "lucide-react";
import { type ReactNode, useState } from "react";
import { Link, type To } from "react-router";
import "./Receipt.scss";

/** Phone: the approved one-column receipt. Panel: the desktop full-width row (like the Holdings peek). */
export type ReceiptLayout = "phone" | "panel";

/**
 * The opened-row panel on phone (7.4.1, owner-approved "receipt" design): one column, a label on
 * the left and a tabular value on the right, hairlines between groups, one row of buttons at the
 * bottom. Shared by Activity and Conversions so both read the same. Desktop uses `ReceiptPanel`.
 */
export function Receipt({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <div className={clsx("receipt", className)}>
      <div className="receipt__body">{children}</div>
    </div>
  );
}

/**
 * The desktop opened row, in the Holdings peek's three zones: a small picture of the figures on
 * the left, the facts as label-over-value pairs in the middle, the buttons stacked on the right.
 * `after` (the trail) opens under all three at full width.
 */
export function ReceiptPanel({
  graphic,
  caption,
  children,
  actions,
  after,
}: {
  graphic?: ReactNode;
  caption?: ReactNode;
  children: ReactNode;
  actions: ReactNode;
  after?: ReactNode;
}) {
  return (
    <div className="receipt-panel">
      <div className={clsx("receipt-panel__zones", !graphic && "receipt-panel__zones--plain")}>
        {graphic && <div className="receipt-panel__graphic">{graphic}</div>}
        <div className="receipt-panel__main">
          {caption && <p className="receipt-panel__caption">{caption}</p>}
          <dl className="receipt-panel__facts">{children}</dl>
        </div>
        <div className="receipt-panel__actions">{actions}</div>
      </div>
      {after}
    </div>
  );
}

/** One label-over-value fact in a `ReceiptPanel`. `wide` spans the facts grid. */
export function ReceiptFact({
  label,
  children,
  tone,
  wide = false,
}: {
  label: ReactNode;
  children: ReactNode;
  tone?: "muted" | "neg" | "reference";
  wide?: boolean;
}) {
  return (
    <div className={clsx("receipt-panel__fact", wide && "receipt-panel__fact--wide", tone === "reference" && "receipt-panel__fact--reference")}>
      <dt className="receipt-panel__key">{label}</dt>
      <dd className={clsx("receipt-panel__value", tone && tone !== "reference" && `receipt-panel__value--${tone}`)}>{children}</dd>
    </div>
  );
}

/** A muted sentence above a group ("Added by your monthly deposit plan"). */
export function ReceiptCaption({ children }: { children: ReactNode }) {
  return <p className="receipt__caption">{children}</p>;
}

export function ReceiptLines({ children, className }: { children: ReactNode; className?: string }) {
  return <dl className={clsx("receipt__lines", className)}>{children}</dl>;
}

/**
 * Label left, value right. `tone`: the value in the secondary or loss color; "reference" sets the
 * whole line in muted italics (a benchmark such as the ECB rate, not one of your own figures).
 */
export function ReceiptLine({
  label,
  children,
  tone,
}: {
  label: ReactNode;
  children: ReactNode;
  tone?: "muted" | "neg" | "reference";
}) {
  return (
    <div className={clsx("receipt__line", tone === "reference" && "receipt__line--reference")}>
      <dt className="receipt__label">{label}</dt>
      <dd className={clsx("receipt__value", tone && tone !== "reference" && `receipt__value--${tone}`)}>{children}</dd>
    </div>
  );
}

/** A hairline between two groups. */
export function ReceiptRule() {
  return <hr className="receipt__rule" />;
}

/** A list whose rows are links: label left, value and a chevron right. */
export function ReceiptLinks({ title, children }: { title?: string; children: ReactNode }) {
  return (
    <div className="receipt__group">
      {title && <p className="receipt__caption">{title}</p>}
      <ul className="receipt__links">{children}</ul>
    </div>
  );
}

export function ReceiptLink({ to, label, value }: { to: To; label: ReactNode; value: ReactNode }) {
  return (
    <li className="receipt__links-item">
      <Link to={to} className="receipt__line receipt__line--link">
        {/* The chevron follows the label, so the amount lines up with every other value. */}
        <span className="receipt__label receipt__label--link">
          {label}
          <ChevronRight aria-hidden className="receipt__chevron" />
        </span>
        <span className="receipt__value">{value}</span>
      </Link>
    </li>
  );
}

/** The "N more" row under a link list. */
export function ReceiptMore({ label, action, onClick }: { label: string; action: string; onClick: () => void }) {
  return (
    <li className="receipt__links-item">
      <div className="receipt__line">
        <span className="receipt__label">{label}</span>
        <button type="button" className="receipt__text-button" onClick={onClick}>
          {action}
        </button>
      </div>
    </li>
  );
}

/** Long text on one line with "Show more" at the right end of it; the full wrapped text opens in place. */
export function ReceiptText({ title, text, threshold = 48 }: { title: string; text: string; threshold?: number }) {
  const [open, setOpen] = useState(false);
  const long = text.length > threshold;
  return (
    <div className={clsx("receipt__desc", open && "receipt__desc--open")} data-title={title}>
      <p className={clsx("receipt__text", !open && long && "receipt__text--clamped")}>{text}</p>
      {long && (
        <button type="button" className="receipt__text-button" aria-expanded={open} onClick={() => setOpen((o) => !o)}>
          {open ? "Show less" : "Show more"}
        </button>
      )}
    </div>
  );
}

/** The one row of outlined buttons at the bottom. */
export function ReceiptActions({ children }: { children: ReactNode }) {
  return <div className="receipt__actions">{children}</div>;
}
