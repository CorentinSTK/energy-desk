import { Card, CardContent } from "@/components/ui/card";
import type { ForecastEvaluation, IntervalQuality } from "@/lib/data/forecasts";
import { formatChange, formatNumber } from "@/lib/format";
import {
  benchmarkLabel,
  formatPValue,
  MIN_PAIRS,
  significance,
  type SignificanceVerdict,
  VERDICT_TEXT,
} from "@/lib/forecasts/significance";
import { cn } from "@/lib/utils";

const VERDICT_CLASS: Record<SignificanceVerdict, string> = {
  better: "text-positive",
  worse: "text-negative",
  "no-difference": "text-text-secondary",
  "too-few": "text-muted-foreground",
};

const kindLabel = (kind: string, version: string) =>
  `${kind === "live" ? "Live" : "Backtest"} (v${version})`;

function plural(n: number, unit: string): string {
  return `${n} ${unit}${n > 1 ? "s" : ""}`;
}

/**
 * Is the model's gain over each benchmark statistically significant? Diebold-Mariano tests and
 * interval quality, as computed by the worker and web.forecast_intervals (ADR 0018).
 */
export function SignificanceCard({
  evaluations,
  intervals,
  horizonUnit,
  unit,
  factor,
  decimals,
  benchmarkNames,
}: {
  evaluations: ForecastEvaluation[] | null;
  intervals: IntervalQuality[] | null;
  horizonUnit: string;
  unit: string;
  factor: number;
  decimals: number;
  benchmarkNames?: Record<string, string>;
}) {
  return (
    <Card>
      <CardContent className="space-y-4">
        <div className="space-y-1">
          <h2 className="text-base font-semibold">Is the gain statistically significant?</h2>
          <p className="text-xs text-muted-foreground">
            Diebold-Mariano test on absolute errors, with the Harvey-Leybourne-Newbold small-sample
            correction and a variance allowing for the overlap of multi-step errors. p is the
            one-sided probability of seeing this gain if the model were no more accurate than the
            benchmark; &quot;significantly better&quot; needs p &lt; 0.05 and at least {MIN_PAIRS}{" "}
            paired forecasts.
          </p>
        </div>
        {evaluations === null ? (
          <p className="text-sm text-negative">Tests could not be loaded.</p>
        ) : evaluations.length === 0 ? (
          <p className="text-sm text-text-secondary">No tests yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[680px] text-sm">
              <thead className="text-left text-xs text-muted-foreground">
                <tr>
                  <th className="py-1 pr-3 font-medium">Kind</th>
                  <th className="py-1 pr-3 font-medium">Horizon</th>
                  <th className="py-1 pr-3 font-medium">Against</th>
                  <th className="py-1 pr-3 text-right font-medium">Pairs</th>
                  <th className="py-1 pr-3 text-right font-medium">Skill</th>
                  <th className="py-1 pr-3 text-right font-medium">DM</th>
                  <th className="py-1 pr-3 text-right font-medium">p</th>
                  <th className="py-1 font-medium">Verdict</th>
                </tr>
              </thead>
              <tbody className="divide-y tabular-nums">
                {evaluations.map((e) => {
                  const v = significance(e.n, e.pValue, e.skill);
                  return (
                    <tr key={`${e.kind}-${e.version}-${e.horizon}-${e.benchmark}`}>
                      <td className="py-1 pr-3">{kindLabel(e.kind, e.version)}</td>
                      <td className="py-1 pr-3">{plural(e.horizon, horizonUnit)}</td>
                      <td className="py-1 pr-3">{benchmarkLabel(e.benchmark, benchmarkNames)}</td>
                      <td className="py-1 pr-3 text-right">{formatNumber(e.n, 0)}</td>
                      <td className="py-1 pr-3 text-right">
                        {e.skill === null ? "—" : `${formatChange(e.skill * 100, 0)}%`}
                      </td>
                      <td className="py-1 pr-3 text-right">
                        {e.dmStat === null ? "—" : formatNumber(e.dmStat, 2)}
                      </td>
                      <td className="py-1 pr-3 text-right">{formatPValue(e.pValue)}</td>
                      <td className={cn("py-1", VERDICT_CLASS[v])}>{VERDICT_TEXT[v]}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}

        <div className="space-y-1">
          <h3 className="text-sm font-medium">Are the 90% intervals honest?</h3>
          <p className="text-xs text-muted-foreground">
            Coverage should be close to 90%. The interval score adds 20 × the distance of each miss
            to the width, so narrow intervals that often miss score badly; lower is better ({unit}).
          </p>
        </div>
        {intervals === null ? (
          <p className="text-sm text-negative">Interval quality could not be loaded.</p>
        ) : intervals.length === 0 ? (
          <p className="text-sm text-text-secondary">No scored intervals yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[520px] text-sm">
              <thead className="text-left text-xs text-muted-foreground">
                <tr>
                  <th className="py-1 pr-3 font-medium">Kind</th>
                  <th className="py-1 pr-3 font-medium">Horizon</th>
                  <th className="py-1 pr-3 text-right font-medium">Scored</th>
                  <th className="py-1 pr-3 text-right font-medium">Coverage</th>
                  <th className="py-1 pr-3 text-right font-medium">Mean width</th>
                  <th className="py-1 text-right font-medium">Interval score</th>
                </tr>
              </thead>
              <tbody className="divide-y tabular-nums">
                {intervals.map((q) => (
                  <tr key={`${q.kind}-${q.version}-${q.horizon}`}>
                    <td className="py-1 pr-3">{kindLabel(q.kind, q.version)}</td>
                    <td className="py-1 pr-3">{plural(q.horizon, horizonUnit)}</td>
                    <td className="py-1 pr-3 text-right">{formatNumber(q.n, 0)}</td>
                    <td className="py-1 pr-3 text-right">{formatNumber(q.coverage90 * 100, 0)}%</td>
                    <td className="py-1 pr-3 text-right">
                      {formatNumber(q.meanWidth * factor, decimals)}
                    </td>
                    <td className="py-1 text-right">
                      {formatNumber(q.intervalScore * factor, decimals)}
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
