import { describe, expect, it } from "vitest";

import type { Points } from "@/lib/data/series";

import { weeklyMix } from "./supply-mix";

function daily(from: string, days: number, value: (i: number) => number): Points {
  const t0 = Date.parse(`${from}T00:00:00Z`);
  return Array.from({ length: days }, (_, i) => [
    new Date(t0 + i * 86_400_000).toISOString().replace(".000Z", "Z"),
    value(i),
  ]);
}

describe("weeklyMix", () => {
  // Monday 2 Nov 2026 to Sunday 29 Nov 2026: four complete weeks.
  const lng = daily("2026-11-02", 28, () => 100);
  const a = daily("2026-11-02", 28, () => 10);
  const b = daily("2026-11-02", 28, (i) => (i === 9 ? NaN : 20)).filter(
    ([, v]) => !Number.isNaN(v),
  );
  const withdrawal = daily("2026-11-02", 28, () => 50);
  const injection = daily("2026-11-02", 28, () => 30);

  it("averages complete weeks and leaves incomplete ones as gaps", () => {
    const mix = weeklyMix(
      [
        { key: "lng", label: "LNG", series: [lng] },
        { key: "pipe", label: "Pipeline", series: [a, b] },
        { key: "storage", label: "Storage", series: [withdrawal, injection], difference: true },
      ],
      "2026-11-30",
      4,
    );
    expect(mix.weeks).toEqual(["2026-11-02", "2026-11-09", "2026-11-16", "2026-11-23"]);
    expect(mix.values.lng).toEqual([100, 100, 100, 100]);
    // Day 9 (Wednesday 11 Nov) is missing from one pipeline series: that week is a gap.
    expect(mix.values.pipe).toEqual([30, null, 30, 30]);
    expect(mix.values.storage).toEqual([20, 20, 20, 20]);
  });

  it("does not count the current, unfinished week", () => {
    const mix = weeklyMix([{ key: "lng", label: "LNG", series: [lng] }], "2026-11-26", 2);
    expect(mix.weeks).toEqual(["2026-11-09", "2026-11-16"]);
  });
});
