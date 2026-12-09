import { describe, expect, it } from "vitest";

import { berlinDay, berlinHour, hourlyTakeaway } from "./hourly";

describe("hourly forecast helpers", () => {
  it("reads delivery hours and days in Berlin time", () => {
    expect(berlinHour("2026-12-09T23:00:00Z")).toBe("00:00");
    expect(berlinDay("2026-12-09T23:00:00Z")).toBe("2026-12-10");
    expect(berlinHour("2026-07-15T10:00:00Z")).toBe("12:00");
  });

  it("names the cheapest and dearest hours", () => {
    const rows = [
      { targetTs: "2026-12-09T23:00:00Z", point: 80 },
      { targetTs: "2026-12-10T11:00:00Z", point: 40 },
      { targetTs: "2026-12-10T17:00:00Z", point: 150 },
    ];
    const text = hourlyTakeaway(rows, "€/MWh");
    expect(text).toContain("cheapest hour is forecast at 12:00 (40 €/MWh)");
    expect(text).toContain("dearest at 18:00 (150 €/MWh), 110 €/MWh apart");
    expect(hourlyTakeaway([], "€/MWh")).toBeUndefined();
  });
});
