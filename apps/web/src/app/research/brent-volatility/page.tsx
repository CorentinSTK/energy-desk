import type { Metadata } from "next";
import Link from "next/link";
import type { ReactNode } from "react";

import { ChartCard, type ChartSourceInfo } from "@/components/chart-card";
import { MultiLineChart } from "@/components/charts/multi-line-chart";
import type { TimeSeriesPoint } from "@/components/charts/options";
import { formatDate, formatNumber } from "@/lib/format";
import { BRENT_VOL, VOL_MODEL_NAMES, type VolModel, verdictVsHar } from "@/lib/research/brent-vol";
import { noteBySlug } from "@/lib/research/notes";
import { ADR_URL, AUTHOR, REPO_URL } from "@/lib/site";

const NOTE = noteBySlug("brent-volatility")!;
const LINK = "text-primary underline underline-offset-2";
const HEIGHT = 300;

export const metadata: Metadata = {
  title: `${NOTE.title} — Energy Desk`,
  description: NOTE.summary,
};

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="space-y-3">
      <h2 className="text-lg font-semibold">{title}</h2>
      <div className="space-y-3 leading-relaxed text-text-secondary">{children}</div>
    </section>
  );
}

const summary = BRENT_VOL.summary as {
  model: VolModel;
  qlike: number;
  volMae: number;
  volMax: number;
  dmVsHar: number | null;
  pVsHar: number | null;
}[];
const byModel = (m: VolModel) => summary.find((s) => s.model === m)!;
const pText = (p: number | null) =>
  p === null
    ? "—"
    : p < 0.001 || p > 0.999
      ? p < 0.5
        ? "< 0.001"
        : "> 0.999"
      : formatNumber(p, 3);

const INFO: ChartSourceInfo = {
  source: "Energy Desk models on EIA Brent spot (RBRTE) daily closes",
  unit: "% annualised",
  lastObservation: BRENT_VOL.lastDay,
};

