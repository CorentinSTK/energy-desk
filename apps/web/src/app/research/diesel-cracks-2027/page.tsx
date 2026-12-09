import type { Metadata } from "next";
import { cacheLife } from "next/cache";
import Link from "next/link";
import { type ReactNode, Suspense } from "react";

import { ChartCardSkeleton } from "@/components/loading-skeletons";
import { LinesCard } from "@/components/markets/lines-card";
import { Card, CardContent } from "@/components/ui/card";
import { isDatabaseConfigured } from "@/lib/data/db";
import { attempt, loadContext, type PageContext } from "@/lib/data/page-context";
import { getSnapshots } from "@/lib/data/snapshot";
import { formatDate, formatNumber } from "@/lib/format";
import { noteBySlug } from "@/lib/research/notes";
import { AUTHOR } from "@/lib/site";

const NOTE = noteBySlug("diesel-cracks-2027")!;
const LINK = "text-primary underline underline-offset-2";
const CRACK = "eia.crack_ulsd_nyh_brent";
const BRENT = "eia.brent_spot";
const STOCKS = "eia.us_distillate_stocks";
const UTILISATION = "eia.us_refinery_utilisation";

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

function Levels({ rows }: { rows: [string, string][] }) {
  return (
    <div className="overflow-x-auto rounded-lg border">
      <table className="w-full min-w-[420px] text-sm">
        <tbody className="divide-y">
          {rows.map(([label, value]) => (
            <tr key={label}>
              <td className="px-3 py-1.5 text-text-secondary">{label}</td>
              <td className="px-3 py-1.5 text-right font-mono tabular-nums">{value}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function DieselCracksNote() {
  return (
    <main className="mx-auto w-full max-w-4xl space-y-10 px-4 py-8">
      <header className="space-y-3">
        <p className="text-sm">
          <Link href="/research" className={LINK}>
            Research
          </Link>{" "}
          <span className="text-muted-foreground">· {NOTE.kind}</span>
        </p>
        <h1 className="text-3xl font-semibold tracking-tight">{NOTE.title}</h1>
        <p className="text-lg text-text-secondary">{NOTE.subtitle}</p>
        <p className="text-sm text-muted-foreground">
          {AUTHOR.name} · {formatDate(NOTE.published)} · updated {formatDate(NOTE.updated)} ·
          status: <span className="font-medium text-foreground">{NOTE.status}</span>
        </p>
      </header>

      <Card className="border-primary/40">
        <CardContent className="space-y-2">
          <p className="font-semibold">
            Recommendation: no position at today&apos;s levels. Conditional long Q2–Q3 2027 ICE
            Gasoil/Brent crack on a washout to $42–45/bbl.
          </p>
          <p className="text-sm text-text-secondary">
            My fundamental view is long distillates against crude. The curve already prices most of
            it, plus a geopolitical premium that even J.P. Morgan says it cannot model. The edge is
            in the entry: buy when a headline wipes out the premium while the physical deficit is
            still there.
          </p>
        </CardContent>
      </Card>

      <Section title="1. The bottleneck has moved from crude to refining">
        <p>
          Seven months after the near-closure of the Strait of Hormuz (2 March 2026), crude supply
          has largely come back but refined products have not. J.P. Morgan tracked Middle East crude
          exports at 98 % of pre-war levels on 30 September, against 58 % for refined products.
          Crude fields restart in weeks; damaged refineries, export bans and product logistics take
          much longer. Chinese refiners had suspended October product exports, and US refineries
          were entering autumn maintenance with no spare capacity.
        </p>
        <p>
          2022 is the closest analogue: when Russian product exports were lost, Brent fell 22 %
          between the second and fourth quarters while the NWE diesel crack rose. Fitting the data
          shows the 2022 shock itself decayed fast (half-life about 3 months); the crack stayed high
          because its equilibrium moved up, from about $17 before 2020 to about $29 after 2022.
        </p>
        <p>
          The thesis is diesel only: J.P. Morgan sees about 70 % of China&apos;s gasoline demand
          loss as permanent (EVs, electrification), so a long gasoline crack would run against the
          structural view.
        </p>
      </Section>

      <Section title="2. The curve already knows">
        <p>
          On 7 October the ICE Gasoil/Brent crack strip fell from about $81/bbl (October 2026) to
          $58.5 for Q2–Q3 2027 and about $40 for 2028. A first-order autoregressive model of the
          monthly NWE diesel crack, fitted on 2008–2025 and on the post-2022 regime, projects the
          same Q2–Q3 2027 window at $36–45: a statistical normalisation scenario, not a fair value.
        </p>
        <p>
          Read as a mix of normalisation ($36–45) and a crisis regime like September 2026 ($84),
          $58.5 implies a 35–46 % probability that mid-2027 looks like the crisis. J.P. Morgan
          withdrew its baseline on 17 September (&quot;we simply don&apos;t know how to model the
          endgame&quot;). I have no edge on that probability either, so I neither fade it nor chase
          it.
        </p>
      </Section>

      <Section title="3. Two trades I reject at today's price">
        <p>
          <span className="font-medium text-foreground">Selling the 2027 crack</span> because it
          sits above the model: the gap is exactly what the model cannot see. It means selling
          escalation insurance (in crises the crack moves with Brent), paying negative carry, and
          trading against my own fundamentals.
        </p>
        <p>
          <span className="font-medium text-foreground">Buying it now</span> because the
          fundamentals are bullish: they are right, but already priced. Buying at $58.5 is a bet
          that the crisis probability is higher than 35–46 %, and I have no basis for it.
          Directional exposure without an edge is not a trade idea.
        </p>
      </Section>

      <Section title="4. The trade: buy the washout">
        <p>
          Twice in the data the crack fell sharply on headlines read as resolution, then recovered
          as the product shortage reasserted itself: $60.9 → $44.8 → $70.2 in 2022, $66.4 → $47.0 →
          $84.4 after the June 2026 ceasefire memorandum. Both troughs sat in the low-to-mid $40s.
          If a similar move takes the Q2–Q3 2027 strip to $42–45, the market prices little or no
          crisis premium and the fundamental thesis comes at close to normalisation value.
        </p>
        <Levels
          rows={[
            ["Q2–Q3 2027 crack on 7 October", "$58.5/bbl"],
            ["Normalisation scenario", "$36–45"],
            ["Crisis regime (September 2026 average)", "$84.4"],
            ["Entry zone (scaled in)", "$45 → $42"],
            ["Stop", "entry − $10"],
            ["Target (premium rebuilt)", "≈ $58"],
            ["Ratio, barrel-neutral", "4 gasoil : 3 Brent lots"],
          ]}
        />
        <p>
          Q2–Q3 2027 avoids the winter seasonality of the crack and most of what drives the prompt
          (the G7 diesel release, the Chinese export suspension, the hurricane). The thesis is
          wrong, and the position closes whatever its price, if Middle East product exports recover
          above 85 % of pre-war, China resumes product exports, distillate stocks return to their
          five-year average, or the damaged Gulf refineries are confirmed fully back online.
        </p>
      </Section>

      <Suspense fallback={<ChartCardSkeleton height={300} />}>
        <SinceThen />
      </Suspense>

      <Section title="6. How I would adjust the trade">
        <p>
          <span className="font-medium text-foreground">Keep the idea, keep the entry zone.</span>{" "}
          The thesis played out as written: crude normalised first, products did not. The entry zone
          is anchored on the normalisation value, which has not changed, so it stays at $42–45.
        </p>
        <p>
          <span className="font-medium text-foreground">
            Halve the size until the stocks indicator settles.
          </span>{" "}
          Two of the four exits are moving toward their thresholds: the US distillate stock deficit
          has narrowed with refineries running near capacity, and China has widened its export
          quotas. A washout now has a higher chance of being real, so the same stop deserves less
          risk.
        </p>
        <p>
          <span className="font-medium text-foreground">Add a cancel rule.</span> If US distillate
          stocks come within 3 % of their five-year average before the entry is reached, the idea is
          cancelled rather than entered: one exit would already be close to triggering on day one.
        </p>
        <p>
          <span className="font-medium text-foreground">Check the trigger on the right price.</span>{" "}
          The entry is defined on the 2027 strip, which is not public. The spot crack falling does
          not mean the strip reached $42–45: deferred contracts move less than spot, which was the
          note&apos;s main open question.
        </p>
      </Section>

      <Section title="Limitations">
        <ul className="list-disc space-y-1 pl-5">
          <li>
            The models are calibrated on NWE diesel cargoes against Dated Brent, while the trade
            settles on ICE Gasoil against Brent futures; the two differed by about $24 in October.
          </li>
          <li>
            Only two comparable product shocks exist (2022, 2026); the autoregressive model is
            linear with wide standard errors.
          </li>
          <li>
            Scenario values are anchors, not forecasts; the curve prices were indicative mids on one
            day; execution costs for 2027 strips were not assessed.
          </li>
          <li>
            J.P. Morgan views are quoted from its public website and press coverage, not from client
            research.
          </li>
        </ul>
      </Section>

      <Card>
        <CardContent className="space-y-2">
          <h2 className="text-base font-semibold">The full note</h2>
          <p className="text-sm text-text-secondary">
            The full version has the curve analysis month by month, the autoregressive scenarios and
            their implied half-lives, the historical base rates, the sizing and the monitoring
            sheet. It uses licensed data, so it is not published here. For a copy, or to discuss the
            idea, get in touch on{" "}
            <a href={AUTHOR.linkedin} className={LINK} target="_blank" rel="noreferrer">
              LinkedIn
            </a>{" "}
            or by{" "}
            <a href={`mailto:${AUTHOR.email}`} className={LINK}>
              email
            </a>
            .
          </p>
        </CardContent>
      </Card>

      <p className="text-xs text-muted-foreground">
        Independent research prepared for discussion; not investment advice. The author is not
        affiliated with J.P. Morgan. Original note: Bloomberg data to 6 October 2026 and a broker
        sheet of 7 October 2026, not reproduced here.
      </p>
    </main>
  );
}

async function SinceThen() {
  // Prerendered and rebuilt at most hourly (ADR 0030); a failed load is retried within minutes.
  "use cache";
  cacheLife("hours");
  const ctx = isDatabaseConfigured() ? await loadContext(new Date(), "research") : null;
  if (!ctx) cacheLife("minutes");
  return (
    <section className="space-y-4">
      <h2 className="text-lg font-semibold">5. What happened since (7 October – 2 December)</h2>
      <div className="space-y-3 leading-relaxed text-text-secondary">
        <p>
          Crude normalised, products did not: exactly the split the note was built on. Brent spot
          fell by about a fifth in November, while the diesel crack stayed far above its pre-war
          range. Middle East refined-product exports were still about half their pre-war level in
          late October (
          <a
            href="https://www.home.saxo/en-ch/content/articles/commodities/recovering-middle-east-exports-fail-to-ease-crude-and-diesel-tightness-14102026"
            className={LINK}
            target="_blank"
            rel="noreferrer"
          >
            Saxo
          </a>
          ) and at 37 % of pre-war volumes in late November according to{" "}
          <a
            href="https://www.brookings.edu/articles/why-are-gasoline-and-diesel-still-so-expensive/"
            className={LINK}
            target="_blank"
            rel="noreferrer"
          >
            Brookings
          </a>
          , far from the 85 % exit. China raised its fourth-quarter product export quota, but
          physical diesel exports were expected to fall in November as its own stocks ran low (
          <a
            href="https://oilprice.com/Latest-Energy-News/World-News/Chinas-Diesel-Exports-Set-to-Plunge-as-Domestic-Inventories-Run-Low.html"
            className={LINK}
            target="_blank"
            rel="noreferrer"
          >
            OilPrice
          </a>
          ).
        </p>
      </div>
      {ctx ? <SinceThenData ctx={ctx} /> : null}
    </section>
  );
}

async function SinceThenData({ ctx }: { ctx: PageContext }) {
  const snaps = await attempt("research snapshots", getSnapshots([STOCKS, UTILISATION, CRACK]));
  const stocks = snaps?.get(STOCKS);
  const util = snaps?.get(UTILISATION);
  const crack = snaps?.get(CRACK);
  return (
    <>
      <LinesCard
        ctx={ctx}
        title="Brent fell; the diesel crack stayed about twice its pre-war level"
        method={
          <>
            <p className="font-medium text-foreground">What it shows</p>
            <p>
              Brent spot and the New York Harbor ULSD crack against Brent (EIA, daily). A public
              proxy for the Atlantic Basin diesel margin: the note&apos;s trade is on ICE Gasoil
              against Brent futures for 2027, whose prices are not public.
            </p>
          </>
        }
        source="EIA"
        lines={[
          { code: BRENT, name: "Brent spot", colorIndex: 0 },
          { code: CRACK, name: "NY Harbor ULSD crack vs Brent", colorIndex: 1 },
        ]}
        days={330}
        decimals={1}
        height={300}
        ariaLabel="Brent spot and the New York Harbor diesel crack, daily, 2026"
      />
      <div className="overflow-x-auto rounded-lg border">
        <table className="w-full min-w-[640px] text-sm">
          <thead className="bg-muted/50 text-left text-xs text-muted-foreground">
            <tr>
              <th className="px-3 py-2 font-medium">Exit condition</th>
              <th className="px-3 py-2 font-medium">Latest</th>
              <th className="px-3 py-2 font-medium">Read</th>
            </tr>
          </thead>
          <tbody className="divide-y align-top">
            <tr>
              <td className="px-3 py-2">Middle East product exports above 85 % of pre-war</td>
              <td className="px-3 py-2">About 37–50 % (press reports, Oct–Nov)</td>
              <td className="px-3 py-2 text-positive">Far from the exit: thesis intact</td>
            </tr>
            <tr>
              <td className="px-3 py-2">China resumes product exports</td>
              <td className="px-3 py-2">Q4 quota raised; physical diesel exports falling</td>
              <td className="px-3 py-2 text-warning">Moving: watch the monthly volumes</td>
            </tr>
            <tr>
              <td className="px-3 py-2">US distillate stocks back to their 5-year average</td>
              <td className="px-3 py-2 font-mono tabular-nums">
                {stocks && stocks.seasonalDeviationPct !== null
                  ? `${formatNumber(stocks.seasonalDeviationPct, 1)} % vs 5-yr avg (${formatDate(stocks.lastTs)})`
                  : "—"}
              </td>
              <td className="px-3 py-2 text-warning">
                Narrowing from about −14 % in early September
                {util ? `, with refineries at ${formatNumber(util.lastValue, 1)} %` : ""}
              </td>
            </tr>
            <tr>
              <td className="px-3 py-2">Damaged Gulf refineries fully back online</td>
              <td className="px-3 py-2">Not confirmed</td>
              <td className="px-3 py-2 text-positive">Thesis intact</td>
            </tr>
            <tr>
              <td className="px-3 py-2">Entry trigger: Q2–Q3 2027 strip at $42–45</td>
              <td className="px-3 py-2 font-mono tabular-nums">
                {crack
                  ? `Spot proxy $${formatNumber(crack.lastValue, 1)} (${formatDate(crack.lastTs)})`
                  : "—"}
              </td>
              <td className="px-3 py-2">Strip not public: to check on a broker sheet</td>
            </tr>
          </tbody>
        </table>
      </div>
      <p className="text-xs text-muted-foreground">
        US figures: EIA Weekly Petroleum Status Report, read live from this site&apos;s database
        (see{" "}
        <Link href="/markets/products" className={LINK}>
          products
        </Link>
        ). Press figures use different baselines (pre-war, year earlier) and are indicative.
      </p>
    </>
  );
}
