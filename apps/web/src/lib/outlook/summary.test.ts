import { describe, expect, it } from "vitest";

import { largestGap, meanAnomaly, meanRatio } from "./summary";

const points = [
  { day: "2026-12-03", forecast: 8, normal: 5 },
  { day: "2026-12-04", forecast: 2, normal: 6 },
  { day: "2026-12-05", forecast: 1, normal: null },
  { day: "2026-12-06", forecast: 0, normal: 7 },
];

describe("outlook summary", () => {
  it("averages gaps where a normal exists", () => {
    expect(meanAnomaly(points, 2)).toBe(-0.5);
    expect(meanAnomaly(points, 4)).toBeCloseTo((3 - 4 - 7) / 3);
    expect(meanAnomaly([], 7)).toBeNull();
  });

  it("averages ratios to normal", () => {
    expect(meanRatio(points, 2)).toBeCloseTo((8 / 5 + 2 / 6) / 2);
  });

  it("finds the day furthest from normal", () => {
    expect(largestGap(points)).toEqual({ day: "2026-12-06", gap: -7 });
  });
});
