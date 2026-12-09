import { formatDate, formatNumber } from "@/lib/format";

/** The hourly day-ahead model (worker/forecast/hourly.py, ADR 0028). */
export const HOURLY_MODEL_ID = "de_lu_da_price_hourly";
/** The daily model whose page shows the hourly forecast, and whose forecast is its level. */
export const HOURLY_LEVEL_MODEL = "de_lu_da_price";
export const HOURLY_TIME_ZONE = "Europe/Berlin";

export interface HourPoint {
  /** UTC start of the hour, ISO. */
  targetTs: string;
  point: number;
}

const hourFormat = new Intl.DateTimeFormat("en-GB", {
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
  timeZone: HOURLY_TIME_ZONE,
});
const dayFormat = new Intl.DateTimeFormat("en-CA", { timeZone: HOURLY_TIME_ZONE });

/** Local delivery hour of a UTC timestamp, e.g. "08:00". */
export function berlinHour(ts: string): string {
  return hourFormat.format(new Date(ts));
}

/** Local delivery day (YYYY-MM-DD) of a UTC timestamp. */
export function berlinDay(ts: string): string {
  return dayFormat.format(new Date(ts));
}

/** Rule: the cheapest and the dearest forecast hour of the day, and the gap between them. */
export function hourlyTakeaway(rows: HourPoint[], unit: string): string | undefined {
  if (rows.length === 0) return undefined;
  const low = rows.reduce((a, b) => (b.point < a.point ? b : a));
  const high = rows.reduce((a, b) => (b.point > a.point ? b : a));
  return (
    `For ${formatDate(berlinDay(rows[0].targetTs))}, the cheapest hour is forecast at ` +
    `${berlinHour(low.targetTs)} (${formatNumber(low.point, 0)} ${unit}) and the dearest at ` +
    `${berlinHour(high.targetTs)} (${formatNumber(high.point, 0)} ${unit}), ` +
    `${formatNumber(high.point - low.point, 0)} ${unit} apart.`
  );
}