export default function BrentVolatilityNote() {
  const line = (key: "realised" | "garch" | "har" | "boosting"): TimeSeriesPoint[] =>
    BRENT_VOL.chart.map((p) => [p.date, p[key]]);
  const yearLine = (m: VolModel): TimeSeriesPoint[] =>
    BRENT_VOL.byYear.map((y) => [`${y.year}-07-01`, y[m]]);
  const har = byModel("har");
  const boosting = byModel("boosting");

  return (
    <main className="mx-auto w-full max-w-4xl space-y-10 px-4 py-8">
      <header className="space-y-2">
        <p className="text-sm">
          <Link href="/research" className="text-muted-foreground hover:underline">
            ← Research
          </Link>
        </p>
        <p className="text-xs text-muted-foreground">
          {NOTE.kind} · {formatDate(NOTE.published)} · {AUTHOR.name}
        </p>
        <h1 className="text-3xl font-semibold tracking-tight">{NOTE.title}</h1>
        <p className="text-lg text-text-secondary">{NOTE.subtitle}</p>
      </header>

      <Section title="The answer">
        <p>
          Not on free daily data. Over {formatNumber(BRENT_VOL.days, 0)} trading days (
          {formatDate(BRENT_VOL.firstDay)} – {formatDate(BRENT_VOL.lastDay)}), no model beats the
          classic HAR significantly. A gradient-boosting model does significantly worse (QLIKE{" "}
          {formatNumber(boosting.qlike, 3)} against {formatNumber(har.qlike, 3)}), letting boosting
          correct the HAR&apos;s errors changes nothing, and GARCH and exponential smoothing tie
          with HAR.
        </p>
        <p>
          That is the expected result for a quant, and worth showing: volatility is persistent, a
          three-term linear model captures most of that persistence, and with a noisy target the
          extra flexibility of trees mostly fits noise.
        </p>
      </Section>

      <Section title="1. Why volatility, not the price">
        <p>
          A model of the Brent price from public data does not beat &quot;no change&quot;: the
          futures market already prices public information (this site&apos;s own US crude stocks
          model failed the same way and was{" "}
          <Link href="/forecasts/us_crude_stocks" className={LINK}>
            retired
          </Link>
          ). Volatility is different: calm and turbulent periods cluster, so next week&apos;s
          volatility is partly known today. It is what risk limits, margining and option prices
          depend on.
        </p>
      </Section>

      <Section title="2. Data, target and loss">
        <p>
          Daily Brent spot closes from the EIA (series RBRTE, the only free official daily Brent
          price), log returns in %. The target on each day is the realised variance of the next{" "}
          {BRENT_VOL.horizonDays} trading days: the sum of their squared daily returns. Without
          intraday prices this proxy is noisy, so forecasts are compared with the QLIKE loss
          (Patton, 2011), which ranks forecasts correctly even when the target is a noisy measure of
          the true variance, and penalises under-estimating risk more than over-estimating it.
          Differences are tested with Diebold-Mariano (Harvey-Leybourne-Newbold correction, and a
          variance that allows for the overlap of the five-day targets).
        </p>
        <p>
          Walk-forward: every model is refitted at the start of each year on the previous fifteen
          years, using only targets complete before that year; nothing is tuned on the test years.
        </p>
      </Section>

      <Section title="3. Seven models">
        <ul className="list-disc space-y-1 pl-5">
          <li>
            <span className="text-foreground">Naive:</span> last week&apos;s realised variance.
          </li>
          <li>
            <span className="text-foreground">EWMA:</span> RiskMetrics exponential smoothing of
            squared returns.
          </li>
          <li>
            <span className="text-foreground">GARCH(1,1):</span> maximum likelihood, the five-day
            sum of its mean-reverting variance path.
          </li>
          <li>
            <span className="text-foreground">HAR:</span> next week&apos;s log variance on the log
            variances of the last day, week and month (Corsi, 2009).
          </li>
          <li>
            <span className="text-foreground">HAR with leverage:</span> HAR plus recent negative
            returns, since falls raise volatility more than rises.
          </li>
          <li>
            <span className="text-foreground">Gradient boosting:</span> trees on the HAR inputs, the
            three-month variance, the latest return and its negative part.
          </li>
          <li>
            <span className="text-foreground">Hybrid:</span> HAR, then shallow, heavily regularised
            boosting on the HAR&apos;s errors.
          </li>
        </ul>
      </Section>

      <Section title="4. Results">
        <div className="overflow-x-auto rounded-lg border">
          <table className="w-full min-w-[640px] text-sm">
            <thead className="bg-muted/50 text-left text-xs text-muted-foreground">
              <tr>
                <th className="px-3 py-2 font-medium">Model</th>
                <th className="px-3 py-2 text-right font-medium">QLIKE</th>
                <th className="px-3 py-2 text-right font-medium">Vol error (pts)</th>
                <th className="px-3 py-2 text-right font-medium">p vs HAR</th>
                <th className="px-3 py-2 font-medium">Verdict</th>
              </tr>
            </thead>
            <tbody className="divide-y tabular-nums">
              {summary.map((s) => (
                <tr key={s.model} className={s.model === "har" ? "bg-muted/30" : undefined}>
                  <td className="px-3 py-2 text-foreground">{VOL_MODEL_NAMES[s.model]}</td>
                  <td className="px-3 py-2 text-right">{formatNumber(s.qlike, 3)}</td>
                  <td className="px-3 py-2 text-right">{formatNumber(s.volMae, 1)}</td>
                  <td className="px-3 py-2 text-right">{pText(s.pVsHar)}</td>
                  <td className="px-3 py-2">{verdictVsHar(s.pVsHar)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="text-sm">
          QLIKE: lower is better. Vol error: mean absolute error of the forecast in annualised
          volatility points, the unit a desk quotes. p vs HAR: one-sided Diebold-Mariano probability
          that the model is no better than HAR; above 0.95 the model is significantly worse. Seven
          models were compared, so one result near 0.05 could be luck.
        </p>

        <ChartCard
          title="Forecast against realised volatility, next five trading days"
          takeaway={`Forecasts and outcome in annualised %, one point a week since ${formatDate(BRENT_VOL.chart[0]?.date)}.`}
          method={
            <p>
              Each point is a forecast made at the close of the date shown for the next five trading
              days, and the volatility those days had; the realised line is noisy because five daily
              returns measure volatility loosely.
            </p>
          }
          info={INFO}
          height={HEIGHT}
        >
          <MultiLineChart
            series={[
              { name: "Realised", data: line("realised"), colorIndex: 6 },
              { name: "HAR", data: line("har"), colorIndex: 0 },
              { name: "GARCH", data: line("garch"), colorIndex: 2, dashed: true },
              { name: "Gradient boosting", data: line("boosting"), colorIndex: 1 },
            ]}
            unit="%"
            decimals={0}
            height={HEIGHT}
            ariaLabel="Brent volatility forecasts of HAR, GARCH and gradient boosting against the realised volatility"
          />
        </ChartCard>

        <ChartCard
          title="Is one year driving the result?"
          takeaway="Mean QLIKE loss per year: lower is better."
          method={
            <p>
              The same losses as the table, averaged by calendar year, to check that the ranking is
              not the work of one crisis.
            </p>
          }
          info={{ ...INFO, unit: "QLIKE" }}
          height={HEIGHT}
        >
          <MultiLineChart
            series={[
              { name: "HAR", data: yearLine("har"), colorIndex: 0 },
              { name: "GARCH", data: yearLine("garch"), colorIndex: 2, dashed: true },
              { name: "Gradient boosting", data: yearLine("boosting"), colorIndex: 1 },
            ]}
            unit=""
            decimals={2}
            height={HEIGHT}
            ariaLabel="Mean QLIKE loss by year for HAR, GARCH and gradient boosting"
          />
        </ChartCard>
      </Section>

      <Section title="5. Why the machine-learning model loses">
        <p>
          The target is five squared returns: most of its variation is noise around the true
          variance. A flexible model fits part of that noise, and the yearly refits give it few
          independent volatility regimes to learn from. HAR has four coefficients and encodes the
          one fact that matters most, persistence at several horizons; GARCH and EWMA encode the
          same fact differently and tie with it. The hybrid is the cleanest test: boosting found no
          structure left in the HAR&apos;s errors that held out of sample.
        </p>
        <p>
          The leverage term lowers the average loss, but not significantly, and it is unstable:
          after a few very large falls its forecast reached{" "}
          {formatNumber(byModel("har_l").volMax, 0)}% annualised, against a highest realised
          volatility of {formatNumber(BRENT_VOL.realisedVolMax, 0)}% and{" "}
          {formatNumber(har.volMax, 0)}% for HAR. A risk system would not accept that without a cap.
        </p>
      </Section>

      <Section title="6. What would change the answer">
        <ul className="list-disc space-y-1 pl-5">
          <li>
            Intraday prices: realised variance from five-minute returns is a far less noisy target,
            and the literature finds gains for richer models only then.
          </li>
          <li>
            Implied volatility (the options market&apos;s own forecast): usually the strongest
            single input, but not available as free official data.
          </li>
          <li>
            Event inputs: OPEC meetings, inventory reports and geopolitical headlines, which explain
            the largest jumps.
          </li>
        </ul>
      </Section>

      <Section title="Limitations">
        <p>
          The EIA spot price is an assessment published with a delay of about a week, so this is a
          research comparison, not a live forecast. One series, one horizon. Results come from a
          script in the repository (<code>worker/scripts/research_brent_vol.py</code>), rerun on new
          data; the decision is recorded in an{" "}
          <a href={ADR_URL} className={LINK} rel="noreferrer" target="_blank">
            architecture decision record
          </a>{" "}
          (0029), and the code is{" "}
          <a href={REPO_URL} className={LINK} rel="noreferrer" target="_blank">
            public
          </a>
          . Results generated on {formatDate(BRENT_VOL.generatedAt)}.
        </p>
      </Section>
    </main>
  );
}
