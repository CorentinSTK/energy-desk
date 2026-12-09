import "server-only";

import { cacheLife } from "next/cache";

import { query } from "./query";

/** One row of `web.weather_outlook` (migrations 014, 015): the latest ten-day outlook, with the
 * ECMWF ensemble's 10th, 50th and 90th percentiles when available (ADR 0027). */
export interface OutlookPoint {
  issuedOn: string;
  variable: "fr_temperature" | "de_wind" | "de_solar";
  targetDay: string;
  forecast: number;
  normal: number | null;
  normalMin: number | null;
  normalMax: number | null;
  unit: string;
  source: string;
  ensembleP10: number | null;
  ensembleP50: number | null;
  ensembleP90: number | null;
  ensembleMembers: number | null;
}

const num = (v: unknown) => (v === null || v === undefined ? null : Number(v));

export async function getWeatherOutlook(): Promise<OutlookPoint[]> {
  // In-memory first (free, per server instance), then the shared remote cache:
  // a remote read only on a local miss (Vercel bills remote reads).
  "use cache";
  cacheLife("hours");
  return getWeatherOutlookRemote();
}

async function getWeatherOutlookRemote(): Promise<OutlookPoint[]> {
  "use cache: remote";
  cacheLife("hours");
  const rows = await query(
    "getWeatherOutlook",
    (sql) => sql`
    select to_char(issued_on, 'YYYY-MM-DD') as issued_on, variable,
           to_char(target_day, 'YYYY-MM-DD') as target_day, forecast, normal, normal_min,
           normal_max, unit, source, ensemble_p10, ensemble_p50, ensemble_p90, ensemble_members
    from web.weather_outlook
    order by variable, target_day
  `,
  );
  return rows.map((r) => ({
    issuedOn: r.issued_on as string,
    variable: r.variable as OutlookPoint["variable"],
    targetDay: r.target_day as string,
    forecast: Number(r.forecast),
    normal: num(r.normal),
    normalMin: num(r.normal_min),
    normalMax: num(r.normal_max),
    unit: r.unit as string,
    source: r.source as string,
    ensembleP10: num(r.ensemble_p10),
    ensembleP50: num(r.ensemble_p50),
    ensembleP90: num(r.ensemble_p90),
    ensembleMembers: num(r.ensemble_members),
  }));
}
