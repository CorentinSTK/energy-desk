import type { Metadata } from "next";
import { cacheLife } from "next/cache";
import Link from "next/link";
import { Suspense } from "react";

import { ChartCard, type ChartSourceInfo } from "@/components/chart-card";
import { MultiLineChart } from "@/components/charts/multi-line-chart";
import { ErrorState } from "@/components/error-state";
import { ChartCardSkeleton } from "@/components/loading-skeletons";
import { Card, CardContent } from "@/components/ui/card";
import { chartInfo } from "@/lib/data/chart-info";
import { isDatabaseConfigured } from "@/lib/data/db";
import { getLatestLive } from "@/lib/data/forecasts";
import { getWeatherOutlook, type OutlookPoint } from "@/lib/data/outlook";
import { attempt, loadContext, type PageContext, seriesOf } from "@/lib/data/page-context";
import { displayUnit } from "@/lib/display-units";
import { formatChange, formatDate, formatNumber } from "@/lib/format";
import { largestGap, meanAnomaly, meanRatio, type OutlookDay } from "@/lib/outlook/summary";

export const metadata: Metadata = {
  title: "Weather — Energy Desk",
  description:
    "The next ten days of French temperature, German wind and German sunshine against their five-year normal, and what the cold means for French power demand.",
};

const HEIGHT = 260;
const WEEK = 7;

interface VariableSpec {
  id: OutlookPoint["variable"];
  title: string;
  name: string;
  decimals: number;
  archive: string[];
  takeaway: (days: OutlookDay[]) => string | undefined;
  why: string;
}

const CITY_CODES = [
  "paris",
  "lyon",
  "marseille",
  "lille",
  "nice",
  "toulouse",
  "bordeaux",
  "rouen",
].map((c) => `open_meteo.fr.${c}.tmean`);
const WIND_CODES = ["german_bight", "baltic", "husum", "emden", "magdeburg", "cottbus"].map(
  (s) => `open_meteo_de.wind.${s}`,
);
const SOLAR_CODES = ["munich", "nuremberg", "stuttgart", "cologne", "hanover", "berlin"].map(
  (s) => `open_meteo_de.solar.${s}`,
);

const VARIABLES: VariableSpec[] = [
  {
    id: "fr_temperature",
    title: "Will France be colder than normal?",
    name: "French temperature",
    decimals: 1,
    archive: CITY_CODES,
    why: "French demand is very sensitive to the cold because many homes heat with electricity: RTE puts the winter sensitivity at about 2.4 GW per degree.",
    takeaway: (days) => {
      const gap = meanAnomaly(days, WEEK);
      const peak = largestGap(days);
      if (gap === null) return undefined;
      const lead = `Over the next ${WEEK} days France is forecast ${formatNumber(Math.abs(gap), 1)} °C ${gap < 0 ? "colder" : "warmer"} than normal on average`;
      return peak
        ? `${lead}; the largest gap is ${formatChange(peak.gap, 1)} °C on ${formatDate(peak.day)}.`
        : `${lead}.`;
    },
  },
  {
    id: "de_wind",
    title: "Will Germany be windy?",
    name: "German wind at 100 m",
    decimals: 1,
    archive: WIND_CODES,
    why: "Wind output rises steeply with wind speed; still days push German and coupled prices up.",
    takeaway: (days) => {
      const r = meanRatio(days, WEEK);
      return r === null
        ? undefined
        : `Over the next ${WEEK} days German wind is forecast at ${formatNumber(r * 100, 0)} % of its normal speed for the dates.`;
    },
  },
  {
    id: "de_solar",
    title: "Will Germany be sunny?",
    name: "German solar radiation",
    decimals: 2,
    archive: SOLAR_CODES,
    why: "Solar output follows radiation; sunny middays pull prices down, sometimes below zero.",
    takeaway: (days) => {
      const r = meanRatio(days, WEEK);
      return r === null
        ? undefined
        : `Over the next ${WEEK} days German sunshine is forecast at ${formatNumber(r * 100, 0)} % of normal for the dates.`;
    },
  },
];

