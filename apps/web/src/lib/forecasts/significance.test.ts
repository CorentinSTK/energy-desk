import { describe, expect, it } from "vitest";

import { benchmarkLabel, formatPValue, significance } from "./significance";

describe("significance", () => {
  it("needs 30 pairs and a p-value", () => {
    expect(significance(29, 0.001, 0.5)).toBe("too-few");
    expect(significance(100, null, 0.5)).toBe("too-few");
  });
  it("reads one-sided p-values both ways", () => {
    expect(significance(100, 0.01, 0.2)).toBe("better");
    expect(significance(100, 0.4, 0.01)).toBe("no-difference");
    expect(significance(100, 0.99, -0.2)).toBe("worse");
  });
});

describe("labels", () => {
  it("names baselines and model versions", () => {
    expect(benchmarkLabel("model:fr_power_demand@1")).toBe("Model version 1");
    expect(benchmarkLabel("rte", { rte: "RTE day-ahead forecast" })).toBe("RTE day-ahead forecast");
    expect(benchmarkLabel("naive")).toBe("Naive");
    expect(benchmarkLabel("rte")).toBe("RTE's day-ahead forecast");
  });
  it("formats p-values", () => {
    expect(formatPValue(0.0001)).toBe("< 0.001");
    expect(formatPValue(0.0456)).toBe("0.046");
    expect(formatPValue(null)).toBe("—");
  });
});
