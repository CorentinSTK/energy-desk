/**
 * The week's scheduled releases a desk waits for, with fixed, published schedules. Times are in the
 * publisher's own time zone and converted for display; holiday weeks can shift a release by a day,
 * which this calendar does not model (the page says so).
 *
 * - EIA Weekly Petroleum Status Report: Wednesdays 10:30 ET.
 * - EIA Weekly Natural Gas Storage Report: Thursdays 10:30 ET.
 * - CFTC Commitments of Traders: Fridays 15:30 ET (positions as of Tuesday).
 * - Day-ahead power auction results (EPEX, SMARD): daily, around 12:45 CET.
 * - GIE AGSI+ storage: daily, around 18:00 CET (the previous gas day).
 */

export interface Release {
  id: string;
  name: string;
  /** ISO weekday (1 = Monday … 7 = Sunday), or null for every day. */
  weekday: number | null;
  hour: number;
  minute: number;
  timeZone: string;
  /** Series whose latest value the release updates (for "last value"), if one stands for it. */
  code: string | null;
  href: string;
}

export const RELEASES: Release[] = [
  {
    id: "eia_wpsr",
    name: "EIA weekly petroleum (US crude and product stocks)",
    weekday: 3,
    hour: 10,
    minute: 30,
    timeZone: "America/New_York",
    code: "eia.us_crude_stocks",
    href: "/markets/crude?tab=balance",
  },
  {
    id: "eia_gas_storage",
    name: "EIA weekly natural gas storage",
    weekday: 4,
    hour: 10,
    minute: 30,
    timeZone: "America/New_York",
    code: "eia.us_gas_storage",
    href: "/markets/gas?tab=us",
  },
  {
    id: "cftc_cot",
    name: "CFTC Commitments of Traders (positions as of Tuesday)",
    weekday: 5,
    hour: 15,
    minute: 30,
    timeZone: "America/New_York",
    code: null,
    href: "/markets/crude?tab=positioning",
  },
  {
    id: "da_auction",
    name: "Day-ahead power auction results (DE-LU, FR and coupled zones)",
    weekday: null,
    hour: 12,
    minute: 45,
    timeZone: "Europe/Berlin",
    code: "smard.de_lu.price_da_base",
    href: "/markets/power",
  },
  {
    id: "agsi",
    name: "GIE AGSI+ gas storage (previous gas day)",
    weekday: null,
    hour: 18,
    minute: 0,
    timeZone: "Europe/Brussels",
    code: "agsi.eu.full",
    href: "/markets/gas?tab=storage",
  },
];

function parts(at: Date, timeZone: string): Record<string, number> {
  const p = new Intl.DateTimeFormat("en-GB", {
    timeZone,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
    weekday: "short",
  }).formatToParts(at);
  const get = (t: string) => p.find((x) => x.type === t)?.value ?? "";
  const weekday = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].indexOf(get("weekday")) + 1;
  return {
    year: Number(get("year")),
    month: Number(get("month")),
    day: Number(get("day")),
    hour: Number(get("hour")),
    minute: Number(get("minute")),
    weekday,
  };
}

/** The UTC instant of a wall-clock time in a time zone (exact outside the DST changeover hour). */
export function zonedTime(
  year: number,
  month: number,
  day: number,
  hour: number,
  minute: number,
  timeZone: string,
): Date {
  const guess = Date.UTC(year, month - 1, day, hour, minute);
  const p = parts(new Date(guess), timeZone);
  const asIfUtc = Date.UTC(p.year, p.month - 1, p.day, p.hour, p.minute);
  return new Date(guess - (asIfUtc - guess));
}

/** The next time the release is published, strictly after `now`. */
export function nextRelease(release: Release, now: Date): Date {
  const local = parts(now, release.timeZone);
  for (let k = 0; k <= 8; k++) {
    const day = new Date(Date.UTC(local.year, local.month - 1, local.day + k));
    const weekday = ((day.getUTCDay() + 6) % 7) + 1;
    if (release.weekday !== null && weekday !== release.weekday) continue;
    const at = zonedTime(
      day.getUTCFullYear(),
      day.getUTCMonth() + 1,
      day.getUTCDate(),
      release.hour,
      release.minute,
      release.timeZone,
    );
    if (at > now) return at;
  }
  throw new Error(`no next date for ${release.id}`);
}
