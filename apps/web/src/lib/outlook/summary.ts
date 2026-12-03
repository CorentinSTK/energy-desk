/**
 * Plain readings of the ten-day weather outlook: the mean gap to normal over the next days, and
 * the run of days furthest from normal. Pure and tested; the page only formats them.
 */

export interface OutlookDay {
  day: string;
  forecast: number;
  normal: number | null;
}

/** Mean of (forecast − normal) over the first `days` days that have a normal; null without any. */
export function meanAnomaly(points: OutlookDay[], days: number): number | null {
  const gaps = points
    .slice(0, days)
    .filter((p): p is OutlookDay & { normal: number } => p.normal !== null)
    .map((p) => p.forecast - p.normal);
  return gaps.length ? gaps.reduce((a, b) => a + b, 0) / gaps.length : null;
}

/** Forecast as a share of normal, averaged over the first `days` days (wind and sunshine). */
export function meanRatio(points: OutlookDay[], days: number): number | null {
  const ratios = points
    .slice(0, days)
    .filter((p): p is OutlookDay & { normal: number } => p.normal !== null && p.normal > 0)
    .map((p) => p.forecast / p.normal);
  return ratios.length ? ratios.reduce((a, b) => a + b, 0) / ratios.length : null;
}

/** The day with the largest gap to normal, signed. */
export function largestGap(points: OutlookDay[]): { day: string; gap: number } | null {
  let best: { day: string; gap: number } | null = null;
  for (const p of points) {
    if (p.normal === null) continue;
    const gap = p.forecast - p.normal;
    if (!best || Math.abs(gap) > Math.abs(best.gap)) best = { day: p.day, gap };
  }
  return best;
}
