/**
 * The morning screener: every fresh series ranked by how unusual its latest value is. Two measures,
 * both from web.series_snapshot (migration 006/010), each scaled so that 1 means "notable":
 *
 * - the latest change in standard deviations of the past year's changes, divided by MOVE_NOTABLE;
 * - the distance of the latest value from the middle of its five-year range, in percentile points,
 *   divided by PERCENTILE_NOTABLE (a value at the 5th or 95th percentile scores 1).
 *
 * The score is the larger of the two. The deviation from the seasonal norm is shown but not scored:
 * for spreads and flows near zero a percentage deviation explodes and would drown everything else.
 * Stale series are left out: an old value is not news.
 */

import type { Snapshot } from "@/lib/data/snapshot";

export const MOVE_NOTABLE = 2;
export const PERCENTILE_NOTABLE = 45;
/** Series below this score are not "unusual" (shown only when the list is expanded). */
export const UNUSUAL_SCORE = 1;

export type Driver = "move" | "percentile";

export interface Anomaly {
  score: number;
  driver: Driver;
}

export function anomaly(s: Snapshot): Anomaly | null {
  const move = s.moveZ === null ? null : Math.abs(s.moveZ) / MOVE_NOTABLE;
  const level = s.percentile5y === null ? null : Math.abs(s.percentile5y - 50) / PERCENTILE_NOTABLE;
  if (move === null && level === null) return null;
  if (level === null || (move !== null && move >= level))
    return { score: move ?? 0, driver: "move" };
  return { score: level, driver: "percentile" };
}

export interface ScreenInput {
  code: string;
  snapshot: Snapshot;
  fresh: boolean;
}

export interface ScreenRow extends Anomaly {
  code: string;
  snapshot: Snapshot;
}

/** Fresh series with a score, most unusual first; ties by code so the order is stable. */
export function screen(rows: ScreenInput[]): ScreenRow[] {
  return rows
    .filter((r) => r.fresh)
    .flatMap((r) => {
      const a = anomaly(r.snapshot);
      return a ? [{ code: r.code, snapshot: r.snapshot, ...a }] : [];
    })
    .sort((a, b) => b.score - a.score || a.code.localeCompare(b.code));
}

/** 1st, 2nd, 3rd, 4th… 11th, 12th, 13th. */
export function ordinal(n: number): string {
  const mod100 = n % 100;
  if (mod100 >= 11 && mod100 <= 13) return `${n}th`;
  return `${n}${{ 1: "st", 2: "nd", 3: "rd" }[n % 10] ?? "th"}`;
}

/** A short reason, e.g. "rise of 3.1σ" or "high: 95th percentile of 5 years". */
export function reason(row: ScreenRow): string {
  if (row.driver === "move" && row.snapshot.moveZ !== null) {
    return `${row.snapshot.moveZ > 0 ? "rise" : "fall"} of ${Math.abs(row.snapshot.moveZ).toFixed(1)}σ`;
  }
  const p = Math.round(row.snapshot.percentile5y ?? 50);
  return `${p >= 50 ? "high" : "low"}: ${ordinal(p)} percentile of 5 years`;
}
