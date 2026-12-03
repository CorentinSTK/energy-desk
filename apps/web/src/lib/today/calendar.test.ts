import { describe, expect, it } from "vitest";

import { nextRelease, RELEASES, zonedTime } from "./calendar";

const byId = (id: string) => RELEASES.find((r) => r.id === id)!;

describe("calendar", () => {
  it("converts wall-clock times in both DST seasons", () => {
    expect(zonedTime(2026, 12, 2, 10, 30, "America/New_York").toISOString()).toBe(
      "2026-12-02T15:30:00.000Z",
    );
    expect(zonedTime(2026, 7, 1, 10, 30, "America/New_York").toISOString()).toBe(
      "2026-07-01T14:30:00.000Z",
    );
  });

  it("finds the next weekly release and rolls over after it", () => {
    const wpsr = byId("eia_wpsr");
    // Tuesday 1 Dec 2026, noon UTC → Wednesday 2 Dec, 15:30 UTC.
    expect(nextRelease(wpsr, new Date("2026-12-01T12:00:00Z")).toISOString()).toBe(
      "2026-12-02T15:30:00.000Z",
    );
    // Just after Wednesday's release → the next Wednesday.
    expect(nextRelease(wpsr, new Date("2026-12-02T15:31:00Z")).toISOString()).toBe(
      "2026-12-09T15:30:00.000Z",
    );
  });

  it("finds the next daily release", () => {
    const auction = byId("da_auction");
    expect(nextRelease(auction, new Date("2026-12-03T10:00:00Z")).toISOString()).toBe(
      "2026-12-03T11:45:00.000Z",
    );
    expect(nextRelease(auction, new Date("2026-12-03T12:00:00Z")).toISOString()).toBe(
      "2026-12-04T11:45:00.000Z",
    );
  });
});