export default function OutlookPage() {
  return (
    <main className="mx-auto w-full max-w-7xl space-y-6 px-4 py-8">
      <header className="max-w-3xl space-y-2">
        <h1 className="text-3xl font-semibold tracking-tight">Weather</h1>
        <p className="text-text-secondary">
          The first thing a gas or power desk reads: the next ten days of weather against normal.
          French temperature drives French demand; German wind and sunshine drive prices across the
          coupled market. Forecasts from Open-Meteo, issued once a day and stored as shown.
        </p>
      </header>
      <Suspense fallback={<ChartCardSkeleton height={HEIGHT} />}>
        <OutlookContent />
      </Suspense>
    </main>
  );
}

async function OutlookContent() {
  // Prerendered and rebuilt at most hourly (ADR 0030); a failed load is retried within minutes.
  "use cache";
  cacheLife("hours");
  const ctx = isDatabaseConfigured() ? await loadContext(new Date(), "outlook") : null;
  const points = ctx ? await attempt("weather outlook", getWeatherOutlook()) : null;
  if (!ctx || points === null) {
    cacheLife("minutes");
    return (
      <Card>
        <CardContent>
          <ErrorState
            title="The weather outlook is unavailable"
            description="Our database did not respond. Try again in a few minutes."
          />
        </CardContent>
      </Card>
    );
  }
  const issued = points[0]?.issuedOn ?? null;
  return (
    <>
      {issued && (
        <p className="text-sm text-muted-foreground">Forecast issued {formatDate(issued)}.</p>
      )}
      <div className="grid gap-4 lg:grid-cols-2">
        {VARIABLES.map((v) => (
          <VariableCard
            key={v.id}
            spec={v}
            ctx={ctx}
            points={points.filter((p) => p.variable === v.id)}
          />
        ))}
        <Suspense fallback={<ChartCardSkeleton height={HEIGHT} />}>
          <DemandCard />
        </Suspense>
      </div>
    </>
  );
}

