import clsx from "clsx";
import { ChevronRight } from "lucide-react";
import { type ReactNode, useLayoutEffect, useRef, useState } from "react";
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
 * The desktop opened row (7.4.1, fourth round): one strip of label-over-value cells across the
 * whole row, hairlines between them, the buttons as the last cell. The cells share the width by
 * weight (`ReceiptFact wide` counts double), so the strip is always full with an even rhythm.
 * `after` (the trail) opens under the strip at full width.
 */
export function ReceiptPanel({ children, actions, after }: { children: ReactNode; actions: ReactNode; after?: ReactNode }) {
  return (
    <div className="receipt-panel">
      <div className="receipt-panel__band">
        {children}
        <div className="receipt-panel__actions">{actions}</div>
      </div>
      {after && <div className="receipt-panel__after">{after}</div>}
    </div>
  );
}

/**
 * One label-over-value cell in a `ReceiptPanel`. `wide` gives it twice the share of the width (a
 * list of links, a description); `sub` is a small muted line under the value.
 */
export function ReceiptFact({
  label,
  children,
  tone,
  wide = false,
  sub,
  className,
}: {
  label: ReactNode;
  children: ReactNode;
  tone?: "muted" | "neg" | "reference";
  wide?: boolean;
  sub?: ReactNode;
  className?: string;
}) {
  return (
    <dl
      className={clsx(
        "receipt-panel__fact",
        wide && "receipt-panel__fact--wide",
        tone === "reference" && "receipt-panel__fact--reference",
        className,
      )}
    >
      <dt className="receipt-panel__key">{label}</dt>
      <dd className={clsx("receipt-panel__value", tone && tone !== "reference" && `receipt-panel__value--${tone}`)}>{children}</dd>
      {sub && <dd className="receipt-panel__sub">{sub}</dd>}
    </dl>
  );
}

/**
 * A description in a panel fact: one line, cut with an ellipsis, and "Show more" at its end only
 * when the line really is cut; opened, the text wraps in place.
 */
export function ReceiptPanelText({ text }: { text: string }) {
  const [open, setOpen] = useState(false);
  const [cut, setCut] = useState(false);
  const ref = useRef<HTMLParagraphElement>(null);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el || open) return;
    const check = () => setCut(el.scrollWidth > el.clientWidth + 1);
    check();
    if (typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(check);
    ro.observe(el);
    return () => ro.disconnect();
  }, [open, text]);
  return (
    <span className={clsx("receipt-panel__desc", open && "receipt-panel__desc--open")}>
      <span ref={ref} className={clsx("receipt-panel__text", !open && "receipt-panel__text--clamped")}>
        {text}
      </span>
      {(cut || open) && (
        <button type="button" className="receipt-panel__more" aria-expanded={open} onClick={() => setOpen((o) => !o)}>
          {open ? "Show less" : "Show more"}
        </button>
      )}
    </span>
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
