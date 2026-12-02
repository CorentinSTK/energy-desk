import { Card, CardContent } from "@/components/ui/card";
import type { ForecastRow } from "@/lib/data/forecasts";
import { formatNumber } from "@/lib/format";
import { monitor, type MonitorStatus, WINDOW } from "@/lib/forecasts/monitoring";
import { cn } from "@/lib/utils";

const TEXT: Record<MonitorStatus, string> = {
  "in-line": "In line with the backtest",
  worse: "Worse than the backtest: check the inputs and the model",
  better: "Better than the backtest's usual range",
  "too-few": `Not enough scored live forecasts yet (needs ${WINDOW})`,
};

const CLASS: Record<MonitorStatus, string> = {
  "in-line": "text-positive",
  worse: "text-negative",
  better: "text-positive",
  "too-few": "text-muted-foreground",
};

/** Live monitoring: rolling live error against the backtest's range for the same measure. */
export function MonitorCard({
  backtest,
  live,
  unit,
  factor,
  decimals,
  horizonLabel,
}: {
  backtest: ForecastRow[] | null;
  live: ForecastRow[] | null;
  unit: string;
  factor: number;
  decimals: number;
  horizonLabel: string;
}) {
  const m = backtest && live ? monitor(backtest, live) : null;
  return (
    <Card>
      <CardContent className="space-y-2">
        <h2 className="text-base font-semibold">Is it still performing like its backtest?</h2>
        <p className="text-xs text-muted-foreground">
          Mean absolute error of the last {WINDOW} scored live forecasts ({horizonLabel}), against
          the 5th–95th percentile range of the same rolling measure over the backtest. A model whose
          live error leaves that range has drifted or lost an input.
        </p>
        {m === null ? (
          <p className="text-sm text-negative">Forecasts could not be loaded.</p>
        ) : (
          <dl className="grid gap-x-6 gap-y-1 text-sm sm:grid-cols-3">
            <div>
              <dt className="text-xs text-muted-foreground">Live, last {WINDOW}</dt>
              <dd className="font-mono tabular-nums">
                {m.liveMae === null ? "—" : `${formatNumber(m.liveMae * factor, decimals)} ${unit}`}
              </dd>
            </div>
            <div>
              <dt className="text-xs text-muted-foreground">Backtest range</dt>
              <dd className="font-mono tabular-nums">
                {m.band === null
                  ? "—"
                  : `${formatNumber(m.band[0] * factor, decimals)}–${formatNumber(m.band[1] * factor, decimals)} ${unit}`}
              </dd>
            </div>
            <div>
              <dt className="text-xs text-muted-foreground">Status</dt>
              <dd className={cn("font-medium", CLASS[m.status])}>{TEXT[m.status]}</dd>
            </div>
          </dl>
        )}
      </CardContent>
    </Card>
  );
}
