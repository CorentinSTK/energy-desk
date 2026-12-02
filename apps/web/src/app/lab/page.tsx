import type { Metadata } from "next";
import Link from "next/link";

import { Card, CardContent } from "@/components/ui/card";
import { PRESETS } from "@/lib/lab/rules";

export const metadata: Metadata = {
  title: "Lab — Energy Desk",
  description:
    "A rule backtester on the site's official series, with costs, next-day execution and a control period.",
};

export default function LabPage() {
  return (
    <main className="mx-auto w-full max-w-4xl space-y-6 px-4 py-8">
      <div className="max-w-3xl space-y-2">
        <h1 className="text-3xl font-semibold tracking-tight">Lab</h1>
        <p className="text-text-secondary">
          A rule backtester on the site&apos;s official series. It shows what a simple idea would
          have done and how fragile the answer is: costs, drawdowns, number of trades, a control
          period you did not tune on. It is not trading advice.
        </p>
      </div>
      <Card>
        <CardContent className="space-y-3">
          <h2 className="text-base font-semibold">
            <Link href="/lab/backtest" className="hover:underline">
              Rule backtester
            </Link>
          </h2>
          <p className="text-sm text-text-secondary">
            Trade a price or spread with entry and exit rules on a signal: thresholds, z-scores,
            percentiles, moving averages, stocks against their seasonal norm. Decisions are executed
            the day after the signal, costs are subtracted, and results are split into a tuning
            period and a control period.
          </p>
          <ul className="space-y-1 text-sm">
            {PRESETS.map((p) => (
              <li key={p.id}>
                <Link
                  href={`/lab/backtest?preset=${p.id}`}
                  className="text-primary underline underline-offset-2"
                >
                  {p.label}
                </Link>
              </li>
            ))}
          </ul>
        </CardContent>
      </Card>
      <div className="rounded-lg border border-warning/50 bg-warning/5 p-4 text-sm">
        <p className="font-medium">Read results as a test, not a discovery</p>
        <p className="mt-1 text-text-secondary">
          Trying many rules and keeping the best one is data mining: with twenty variants tested,
          one will look good by chance alone. Choose the settings on the tuning period only, judge
          them once on the control period, and expect the control result to be worse. The three
          presets are examples of the method, chosen before looking at their results; one of them
          loses money.
        </p>
      </div>
      <p className="text-sm text-muted-foreground">
        Series with short or unofficial histories (futures calendar spreads from October 2026, the
        continuous TTF front month whose contract rolls distort P&amp;L) are not offered. For spot
        spreads, the P&amp;L measures a signal, not something one can hold.
      </p>
    </main>
  );
}
