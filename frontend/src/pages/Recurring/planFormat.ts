import { formatMoney } from "../../lib/format";
import type { RecurringPlan } from "../../lib/queries/recurring";

const WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];

function ordinal(n: number): string {
  const v = n % 100;
  const suffix = v >= 11 && v <= 13 ? "th" : ({ 1: "st", 2: "nd", 3: "rd" } as Record<number, string>)[n % 10] ?? "th";
  return `${n}${suffix}`;
}

/** "Every month on the 5th", "Every 2 weeks on Monday", "Every 10 days". */
export function cadenceText(p: Pick<RecurringPlan, "unit" | "every" | "anchor">): string {
  const unit = p.unit === "days" ? "day" : p.unit === "weeks" ? "week" : "month";
  const head = p.every === 1 ? `Every ${unit}` : `Every ${p.every} ${unit}s`;
  if (p.unit === "weeks" && p.anchor != null) return `${head} on ${WEEKDAYS[p.anchor]}`;
  if (p.unit === "months" && p.anchor != null) return `${head} on the ${ordinal(p.anchor)}`;
  return head;
}

/** "$200", "€1,000", "$12.50": no needless ".00". */
export function shortMoney(amount: string | null, currency: "USD" | "EUR"): string {
  const n = Number(amount);
  return formatMoney(n, currency, { narrow: true, digits: Number.isInteger(n) ? 0 : 2 });
}

export const PROVIDER_NAME: Record<string, string> = { wise: "Wise", revolut: "Revolut", other: "another provider" };

/** The title: what is bought, converted or deposited (the cadence is the muted line below). */
export function titleText(p: RecurringPlan): string {
  if (p.kind === "conversion") return `${shortMoney(p.amount, p.currency === "USD" ? "USD" : "EUR")} via ${PROVIDER_NAME[p.provider ?? "revolut"]}`;
  if (p.kind === "deposit") return `${shortMoney(p.amount, "USD")} deposit`;
  const parts = p.legs.map((l) => `${l.shares ? `${Number(l.shares)} sh` : shortMoney(l.amount, "USD")} ${l.symbol}`);
  if (parts.length === 0) return "Buy plan";
  return parts.length <= 2 ? parts.join(" + ") : `${parts.length} holdings`;
}

/** "10:30" (New York time) as "10:30 AM"; the page says "ET" next to it where room allows. */
export function formatEtTime(hhmm: string): string {
  const [h, m] = hhmm.split(":").map(Number);
  if (h === undefined || m === undefined || Number.isNaN(h) || Number.isNaN(m)) return hhmm;
  const hour12 = h % 12 === 0 ? 12 : h % 12;
  return `${hour12}:${String(m).padStart(2, "0")} ${h < 12 ? "AM" : "PM"}`;
}

/** What an estimate was priced at: "at about 10:30 AM ET" or "at the close". */
export function priceBasisText(priceTime: string | null | undefined): string {
  return priceTime ? `at about ${formatEtTime(priceTime)} ET` : "at the close";
}
