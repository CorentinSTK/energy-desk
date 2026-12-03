import { describe, expect, it } from "vitest";

import type { Snapshot } from "@/lib/data/snapshot";

import { anomaly, ordinal, reason, screen } from "./screen";

const snap = (moveZ: number | null, percentile5y: number | null): Snapshot => ({
  code: "x",
  frequency: "daily",
  lastTs: "2026-12-01T00:00:00Z",
  lastValue: 1,
  prevTs: null,
  prevValue: null,
  moveZ,
  percentile5y,
  historyCount: 100,
  seasonalMean: null,
  seasonalYears: 0,
  seasonalDeviationPct: null,
});

describe("anomaly", () => {
  it("takes the larger of the scaled move and level", () => {
    expect(anomaly(snap(3, 60))).toEqual({ score: 1.5, driver: "move" });
    expect(anomaly(snap(0.5, 99.5))?.driver).toBe("percentile");
    expect(anomaly(snap(0.5, 99.5))?.score).toBeCloseTo(1.1);
    expect(anomaly(snap(null, null))).toBeNull();
  });
});

describe("screen", () => {
  it("drops stale series and sorts by score", () => {
    const rows = screen([
      { code: "a", snapshot: snap(1, 50), fresh: true },
      { code: "b", snapshot: snap(4, 50), fresh: true },
      { code: "c", snapshot: snap(9, 50), fresh: false },
    ]);
    expect(rows.map((r) => r.code)).toEqual(["b", "a"]);
    expect(reason(rows[0])).toBe("rise of 4.0σ");
  });

  it("names a low level", () => {
    const [row] = screen([{ code: "a", snapshot: snap(0, 2), fresh: true }]);
    expect(reason(row)).toBe("low: 2nd percentile of 5 years");
  });
});

describe("ordinal", () => {
  it("handles the teens", () => {
    expect([1, 2, 3, 4, 11, 12, 13, 21, 95].map(ordinal)).toEqual([
      "1st",
      "2nd",
      "3rd",
      "4th",
      "11th",
      "12th",
      "13th",
      "21st",
      "95th",
    ]);
  });
});
