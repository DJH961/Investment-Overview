import type { ConversionDirection } from "../../lib/journey-types";
import type { FxConversion } from "../../lib/queries/manage";

/** 7.4: the conversion's direction (the server sends it; older answers: from the currencies). */
export function directionOf(c: FxConversion): ConversionDirection {
  const d = (c as FxConversion & { direction?: ConversionDirection }).direction;
  return d ?? (c.from_ccy === "USD" ? "to_eur" : "to_usd");
}
