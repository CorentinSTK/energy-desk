import { ChartCard, type ChartSourceInfo } from "@/components/chart-card";
import { MultiLineChart } from "@/components/charts/multi-line-chart";
import type { TimeSeriesPoint } from "@/components/charts/options";
import type { ForecastEvaluation, ForecastRow, IntervalQuality } from "@/lib/data/forecasts";
import { formatDate, formatNumber } from "@/lib/format";
import { berlinHour, HOURLY_TIME_ZONE, hourlyTakeaway } from "@/lib/forecasts/hourly";

interface HourlyProfileProps {
  /** The latest live issue of the hourly model, any order; null when it failed to load. */
  rows: ForecastRow[] | null;
  evaluations: ForecastEvaluation[] | null;
  /** Stored interval quality of the hourly model (web.forecast_intervals). */
  intervals: IntervalQuality[] | null;
  unit: string;
  height: number;
}

const BENCHMARK_NAMES: Record<string, string> = {
  naive: "Tomorrow's price at the same hour",
  seasonal: "Same hour a week earlier",
};

/** The hourly forecast of the latest issue (ADR 0028) and its record against the hourly baselines. */
export function HourlyProfile({ rows, evaluations, intervals, unit, height }: HourlyProfileProps) {
  const sorted = [...(rows ?? [])].sort((a, b) => a.targetTs.localeCompare(b.targetTs));
  const line = (pick: (r: ForecastRow) => number | null): TimeSeriesPoint[] =>
    sorted.flatMap((r) => {
      const v = pick(r);
      return v === null ? [] : [[r.targetTs, v] as TimeSeriesPoint];
    });
  const realised = line((r) => r.realised);
  const hasInterval = sorted.some((r) => r.lo90 !== null);
  const records = (evaluations ?? []).filter((e) => e.benchmark in BENCHMARK_NAMES);
  const info: ChartSourceInfo = {
    source: "Energy Desk model on SMARD prices (Bundesnetzagentur | SMARD.de, CC BY 4.0)",
    unit,
    lastObservation: sorted[0]?.issuedAt,
  };
  const status =
    rows === null ? "error" : sorted.length === 0 && records.length === 0 ? "empty" : "ready";

  return (
    <ChartCard
      title="What will each hour cost?"
      takeaway={hourlyTakeaway(sorted, unit)}
      method={
        <>
          <p className="font-medium text-foreground">How it is computed</p>
          <p>
            Each hour is the daily model&apos;s base price for the day plus a forecast of that
            hour&apos;s gap from the daily mean, from gradient-boosted trees on the hour, weekday,
            holidays, season, the hourly wind and sunshine forecast for Germany, tomorrow&apos;s
            known hourly prices and the average shape of the same weekday over the last four weeks.
            Refitted monthly. Hours are in Berlin time.
          </p>
          <p>
            The shaded band is a 90% interval per hour, from that hour&apos;s errors over the past
            year (split-conformal). The record compares the mean absolute error over each day&apos;s
            24 hours with the baselines, with a Diebold-Mariano test on those daily errors, since
            the hours of one day share their errors.
          </p>
          <p className="font-medium text-foreground">Caveats</p>
          <p>
            Days with a clock change (23 or 25 hours) are not forecast. Since October 2025 the
            auction prices quarter-hours; SMARD publishes the hourly averages used here.
          </p>
        </>
      }
      info={info}
      status={status}
      height={sorted.length > 0 ? height : 0}
    >
      {sorted.length === 0 && (
        <p className="text-sm text-text-secondary">
          No live hourly forecast yet: they are issued each evening with the daily forecast. The
          record below is the walk-forward backtest.
        </p>
      )}
      {sorted.length > 0 && (
        <MultiLineChart
          series={[
            { name: "Forecast", data: line((r) => r.point), colorIndex: 0 },
            {
              name: "Tomorrow at the same hour",
              data: line((r) => r.naive),
              colorIndex: 6,
              dashed: true,
            },
            ...(realised.length > 0 ? [{ name: "Realised", data: realised, colorIndex: 1 }] : []),
          ]}
          bands={
            hasInterval
              ? [
                  {
                    name: "90% interval",
                    low: line((r) => r.lo90),
                    high: line((r) => r.hi90),
                    colorIndex: 0,
                  },
                ]
              : undefined
          }
          timeZone={HOURLY_TIME_ZONE}
          unit={unit}
          decimals={0}
          height={height}
          ariaLabel={`Hourly day-ahead price forecast for ${sorted[0] ? formatDate(sorted[0].targetTs) : "the target day"}, from ${sorted[0] ? berlinHour(sorted[0].targetTs) : ""}`}
        />
      )}
      {records.length > 0 && (
        <div className="mt-3 overflow-x-auto">
          <table className="w-full min-w-[520px] text-sm">
            <thead className="text-left text-xs text-muted-foreground">
              <tr>
                <th className="py-1 pr-3 font-medium">Against</th>
                <th className="py-1 pr-3 font-medium">Record</th>
                <th className="py-1 pr-3 text-right font-medium">Days</th>
                <th className="py-1 pr-3 text-right font-medium">Hourly error ({unit})</th>
                <th className="py-1 pr-3 text-right font-medium">Skill</th>
                <th className="py-1 text-right font-medium">p-value</th>
              </tr>
            </thead>
            <tbody className="divide-y tabular-nums">
              {records.map((e) => (
                <tr key={`${e.kind}-${e.benchmark}`}>
                  <td className="py-1 pr-3">{BENCHMARK_NAMES[e.benchmark]}</td>
                  <td className="py-1 pr-3">{e.kind === "live" ? "Live" : "Backtest"}</td>
                  <td className="py-1 pr-3 text-right">{e.n}</td>
                  <td className="py-1 pr-3 text-right">
                    {formatNumber(e.maeModel, 1)} vs {formatNumber(e.maeBenchmark, 1)}
                  </td>
                  <td className="py-1 pr-3 text-right">
                    {e.skill === null ? "—" : `${formatNumber(e.skill * 100, 0)}%`}
                  </td>
                  <td className="py-1 text-right">
                    {e.pValue === null
                      ? "—"
                      : e.pValue < 0.001
                        ? "< 0.001"
                        : formatNumber(e.pValue, 3)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {(intervals ?? []).length > 0 && (
        <p className="mt-2 text-xs text-muted-foreground">
          {(intervals ?? [])
            .map(
              (q) =>
                `${q.kind === "live" ? "Live" : "Backtest"}: the 90% intervals covered ${formatNumber(q.coverage90 * 100, 1)}% of ${formatNumber(q.n, 0)} hours`,
            )
            .join("; ")}
          .
        </p>
      )}
    </ChartCard>
  );
}