function VariableCard({
  spec,
  ctx,
  points,
}: {
  spec: VariableSpec;
  ctx: PageContext;
  points: OutlookPoint[];
}) {
  const unit = points[0]?.unit ?? "";
  const days: OutlookDay[] = points.map((p) => ({
    day: p.targetDay,
    forecast: p.forecast,
    normal: p.normal,
  }));
  const ts = (day: string) => `${day}T00:00:00Z`;
  const hasEnsemble = points.some((p) => p.ensembleP10 !== null);
  const members = points.find((p) => p.ensembleMembers !== null)?.ensembleMembers ?? null;
  const line = (pick: (p: OutlookPoint) => number | null): [string, number][] =>
    points.flatMap((p) => {
      const v = pick(p);
      return v === null ? [] : [[ts(p.targetDay), v]];
    });
  const archive = chartInfo(seriesOf(ctx, ...spec.archive), ctx.extractionDates, ctx.now, {
    source: "Open-Meteo",
    unit,
  });
  const info: ChartSourceInfo = {
    ...archive,
    source: "Open-Meteo (forecast, ECMWF ensemble); normals from its archive",
    unit,
    lastObservation: points[0]?.issuedOn,
    freshness: undefined,
  };
  return (
    <ChartCard
      title={spec.title}
      takeaway={spec.takeaway(days)}
      method={
        <>
          <p className="font-medium text-foreground">What it shows</p>
          <p>
            {spec.name}: the forecast for each of the next ten days, the normal (mean of the same
            calendar day over the five previous years of the observed archive) and the lowest and
            highest of those five years. {spec.why}
          </p>
          <p className="font-medium text-foreground">Ensemble range</p>
          <p>
            The shaded band is the 10th to 90th percentile of the ECMWF ensemble: 51 runs of the
            same model from slightly different starting conditions
            {members ? ` (${members} runs in this issue)` : ""}, each turned into the variable as
            the forecast is (daily mean per site, then the site average). A wide band means the
            weather is uncertain. The forecast line comes from another model mix (Open-Meteo&apos;s
            best match, the one the forecast models read), so it can sit outside the band, which is
            then a disagreement between models. Ensembles tend to be too narrow in the first days,
            so the band is the ensemble&apos;s range, not an 80% probability.
          </p>
          <p className="font-medium text-foreground">Caveats</p>
          <p>
            Forecasts are less reliable after about five days; neither the forecast nor the ensemble
            is corrected for its bias. Normals come from reanalysis data, which can differ slightly
            from the forecast model&apos;s climate.
          </p>
        </>
      }
      info={info}
      status={points.length === 0 ? "empty" : "ready"}
      height={HEIGHT}
    >
      <MultiLineChart
        series={[
          { name: "Forecast", data: line((p) => p.forecast), colorIndex: 0 },
          ...(hasEnsemble
            ? [
                {
                  name: "Ensemble median",
                  data: line((p) => p.ensembleP50),
                  colorIndex: 0,
                  dashed: true,
                },
              ]
            : []),
          { name: "Normal (5-yr mean)", data: line((p) => p.normal), colorIndex: 6, dashed: true },
        ]}
        bands={[
          {
            name: "5-yr range",
            low: line((p) => p.normalMin),
            high: line((p) => p.normalMax),
          },
          ...(hasEnsemble
            ? [
                {
                  name: "Ensemble 10–90%",
                  low: line((p) => p.ensembleP10),
                  high: line((p) => p.ensembleP90),
                  colorIndex: 0,
                },
              ]
            : []),
        ]}
        unit={unit}
        decimals={spec.decimals}
        height={HEIGHT}
        ariaLabel={`${spec.name}: ten-day forecast and ensemble range against the five-year normal`}
      />
    </ChartCard>
  );
}

/** What the weather means for French demand: the demand model's latest forecasts and their
 * weather effect (the same forecast with normal temperatures, subtracted). */
async function DemandCard() {
  const latest = await attempt("demand forecast", getLatestLive("fr_power_demand"));
  const rows = (latest ?? []).filter((f) => typeof f.inputs.weather_effect === "number");
  const { unit, factor } = displayUnit("MW");
  return (
    <Card>
      <CardContent className="space-y-3">
        <h2 className="text-base font-semibold">What does it mean for French demand?</h2>
        <p className="text-xs text-muted-foreground">
          The latest live forecast (issued {rows[0] ? formatDate(rows[0].issuedAt) : "—"}) of the{" "}
          <Link
            href="/forecasts/fr_power_demand"
            className="text-primary underline underline-offset-2"
          >
            French demand model
          </Link>
          , and its weather effect: the forecast minus the same forecast with normal temperatures.
          The model corrects the temperature forecast for its recent bias, so its weather effect can
          differ slightly from the raw gaps above.
        </p>
        {latest === null ? (
          <p className="text-sm text-negative">The demand forecast could not be loaded.</p>
        ) : rows.length === 0 ? (
          <p className="text-sm text-text-secondary">
            No demand forecast with a weather effect yet.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[360px] text-sm">
              <thead className="text-left text-xs text-muted-foreground">
                <tr>
                  <th className="py-1 pr-3 font-medium">Day</th>
                  <th className="py-1 pr-3 text-right font-medium">Demand ({unit})</th>
                  <th className="py-1 text-right font-medium">Weather effect ({unit})</th>
                </tr>
              </thead>
              <tbody className="divide-y tabular-nums">
                {rows.map((f) => (
                  <tr key={f.targetTs}>
                    <td className="py-1 pr-3">{formatDate(f.targetTs)}</td>
                    <td className="py-1 pr-3 text-right">{formatNumber(f.point * factor, 1)}</td>
                    <td className="py-1 text-right">
                      {formatChange((f.inputs.weather_effect as number) * factor, 1)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
