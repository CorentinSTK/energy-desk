/**
 * Where Europe's gas comes from, week by week, from the flows the site measures: LNG send-out
 * (GIE ALSI+), pipeline entries grouped by origin (ENTSOG), and the net withdrawal from storage
 * (GIE AGSI+, withdrawal − injection; negative when gas goes into storage).
 *
 * It is not a full balance: Norwegian flows into Germany (Emden, Dornum) and EU production are not
 * measured here (declared gaps), so no consumption is implied. A week shows a value for a component
 * only when every day of it was published for every series of that component; otherwise the week is
 * a gap, never filled.
 */

import type { Points } from "@/lib/data/series";

export interface SupplyComponent {
  key: string;
  label: string;
  /** Daily values in GWh/d, already in display units. */
  series: Points[];
  /** Subtract the second series from the first (net storage withdrawal); otherwise sum. */
  difference?: boolean;
}

export interface WeeklyMix {
  /** Monday of each week (ISO date), oldest first. */
  weeks: string[];
  /** Mean GWh/d over the week per component key; null for an incomplete week. */
  values: Record<string, (number | null)[]>;
}

const DAY_MS = 86_400_000;

function mondayOf(isoDay: string): string {
  const t = Date.parse(`${isoDay.slice(0, 10)}T00:00:00Z`);
  const weekday = (new Date(t).getUTCDay() + 6) % 7;
  return new Date(t - weekday * DAY_MS).toISOString().slice(0, 10);
}

function byDay(points: Points): Map<string, number> {
  return new Map(points.map(([ts, v]) => [ts.slice(0, 10), v]));
}

/** Daily value of a component, or null if any of its series is missing that day. */
function componentDay(c: SupplyComponent, maps: Map<string, number>[], day: string): number | null {
  const values = maps.map((m) => m.get(day));
  if (values.some((v) => v === undefined)) return null;
  const vs = values as number[];
  return c.difference ? vs[0] - vs[1] : vs.reduce((a, b) => a + b, 0);
}

/**
 * Weekly means of each component for the `weeks` complete weeks ending on or before `lastDay`
 * (an ISO date; the week containing it counts only if it ends on a Sunday on or before it).
 */
export function weeklyMix(
  components: SupplyComponent[],
  lastDay: string,
  weeks: number,
): WeeklyMix {
  const lastMonday = mondayOf(lastDay);
  const lastSunday = new Date(Date.parse(`${lastMonday}T00:00:00Z`) + 6 * DAY_MS)
    .toISOString()
    .slice(0, 10);
  const endMonday = lastSunday <= lastDay.slice(0, 10) ? lastMonday : null;
  const firstEnd =
    Date.parse(`${endMonday ?? lastMonday}T00:00:00Z`) - (endMonday ? 0 : 7 * DAY_MS);
  const mondays = Array.from({ length: weeks }, (_, i) =>
    new Date(firstEnd - (weeks - 1 - i) * 7 * DAY_MS).toISOString().slice(0, 10),
  );
  const maps = components.map((c) => c.series.map(byDay));
  const values: Record<string, (number | null)[]> = {};
  components.forEach((c, ci) => {
    values[c.key] = mondays.map((monday) => {
      const days = Array.from({ length: 7 }, (_, k) =>
        new Date(Date.parse(`${monday}T00:00:00Z`) + k * DAY_MS).toISOString().slice(0, 10),
      );
      const daily = days.map((d) => componentDay(c, maps[ci], d));
      if (daily.some((v) => v === null)) return null;
      return (daily as number[]).reduce((a, b) => a + b, 0) / 7;
    });
  });
  return { weeks: mondays, values };
}
