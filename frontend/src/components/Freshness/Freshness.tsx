import clsx from "clsx";
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import "./Freshness.scss";

export type FreshnessStatus = "live" | "closed" | "stale" | "loading" | "updating";

export interface FreshnessProps {
  status: FreshnessStatus;
  /** For example "Live · 14:32 ET" or "Closed · prices as of Fri 22:00". */
  label: string;
  /** Full text when `label` is a shortened form (shown on hover). */
  title?: string;
  /** Two lines: the state ("Closed") over its detail ("Prices 22:00 (close)"). */
  stacked?: boolean;
  /**
   * One line (phones): the wordings to try, widest first. The first that fits the row is
   * shown, so the line gets shorter by dropping words, never by an ellipsis.
   */
  variants?: string[];
  className?: string;
}

/**
 * "Closed · prices as of today 22:00 (close)" -> ["Closed", "Prices 22:00 (close)"].
 * The state stays whole on its own line; the detail drops the filler words ("as of",
 * "today"), keeping any other day ("Prices Fri 22:00 (close)"). No " · ": one line.
 */
export function splitFreshness(label: string): [string, string | null] {
  const at = label.indexOf(" · ");
  if (at < 0) return [label, null];
  const detail = label
    .slice(at + 3)
    .replace(/^prices as of (today )?/i, "Prices ")
    .trim();
  return [label.slice(0, at), detail ? detail.charAt(0).toUpperCase() + detail.slice(1) : null];
}

export function Freshness({ status, label, title, stacked = false, variants, className }: FreshnessProps) {
  const [head, detail] = stacked ? splitFreshness(label) : [label, null];
  const key = variants?.join("|") ?? "";
  const ref = useRef<HTMLSpanElement>(null);
  const [pick, setPick] = useState({ key, index: 0 });
  const index = pick.key === key ? pick.index : 0;
  // Too wide: the next, shorter wording. A new wording or a new row width starts over.
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el || !variants || index >= variants.length - 1) return;
    if (el.scrollWidth > el.clientWidth + 1) setPick({ key, index: index + 1 });
  }, [variants, key, index]);
  useEffect(() => {
    const row = ref.current?.parentElement?.parentElement;
    if (!row || !variants || typeof ResizeObserver === "undefined") return;
    let width = row.clientWidth;
    const watch = new ResizeObserver(() => {
      if (row.clientWidth !== width) {
        width = row.clientWidth;
        setPick({ key, index: 0 });
      }
    });
    watch.observe(row);
    return () => watch.disconnect();
  }, [variants, key]);
  return (
    <output
      className={clsx("freshness", `freshness--${status}`, detail && "freshness--stacked", className)}
      title={title ?? label}
    >
      <span className="freshness__dot" aria-hidden />
      {detail ? (
        <span className="freshness__label">
          <span className="freshness__head">{head}</span>
          <span className="freshness__detail">{detail}</span>
        </span>
      ) : (
        // One line on phones: the label may be cut with an ellipsis (full text in the title).
        <span className="freshness__label" data-truncate-ok ref={ref}>
          {variants && !stacked ? variants[index] : label}
        </span>
      )}
    </output>
  );
}
