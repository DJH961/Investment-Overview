import clsx from "clsx";
import { ChevronRight } from "lucide-react";
import { type ReactNode, useState } from "react";
import { Link, type To } from "react-router";
import "./Receipt.scss";

/**
 * The opened-row panel (7.4.1, owner-approved "receipt" design). Narrow (phone): one column, a
 * label on the left and a tabular value on the right, hairlines between groups, one row of buttons
 * at the bottom. Wide (the panel itself is 44rem or more, a container query): the same groups sit
 * side by side as columns with the buttons at the right, so an opened row costs little height.
 * Shared by Activity and Conversions so both read the same.
 */
export function Receipt({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <div className={clsx("receipt", className)}>
      <div className="receipt__body">{children}</div>
    </div>
  );
}

/** A muted sentence above a group ("Added by your monthly deposit plan"). */
export function ReceiptCaption({ children }: { children: ReactNode }) {
  return <p className="receipt__caption">{children}</p>;
}

/** A group of lines. `title` is the column caption a wide panel shows (phone leaves it out). */
export function ReceiptLines({ children, className, title }: { children: ReactNode; className?: string; title?: string }) {
  if (!title) return <dl className={clsx("receipt__lines", className)}>{children}</dl>;
  return (
    <div className={clsx("receipt__group", className)}>
      <p className="receipt__caption receipt__caption--wide">{title}</p>
      <dl className="receipt__lines">{children}</dl>
    </div>
  );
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
