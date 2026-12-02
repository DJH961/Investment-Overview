import { formatMoney, formatQuantity as formatShares } from "../../lib/format";

/** API decimal string -> number for display (null when missing). */
export const num = (v: string | null | undefined): number | null =>
  v === null || v === undefined || v === "" ? null : Number(v);

/** Quantity with as many decimals as it has (max 6); masked in hide-numbers mode. */
export function formatQuantity(v: string | null | undefined): string {
  const n = num(v);
  if (n === null || Number.isNaN(n)) return "–";
  const decimals = (v ?? "").replace(/0+$/, "").split(".")[1]?.length ?? 0;
  return formatShares(n, Math.min(decimals, 6));
}

/** Fraction digits for a unit price: 4 below 1 (money-market, fractional units), else 2. */
export function priceDigits(v: string | null | undefined): number {
  const n = Math.abs(num(v) ?? 0);
  return n > 0 && n < 1 ? 4 : 2;
}

/** A unit price: shown even in hide-numbers mode (it reveals no holdings). */
export function formatPrice(v: string | null | undefined, currency: string): string {
  const n = num(v);
  return n === null ? "–" : formatMoney(n, currency, { unmasked: true, digits: priceDigits(v) });
}

/**
 * Trim trailing zeros of a plain decimal string, string-only (no float, no rounding):
 * "100.00000000" -> "100.00", "0.12500000" -> "0.125", "5E" untouched. Keeps `minDecimals`
 * decimals (2 for money) and never drops a significant digit.
 */
export function trimDecimal(v: string | null | undefined, minDecimals = 2): string {
  if (!v) return "";
  const m = /^([-+]?\d*)(?:\.(\d*))?$/.exec(v.trim());
  if (!m || (m[1] === "" && !m[2])) return v;
  let frac = m[2] ?? "";
  frac = frac.replace(/0+$/, "");
  if (frac.length < minDecimals) frac = frac.padEnd(minDecimals, "0");
  return frac ? `${m[1] || "0"}.${frac}` : m[1];
}
