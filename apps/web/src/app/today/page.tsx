import type { Metadata } from "next";
import Link from "next/link";
import { connection } from "next/server";
import { Suspense } from "react";

import { ErrorState } from "@/components/error-state";
import { ChartCardSkeleton } from "@/components/loading-skeletons";
import { Card, CardContent } from "@/components/ui/card";
import { getSeriesCatalog } from "@/lib/data/catalog";
import { isDatabaseConfigured } from "@/lib/data/db";
import { COMMODITY_FILTERS, type CommodityFilter } from "@/lib/data/filters";
import { getLatestScoredLive } from "@/lib/data/forecasts";
import { attempt } from "@/lib/data/page-context";
import { getSnapshots, type Snapshot } from "@/lib/data/snapshot";
import { displayUnit } from "@/lib/display-units";
import { formatChange, formatDate, formatDateTime, formatNumber } from "@/lib/format";
import { FORECAST_MODELS } from "@/lib/forecasts/models";
import { freshnessStatus } from "@/lib/freshness";
import { nextRelease, RELEASES } from "@/lib/today/calendar";
import { ordinal, reason, screen, UNUSUAL_SCORE } from "@/lib/today/screen";
import { cn } from "@/lib/utils";

export const metadata: Metadata = {
  title: "Today — Energy Desk",
  description:
    "The morning sheet: what is unusual across every series, the week's releases, and the latest forecasts against outcomes.",
};

const LINK = "text-primary underline underline-offset-2";
const TOP_ROWS = 20;

const MARKET_PAGE: Record<string, string> = {
  natgas: "/markets/gas",
  lng: "/markets/lng",
  power: "/markets/power",
  crude: "/markets/crude",
  products: "/markets/products",
  lpg: "/markets/lpg",
  freight: "/markets/freight",
};

const MARKET_LABEL: Record<CommodityFilter, string> = {
  crude: "Crude",
  products: "Products",
  lpg: "LPG",
  natgas: "Gas",
  lng: "LNG",
  power: "Power",
  freight: "Freight",
  fx: "FX",
};

type Params = Record<string, string | string[] | undefined>;

function parseParams(params: Params): { market: CommodityFilter | null; all: boolean } {
  const m = typeof params.m === "string" ? params.m : "";
  return {
    market: (COMMODITY_FILTERS as readonly string[]).includes(m) ? (m as CommodityFilter) : null,
    all: params.all === "1",
  };
}

function href(market: CommodityFilter | null, all: boolean): string {
  const q = new URLSearchParams();
  if (market) q.set("m", market);
  if (all) q.set("all", "1");
  const s = q.toString();
  return s ? `/today?${s}` : "/today";
}

export default function TodayPage({ searchParams }: PageProps<"/today">) {
  return (
    <main className="mx-auto w-full max-w-7xl space-y-8 px-4 py-8">
      <header className="max-w-3xl space-y-2">
        <h1 className="text-3xl font-semibold tracking-tight">Today</h1>
        <p className="text-text-secondary">
          The morning sheet: what is unusual across every series on the site, the releases due this
          week, and how the latest forecasts did. Everything is computed from the stored data by
          fixed rules.
        </p>
      </header>
      <Suspense fallback={<ChartCardSkeleton height={420} />}>
        <TodayContent searchParams={searchParams} />
      </Suspense>
    </main>
  );
}

async function TodayContent({
  searchParams,
}: {
  searchParams: PageProps<"/today">["searchParams"];
}) {
  const { market, all } = parseParams(await searchParams);
  await connection();
  if (!isDatabaseConfigured()) {
    return <Unavailable />;
  }
  const catalog = await attempt("catalog", getSeriesCatalog());
  if (!catalog) return <Unavailable />;
  const now = new Date();
  const series = catalog.filter((s) => s.frequency !== "hourly" && s.frequency !== "half_hourly");
  const [snapshots, scored] = await Promise.all([
    attempt("snapshots", getSnapshots(series.map((s) => s.code))),
    attempt("scored forecasts", getLatestScoredLive()),
  ]);
  if (!snapshots) return <Unavailable />;
  const byCode = new Map(series.map((s) => [s.code, s]));
  const units = new Map(catalog.map((s) => [s.code, s.unit]));
  return (
    <>
      <Calendar now={now} snapshots={snapshots} units={units} />
      <Screener
        rows={screen(
          series.flatMap((s) => {
            const snapshot = snapshots.get(s.code);
            // Unofficial futures series jump when the contract rolls: not news, left out.
            if (!snapshot || s.isUnofficial || (market && s.commodity !== market)) return [];
            const fresh =
              freshnessStatus(new Date(snapshot.lastTs), s.frequency, now, s.publicationLagDays) !==
              "stale";
            return [{ code: s.code, snapshot, fresh }];
          }),
        )}
        byCode={byCode}
        market={market}
        all={all}
      />
      <Scorecard scored={scored} units={units} />
    </>
  );
}

function Unavailable() {
  return (
    <Card>
      <CardContent>
        <ErrorState
          title="Today's sheet is unavailable"
          description="Our database did not respond. Try again in a few minutes."
        />
      </CardContent>
    </Card>
  );
}

