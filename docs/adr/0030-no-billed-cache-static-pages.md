# ADR 0030 — No billed cache; pages without URL state are static and rebuilt hourly

- Status: accepted (supersedes ADR 0025)
- Date: 2026-12-09

## Context

Despite the in-memory layer of ADR 0025, the free plan's one million Runtime Cache reads were used up
on 9 December. Vercel counts one read per 8 KB, so the large entries (two years of forecast history,
the catalogue) cost tens of reads per page view, and tests, crawlers and link prefetching add views.
Over the limit, Vercel pauses the Runtime Cache for up to 30 days (no charge, the site stays up).
The data changes a few times a day; the site is not meant for intraday use.

## Decision

1. **No shared cache.** The 17 data functions in `apps/web/src/lib/data/` keep `"use cache"` with
   `cacheLife("hours")`, which lives in each server instance's memory and is not billed; the
   `"use cache: remote"` layer is removed. At most one database query per function, arguments and
   instance per hour.
2. **Static pages.** Pages whose content does not depend on the URL (Weather, Forecasts, Methodology,
   About, the research notes) no longer call `connection()`: their data component is a cached
   component (`"use cache"`, `cacheLife("hours")`), so Next.js prerenders them and Vercel serves them
   from its CDN, rebuilding them at most hourly when visited (build output: revalidate 1h). The date
   used for freshness labels is the render's, at most an hour old.
3. **Failures are not frozen.** When a cached component's database load fails, it calls
   `cacheLife("minutes")`, so the error state is retried within minutes instead of kept for an hour.

Pages with URL state (market tabs and zones, the home map, Today, Data filters, a model's horizon, the
Lab) stay partially prerendered: a static shell with content streamed per request from the in-memory
cache. Making them static would need the state moved into path segments or client-side tabs.

## Consequences

- No Runtime Cache reads, so no quota; the database sees at most hourly queries per instance.
- Data appear on static pages up to an hour after ingestion (the forecasts run at night).
- A cold server instance runs its queries before its first view (about 1–3 s measured on 9 December
  with the remote cache paused, which is this configuration).
