import "server-only";

import { cacheLife } from "next/cache";

import { hourlyProfile, type MonthCount, negativeHoursByMonth } from "@/lib/power/hourly";

import { getPoints, getPointsMany } from "./series";

/*
 * Aggregates of hourly day-ahead prices, cached as results. A year of hourly prices is tens of
 * thousands of points; caching only the small aggregate (12 months, 24 hours) keeps the page from
 * reading and recomputing the raw series on every visit. The raw series stay cached in series.ts.
 */

/** Negative-price hours per local month, one list per code (same order as `codes`). */
export async function getNegativeHours(
  codes: string[],
  fromIso: string,
  timeZone: string,
): Promise<MonthCount[][]> {
  // Cached in each server instance's memory for an hour (ADR 0030): no shared, billed cache.
  "use cache";
  cacheLife("hours");
  return getNegativeHoursQuery(codes, fromIso, timeZone);
}

async function getNegativeHoursQuery(
  codes: string[],
  fromIso: string,
  timeZone: string,
): Promise<MonthCount[][]> {
  const loaded = await getPointsMany(codes, fromIso);
  return codes.map((code) => negativeHoursByMonth(loaded.get(code) ?? [], timeZone));
}

export interface HourlyProfiles {
  /** Mean price by local hour over [recentFrom, now]. */
  recent: (number | null)[];
  /** Hours with a value in the recent window (0 means no data). */
  recentCount: number;
  /** Mean price by local hour over [lastYearFrom, lastYearTo). */
  lastYear: (number | null)[];
}

/** Hour-of-day price profiles for a recent window and the same window a year earlier. */
export async function getHourlyProfiles(
  code: string,
  recentFrom: string,
  lastYearFrom: string,
  lastYearTo: string,
  timeZone: string,
): Promise<HourlyProfiles> {
  // Cached in each server instance's memory for an hour (ADR 0030): no shared, billed cache.
  "use cache";
  cacheLife("hours");
  return getHourlyProfilesQuery(code, recentFrom, lastYearFrom, lastYearTo, timeZone);
}

async function getHourlyProfilesQuery(
  code: string,
  recentFrom: string,
  lastYearFrom: string,
  lastYearTo: string,
  timeZone: string,
): Promise<HourlyProfiles> {
  const all = await getPoints(code, lastYearFrom);
  const recent = all.filter(([ts]) => ts >= recentFrom);
  const before = all.filter(([ts]) => ts < lastYearTo);
  return {
    recent: hourlyProfile(recent, timeZone),
    recentCount: recent.length,
    lastYear: hourlyProfile(before, timeZone),
  };
}
