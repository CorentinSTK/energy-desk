/**
 * Live monitoring of a forecast model: is the recent live error in line with what the backtest
 * showed? The rolling mean absolute error of the last WINDOW live forecasts is compared with the
 * distribution of the same rolling measure over the backtest (5th to 95th percentile).
 */

export const WINDOW = 30;

export interface ErrorPoint {
  targetTs: string;
  point: number;
  realised: number | null;
}

export type MonitorStatus = "in-line" | "worse" | "better" | "too-few";

export interface Monitor {
  status: MonitorStatus;
  /** Mean absolute error of the latest WINDOW scored live forecasts. */
  liveMae: number | null;
  nLive: number;
  /** 5th and 95th percentiles of the backtest's rolling WINDOW-forecast mean absolute error. */
  band: [number, number] | null;
}

function scoredErrors(rows: ErrorPoint[]): number[] {
  return rows
    .filter((r) => r.realised !== null)
    .sort((a, b) => a.targetTs.localeCompare(b.targetTs))
    .map((r) => Math.abs(r.point - (r.realised as number)));
}

function quantile(sorted: number[], q: number): number {
  const pos = (sorted.length - 1) * q;
  const lo = Math.floor(pos);
  const hi = Math.ceil(pos);
  return sorted[lo] + (sorted[hi] - sorted[lo]) * (pos - lo);
}

/** Rolling means of `window` consecutive values. */
export function rollingMeans(values: number[], window: number): number[] {
  const out: number[] = [];
  let sum = 0;
  values.forEach((v, i) => {
    sum += v;
    if (i >= window) sum -= values[i - window];
    if (i >= window - 1) out.push(sum / window);
  });
  return out;
}

export function monitor(backtest: ErrorPoint[], live: ErrorPoint[], window = WINDOW): Monitor {
  const rolling = rollingMeans(scoredErrors(backtest), window).sort((a, b) => a - b);
  const band: [number, number] | null =
    rolling.length >= window ? [quantile(rolling, 0.05), quantile(rolling, 0.95)] : null;
  const liveErrors = scoredErrors(live);
  if (liveErrors.length < window || band === null) {
    return { status: "too-few", liveMae: null, nLive: liveErrors.length, band };
  }
  const recent = liveErrors.slice(-window);
  const liveMae = recent.reduce((a, b) => a + b, 0) / window;
  const status = liveMae > band[1] ? "worse" : liveMae < band[0] ? "better" : "in-line";
  return { status, liveMae, nLive: liveErrors.length, band };
}
