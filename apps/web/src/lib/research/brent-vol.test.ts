import { describe, expect, it } from "vitest";

import { BRENT_VOL, verdictVsHar } from "./brent-vol";

describe("Brent volatility note", () => {
  it("reads both tails of the one-sided test", () => {
    expect(verdictVsHar(null)).toBe("Reference");
    expect(verdictVsHar(0.01)).toBe("Better than HAR");
    expect(verdictVsHar(0.98)).toBe("Worse than HAR");
    expect(verdictVsHar(0.4)).toBe("No significant difference");
  });

  it("has every model, HAR as the reference, and a chart", () => {
    expect(BRENT_VOL.summary.map((s) => s.model)).toEqual([
      "naive",
      "ewma",
      "garch",
      "har",
      "har_l",
      "boosting",
      "hybrid",
    ]);
    expect(BRENT_VOL.summary.find((s) => s.model === "har")?.pVsHar).toBeNull();
    expect(BRENT_VOL.chart.length).toBeGreaterThan(50);
  });
});