function seasonalText(s: Snapshot | undefined): string {
  if (!s) return "—";
  const parts: string[] = [];
  if (s.seasonalDeviationPct !== null && s.seasonalYears >= 3) {
    parts.push(`${formatChange(s.seasonalDeviationPct, 0)}% vs ${s.seasonalYears}-yr norm`);
  }
  if (s.percentile5y !== null) parts.push(`${ordinal(Math.round(s.percentile5y))} pct`);
  return parts.join(" · ") || "—";
}

function Calendar({
  now,
  snapshots,
  units,
}: {
  now: Date;
  snapshots: Map<string, Snapshot>;
  units: Map<string, string>;
}) {
  const rows = RELEASES.map((r) => ({ release: r, next: nextRelease(r, now) })).sort(
    (a, b) => a.next.getTime() - b.next.getTime(),
  );
  return (
    <section className="space-y-3" aria-labelledby="calendar">
      <div className="space-y-1">
        <h2 id="calendar" className="text-lg font-semibold">
          Next releases
        </h2>
        <p className="text-xs text-muted-foreground">
          Fixed publication schedules, shown in the publisher&apos;s time zone. Holiday weeks can
          move a release by a day. Consensus forecasts are not public, so the last value is shown
          against its seasonal norm instead.
        </p>
      </div>
      <div className="overflow-x-auto rounded-lg border">
        <table className="w-full min-w-[720px] text-sm">
          <thead className="bg-muted/50 text-left text-xs text-muted-foreground">
            <tr>
              <th className="px-3 py-2 font-medium">Release</th>
              <th className="px-3 py-2 font-medium">Next</th>
              <th className="px-3 py-2 font-medium">Last value</th>
              <th className="px-3 py-2 font-medium">Against the norm</th>
            </tr>
          </thead>
          <tbody className="divide-y">
            {rows.map(({ release, next }) => {
              const s = release.code ? snapshots.get(release.code) : undefined;
              return (
                <tr key={release.id}>
                  <td className="px-3 py-2">
                    <Link href={release.href} className="hover:underline">
                      {release.name}
                    </Link>
                  </td>
                  <td className="px-3 py-2 whitespace-nowrap tabular-nums">
                    {formatDateTime(next.toISOString(), release.timeZone)}
                  </td>
                  <td className="px-3 py-2 tabular-nums">
                    {s && release.code ? (
                      <LastValue unit={units.get(release.code) ?? ""} snapshot={s} />
                    ) : (
                      "—"
                    )}
                  </td>
                  <td className="px-3 py-2 text-text-secondary">{seasonalText(s)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function LastValue({ unit: sourceUnit, snapshot }: { unit: string; snapshot: Snapshot }) {
  const { unit, factor } = displayUnit(sourceUnit);
  return (
    <span>
      {formatNumber(snapshot.lastValue * factor, 1)} {unit}{" "}
      <span className="text-xs text-muted-foreground">({formatDate(snapshot.lastTs)})</span>
    </span>
  );
}

function Screener({
  rows,
  byCode,
  market,
  all,
}: {
  rows: ReturnType<typeof screen>;
  byCode: Map<string, Awaited<ReturnType<typeof getSeriesCatalog>>[number]>;
  market: CommodityFilter | null;
  all: boolean;
}) {
  const unusual = rows.filter((r) => r.score >= UNUSUAL_SCORE);
  const shown = all ? rows : unusual.slice(0, TOP_ROWS);
  return (
    <section className="space-y-3" aria-labelledby="screener">
      <div className="space-y-1">
        <h2 id="screener" className="text-lg font-semibold">
          What is unusual now
        </h2>
        <p className="text-xs text-muted-foreground">
          Every fresh series ranked by the larger of two measures: its latest change in standard
          deviations of the past year&apos;s changes (2σ scores 1), and how far its level sits from
          the middle of its five-year range (the 5th or 95th percentile scores 1). Series scoring 1
          or more are listed. Stale series are left out, and so are the unofficial futures series,
          whose contract rolls make false jumps.{" "}
          <Link href="/methodology#home" className={LINK}>
            Method
          </Link>
          .
        </p>
      </div>
      <nav aria-label="Market" className="flex flex-wrap gap-1.5 text-sm">
        <Link
          href={href(null, all)}
          className={cn("rounded-md border px-2.5 py-1", !market && "border-primary bg-muted")}
          aria-current={!market ? "true" : undefined}
        >
          All
        </Link>
        {COMMODITY_FILTERS.map((m) => (
          <Link
            key={m}
            href={href(m, all)}
            className={cn(
              "rounded-md border px-2.5 py-1",
              market === m && "border-primary bg-muted",
            )}
            aria-current={market === m ? "true" : undefined}
          >
            {MARKET_LABEL[m]}
          </Link>
        ))}
      </nav>
      {shown.length === 0 ? (
        <p className="text-sm text-text-secondary">
          Nothing unusual{market ? ` in ${MARKET_LABEL[market]}` : ""} today: every fresh series is
          within its usual range.
        </p>
      ) : (
        <div className="overflow-x-auto rounded-lg border">
          <table className="w-full min-w-[760px] text-sm">
            <thead className="bg-muted/50 text-left text-xs text-muted-foreground">
              <tr>
                <th className="px-3 py-2 font-medium">Series</th>
                <th className="px-3 py-2 text-right font-medium">Latest</th>
                <th className="px-3 py-2 text-right font-medium">Change</th>
                <th className="px-3 py-2 font-medium">Why it stands out</th>
                <th className="px-3 py-2 font-medium">Against the norm</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {shown.map((row) => {
                const meta = byCode.get(row.code);
                const { unit, factor } = displayUnit(meta?.unit ?? "");
                const s = row.snapshot;
                const change = s.prevValue === null ? null : (s.lastValue - s.prevValue) * factor;
                const page = meta ? MARKET_PAGE[meta.commodity] : undefined;
                return (
                  <tr key={row.code}>
                    <td className="px-3 py-2">
                      {page ? (
                        <Link href={page} className="hover:underline">
                          {meta?.name ?? row.code}
                        </Link>
                      ) : (
                        (meta?.name ?? row.code)
                      )}
                      <span className="block text-xs text-muted-foreground">
                        {formatDate(s.lastTs)}
                      </span>
                    </td>
                    <td className="px-3 py-2 text-right whitespace-nowrap tabular-nums">
                      {formatNumber(s.lastValue * factor, 2)} {unit}
                    </td>
                    <td className="px-3 py-2 text-right whitespace-nowrap tabular-nums">
                      {change === null ? "—" : formatChange(change, 2)}
                    </td>
                    <td className="px-3 py-2">{reason(row)}</td>
                    <td className="px-3 py-2 text-text-secondary">{seasonalText(s)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      <p className="text-sm">
        {all ? (
          <Link href={href(market, false)} className={LINK}>
            Show only the unusual series
          </Link>
        ) : (
          <>
            {unusual.length > TOP_ROWS && `${TOP_ROWS} of ${unusual.length} shown. `}
            <Link href={href(market, true)} className={LINK}>
              Show all {rows.length} fresh series, ranked
            </Link>
          </>
        )}
      </p>
    </section>
  );
}

function Scorecard({
  scored,
  units,
}: {
  scored: Awaited<ReturnType<typeof getLatestScoredLive>> | null;
  units: Map<string, string>;
}) {
  const models = FORECAST_MODELS.filter((m) => !m.retired);
  return (
    <section className="space-y-3" aria-labelledby="scorecard">
      <div className="space-y-1">
        <h2 id="scorecard" className="text-lg font-semibold">
          Latest forecasts against outcomes
        </h2>
        <p className="text-xs text-muted-foreground">
          The most recent live forecast of each model whose outcome is published, issued before the
          outcome was known and never edited.
        </p>
      </div>
      {scored === null ? (
        <p className="text-sm text-negative">Forecasts could not be loaded.</p>
      ) : (
        <div className="overflow-x-auto rounded-lg border">
          <table className="w-full min-w-[720px] text-sm">
            <thead className="bg-muted/50 text-left text-xs text-muted-foreground">
              <tr>
                <th className="px-3 py-2 font-medium">Model</th>
                <th className="px-3 py-2 font-medium">Target</th>
                <th className="px-3 py-2 text-right font-medium">Forecast</th>
                <th className="px-3 py-2 text-right font-medium">Outcome</th>
                <th className="px-3 py-2 text-right font-medium">Error</th>
                <th className="px-3 py-2 text-right font-medium">Naive error</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {models.map((m) => {
                const f = scored.find((s) => s.modelId === m.id);
                const decimals = m.decimals;
                const { unit, factor: scale } = displayUnit(units.get(m.targetCode) ?? "");
                return (
                  <tr key={m.id}>
                    <td className="px-3 py-2">
                      <Link href={`/forecasts/${m.id}`} className="hover:underline">
                        {m.name}
                      </Link>
                      {f && <span className="text-xs text-muted-foreground"> (v{f.version})</span>}
                    </td>
                    {f ? (
                      <>
                        <td className="px-3 py-2 whitespace-nowrap">
                          {formatDate(f.targetTs)}, {f.horizon} {m.horizonUnit}
                          {f.horizon > 1 ? "s" : ""} ahead
                        </td>
                        <td className="px-3 py-2 text-right tabular-nums">
                          {formatNumber(f.point * scale, decimals)} {unit}
                        </td>
                        <td className="px-3 py-2 text-right tabular-nums">
                          {formatNumber(f.realised * scale, decimals)}
                        </td>
                        <td className="px-3 py-2 text-right tabular-nums">
                          {formatChange((f.point - f.realised) * scale, decimals)}
                        </td>
                        <td className="px-3 py-2 text-right text-text-secondary tabular-nums">
                          {f.naive === null
                            ? "—"
                            : formatChange((f.naive - f.realised) * scale, decimals)}
                        </td>
                      </>
                    ) : (
                      <td colSpan={5} className="px-3 py-2 text-text-secondary">
                        No scored live forecast yet.
                      </td>
                    )}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
