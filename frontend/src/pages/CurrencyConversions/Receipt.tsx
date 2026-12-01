import clsx from "clsx";
import { ChevronRight } from "lucide-react";
import { type ReactNode, useState } from "react";
import { Link, type To } from "react-router";
import "./Receipt.scss";

/**
 * The opened-row panel (7.4.1, owner-approved "receipt" design): one column, a label on the left and
 * a tabular value on the right, muted captions over groups, one row of buttons at the bottom.
 * Shared by Activity and Conversions so both read the same.
 */
export function Receipt({ children, className }: { children: ReactNode; className?: string }) {
  return <div className={clsx("receipt", className)}>{children}</div>;
}

/** A muted sentence above a group ("Added by your monthly deposit plan"). */
export function ReceiptCaption({ children }: { children: ReactNode }) {
  return <p className="receipt__caption">{children}</p>;
}

export function ReceiptLines({ children, className }: { children: ReactNode; className?: string }) {
  return <dl className={clsx("receipt__lines", className)}>{children}</dl>;
}

/** Label left, value right. `tone`: the value in the secondary or loss color. */
export function ReceiptLine({
  label,
  children,
  tone,
}: {
  label: ReactNode;
  children: ReactNode;
  tone?: "muted" | "neg";
}) {
  return (
    <div className="receipt__line">
      <dt className="receipt__label">{label}</dt>
      <dd className={clsx("receipt__value", tone && `receipt__value--${tone}`)}>{children}</dd>
    </div>
  );
}

/** A hairline between two groups. */
export function ReceiptRule() {
  return <hr className="receipt__rule" />;
}

/** A tinted inset: the figures that are a comparison (ours against the ECB). */
export function ReceiptCompare({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="receipt__compare" aria-label={title}>
      <p className="receipt__compare-title">{title}</p>
      <ReceiptLines>{children}</ReceiptLines>
    </section>
  );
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
        <span className="receipt__label receipt__label--link">{label}</span>
        <span className="receipt__value">
          {value}
          <ChevronRight aria-hidden className="receipt__chevron" />
        </span>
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
    <div className={clsx("receipt__desc", open && "receipt__desc--open")} role="group" aria-label={title}>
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
