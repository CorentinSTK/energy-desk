import { describe, expect, it } from "vitest";

import { latestMix } from "./mix";

const day = "2026-11-25T00:00:00Z";

describe("latestMix", () => {
  it("computes shares of the fuels shown on their common day", () => {
    const mix = latestMix([
      { key: "gas", ts: day, value: 3 },
      { key: "wind", ts: day, value: 1 },
    ]);
    expect(mix?.total).toBe(4);
    expect(mix?.items.map((i) => i.share)).toEqual([75, 25]);
  });

  it("refuses fuels on different days", () => {
    expect(
      latestMix([
        { key: "gas", ts: day, value: 3 },
        { key: "wind", ts: "2026-11-24T00:00:00Z", value: 1 },
      ]),
    ).toBeNull();
  });

  it("refuses missing or negative values and empty input", () => {
    expect(latestMix([{ key: "gas", ts: day, value: null }])).toBeNull();
    expect(latestMix([{ key: "gas", ts: day, value: -1 }])).toBeNull();
    expect(latestMix([{ key: "gas", ts: null, value: null }])).toBeNull();
    expect(latestMix([])).toBeNull();
  });
});
