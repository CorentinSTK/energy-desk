# ADR 0025 — Two-level data cache: in-memory in front of the remote cache

- Status: superseded by ADR 0030 (9 December 2026)
- Date: 2026-12-07

## Context

Every data function in `apps/web/src/lib/data/` was cached with `"use cache: remote"` (Vercel's
Runtime Cache, shared by all server instances). Each page view reads every entry it needs, and the
free plan includes one million reads a month: on 7 December Vercel warned that 75 % had been used.
Counted locally (a fresh server, one view, a log line per cache entry), a page needed: products 80
entries, crude 34, power 29, LNG 25, freight 24, forecasts 12, others 0–9. Many cards fetched each
series as its own entry.

## Decision

- **In-memory first.** Each exported data function is now a `"use cache"` function (in-memory, per
  server instance, not billed) that calls the same query under `"use cache: remote"`. A remote read
  happens only when the instance's memory misses (Next.js documents remote caches nested inside
  regular caches). Same `cacheLife("hours")` at both levels, so data are no staler than before.
- **Fewer entries per page.** Cards that loaded several series one by one (`LinesCard`, `CotPanel`,
  pump prices by area) load them with `getPointsMany`: one query, one entry. Products: 80 → 14.
- **Health check every 12 hours** instead of 6 (each run renders twelve pages).

## Consequences

- Same data and freshness for visitors; fewer database round trips per page.
- In-memory hit rates depend on how long Vercel keeps an instance warm; the usage dashboard is the
  check. If reads stay high, the next step is batching the remaining per-series cards (crude,
  power, LNG, freight).
- The health check catches an outage within 12 hours instead of 6; ingestion and forecast
  workflows still email on failure at once (ADR 0011).
