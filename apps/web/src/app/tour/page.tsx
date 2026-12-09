import { ArrowUpRight } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";

import { Card, CardContent } from "@/components/ui/card";
import { REPO_URL } from "@/lib/site";

export const metadata: Metadata = {
  title: "Start here — Energy Desk",
  description:
    "A two-minute tour of Energy Desk: the morning screen, the weather, the forecast models and how they are tested, the research lab and the method audit.",
};

interface Stop {
  href: string;
  title: string;
  look: string;
  shows: string;
}

/** The tour states no figures: every number lives on the page it links to, with its source. */
const STOPS: Stop[] = [
  {
    href: "/today",
    title: "The morning screen",
    look: "What moved unusually since the last publication, ranked across every official series by how far the latest change and level sit from their own history.",
    shows:
      "A data pipeline over many free sources, with freshness, units and sources checked before anything is ranked.",
  },
  {
    href: "/outlook",
    title: "The weather a desk reads first",
    look: "Ten days of French temperature and German wind and sunshine against their five-year normal, with the ECMWF ensemble's range, and what the cold means for French demand.",
    shows:
      "Fundamentals first: weather drives demand and renewables, and the uncertainty of the forecast is shown, not hidden.",
  },
  {
    href: "/forecasts/de_lu_da_price",
    title: "A day-ahead price model, tested honestly",
    look: "The German day-ahead price forecast: issued before the auction, stored unchanged, scored every day against the naive and seasonal baselines and against earlier versions.",
    shows:
      "Walk-forward backtests on the weather forecasts available at the time, Diebold-Mariano tests, calibrated 90% intervals, and settings chosen inside the walk-forward rather than on the test period.",
  },
  {
    href: "/markets/gas",
    title: "Market context",
    look: "EU gas storage against its five-year range and the filling target, then LNG, flows and prices on the neighbouring tabs.",
    shows:
      "Each chart answers one question a desk asks, with a one-line takeaway, its method and its source.",
  },
  {
    href: "/lab",
    title: "The research lab",
    look: "Backtest a simple rule on a spread with transaction costs, a tuning period and a separate control period, and the probability that the Sharpe ratio is above zero.",
    shows: "Tools that make overfitting visible instead of rewarding it.",
  },
  {
    href: "/methodology",
    title: "Methods, and what failed",
    look: 'How each number is computed, the audit of every statistical method (for example, price changes are fat-tailed, so a z-score is a scale, not a probability), and, on the Forecasts page, the US crude stocks model that never beat "no change" and was retired.',
    shows: "Assumptions are tested and failures stay on the record.",
  },
];

export default function TourPage() {
  return (
    <main className="mx-auto w-full max-w-4xl space-y-8 px-4 py-8">
      <header className="space-y-2">
        <p className="text-xs font-medium tracking-[0.14em] text-primary uppercase">Start here</p>
        <h1 className="text-3xl font-semibold tracking-tight">A two-minute tour</h1>
        <p className="text-text-secondary">
          Six stops, in the order a desk reads the morning. Each says what to look at and what it
          shows about how the site is built. Every number is on the linked page, with its source.
        </p>
      </header>

      <ol className="space-y-4">
        {STOPS.map((stop, i) => (
          <li key={stop.href}>
            <Card>
              <CardContent className="space-y-2">
                <div className="flex items-baseline justify-between gap-4">
                  <h2 className="text-lg font-semibold">
                    <span className="mr-2 text-muted-foreground tabular-nums">{i + 1}.</span>
                    {stop.title}
                  </h2>
                  <Link
                    href={stop.href}
                    className="inline-flex shrink-0 items-center gap-1 text-sm text-primary underline underline-offset-2"
                  >
                    Open
                    <ArrowUpRight className="size-3.5" aria-hidden />
                  </Link>
                </div>
                <p className="leading-relaxed text-text-secondary">
                  <span className="text-foreground">Look at: </span>
                  {stop.look}
                </p>
                <p className="leading-relaxed text-text-secondary">
                  <span className="text-foreground">It shows: </span>
                  {stop.shows}
                </p>
              </CardContent>
            </Card>
          </li>
        ))}
      </ol>

      <p className="text-sm text-text-secondary">
        More on the project, its limits and its author on the{" "}
        <Link href="/about" className="text-primary underline underline-offset-2">
          about page
        </Link>
        ; the{" "}
        <a
          href={REPO_URL}
          className="text-primary underline underline-offset-2"
          rel="noreferrer"
          target="_blank"
        >
          source code
        </a>{" "}
        and the decision records are public.
      </p>
    </main>
  );
}
