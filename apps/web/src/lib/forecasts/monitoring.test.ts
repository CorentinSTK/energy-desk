import { describe, expect, it } from "vitest";

import { monitor, rollingMeans } from "./monitoring";

const rows = (errors: number[], start = 0) =>
  errors.map((e, i) => ({
    targetTs: `2026-${String(Math.floor((start + i) / 28) + 1).padStart(2, "0")}-${String(((start + i) % 28) + 1).padStart(2, "0")}T00:00:00Z`,
    point: 100 + e,
    realised: 100,
  }));

describe("monitor", () => {
  it("computes rolling means", () => {
    expect(rollingMeans([1, 2, 3, 4], 2)).toEqual([1.5, 2.5, 3.5]);
  });

  it("needs a full window of live forecasts", () => {
    expect(monitor(rows(Array(100).fill(5)), rows(Array(10).fill(5))).status).toBe("too-few");
  });

  it("flags live errors above the backtest's usual range", () => {
    const backtest = rows(Array.from({ length: 200 }, (_, i) => 4 + (i % 3)));
    expect(monitor(backtest, rows(Array(30).fill(5))).status).toBe("in-line");
    const worse = monitor(backtest, rows(Array(30).fill(20)));
    expect(worse.status).toBe("worse");
    expect(worse.liveMae).toBe(20);
  });
});
