/** Generation mix on one day, from the latest value of each fuel series. */

export interface FuelLatest {
  key: string;
  /** Latest observation date (ISO), or null if the series has no data. */
  ts: string | null;
  value: number | null;
}

export interface MixShare {
  key: string;
  value: number;
  /** Share of the fuels shown (0–100), not of total generation. */
  share: number;
}

export interface Mix {
  ts: string;
  total: number;
  items: MixShare[];
}

/**
 * Shares of each fuel on their common latest day. Returns null unless every fuel has a value for
 * the same date: shares across different days would not describe one day's mix. Negative values
 * (possible in EIA-930 net generation) make a share meaningless, so they also return null.
 */
export function latestMix(fuels: FuelLatest[]): Mix | null {
  if (fuels.length === 0) return null;
  const ts = fuels[0].ts;
  if (ts === null) return null;
  if (fuels.some((f) => f.ts !== ts || f.value === null || f.value < 0)) return null;
  const total = fuels.reduce((s, f) => s + (f.value ?? 0), 0);
  if (total <= 0) return null;
  return {
    ts,
    total,
    items: fuels.map((f) => ({
      key: f.key,
      value: f.value ?? 0,
      share: ((f.value ?? 0) / total) * 100,
    })),
  };
}
