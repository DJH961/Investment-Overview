import clsx from "clsx";
import { formatNumber } from "../../lib/format";
import "./RateStrip.scss";

/**
 * The desktop receipt's picture (7.4.1): your rate, the rate after fees and the ECB rate as
 * marks on one short scale, with the stretch between what you really got and the ECB shaded.
 * Every value is the server's; the scale only places them. The marks differ by shape (dot,
 * ring, dashed tick) and the legend under the scale names each, so color carries nothing alone.
 */
export function RateStrip({
  rate,
  allIn,
  ecb,
  ecbLabel,
  costly,
}: {
  rate: number;
  /** The rate after fees, when it differs from `rate`. */
  allIn: number | null;
  ecb: number;
  ecbLabel: string;
  /** True when the conversion cost you against the ECB (shades the gap as a loss). */
  costly: boolean;
}) {
  const got = allIn ?? rate;
  const values = [rate, got, ecb];
  const lo = Math.min(...values);
  const hi = Math.max(...values);
  // Some air on both sides, and a floor so equal rates still sit in the middle.
  const pad = Math.max((hi - lo) * 0.25, ecb * 0.0005);
  const at = (v: number) => `${(((v - lo + pad) / (hi - lo + 2 * pad)) * 100).toFixed(2)}%`;
  const from = Math.min(got, ecb);
  const width = `${((Math.abs(got - ecb) / (hi - lo + 2 * pad)) * 100).toFixed(2)}%`;
  return (
    <div className="rate-strip">
      <p className="rate-strip__title">Your rate against the ECB</p>
      <span className="rate-strip__track" aria-hidden>
        <span className={clsx("rate-strip__gap", costly && "rate-strip__gap--cost")} style={{ left: at(from), width }} />
        <span className="rate-strip__mark rate-strip__mark--ecb" style={{ left: at(ecb) }} />
        {allIn !== null && <span className="rate-strip__mark rate-strip__mark--after" style={{ left: at(allIn) }} />}
        <span className="rate-strip__mark rate-strip__mark--yours" style={{ left: at(rate) }} />
      </span>
      <dl className="rate-strip__legend">
        <div className="rate-strip__item">
          <dt className="rate-strip__label">
            <span className="rate-strip__key rate-strip__key--yours" aria-hidden />
            Your rate
          </dt>
          <dd className="rate-strip__value">{formatNumber(rate, 4)}</dd>
        </div>
        {allIn !== null && (
          <div className="rate-strip__item">
            <dt className="rate-strip__label">
              <span className="rate-strip__key rate-strip__key--after" aria-hidden />
              After fees
            </dt>
            <dd className="rate-strip__value">{formatNumber(allIn, 4)}</dd>
          </div>
        )}
        <div className="rate-strip__item rate-strip__item--reference">
          <dt className="rate-strip__label">
            <span className="rate-strip__key rate-strip__key--ecb" aria-hidden />
            {ecbLabel}
          </dt>
          <dd className="rate-strip__value">{formatNumber(ecb, 4)}</dd>
        </div>
      </dl>
    </div>
  );
}
