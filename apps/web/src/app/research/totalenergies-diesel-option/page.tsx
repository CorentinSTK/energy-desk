import type { Metadata } from "next";
import { cacheLife } from "next/cache";
import Link from "next/link";
import { type ReactNode, Suspense } from "react";

import { ChartCardSkeleton } from "@/components/loading-skeletons";
import { LinesCard } from "@/components/markets/lines-card";
import { Card, CardContent } from "@/components/ui/card";
import { isDatabaseConfigured } from "@/lib/data/db";
import { loadContext } from "@/lib/data/page-context";
import { formatDate } from "@/lib/format";
import { noteBySlug } from "@/lib/research/notes";
import { AUTHOR, REPO_URL } from "@/lib/site";

const NOTE = noteBySlug("totalenergies-diesel-option")!;
const LINK = "text-primary underline underline-offset-2";
const PUMP = "ec_wob.fr.diesel.with_tax";
const SCRIPT_URL = `${REPO_URL}/blob/main/worker/scripts/research_diesel_option.py`;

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

function Table({
  head,
  rows,
  numeric = true,
}: {
  head: string[];
  rows: string[][];
  /** Right-aligned monospace figures after the first column; false for text tables. */
  numeric?: boolean;
}) {
  return (
    <div className="overflow-x-auto rounded-lg border">
      <table className="w-full min-w-[520px] text-sm">
        <thead className="bg-muted/50 text-left text-xs text-muted-foreground">
          <tr>
            {head.map((h, i) => (
              <th
                key={h}
                className={`px-3 py-2 font-medium ${i > 0 && numeric ? "text-right" : ""}`}
              >
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y">
          {rows.map((row) => (
            <tr key={row[0]}>
              {row.map((cell, i) => (
                <td
                  key={i}
                  className={`px-3 py-1.5 ${
                    i === 0
                      ? "text-text-secondary"
                      : numeric
                        ? "text-right font-mono tabular-nums"
                        : ""
                  }`}
                >
                  {cell}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function TotalEnergiesOptionNote() {
  return (
    <main className="mx-auto w-full max-w-4xl space-y-10 px-4 py-8">
      <header className="space-y-3">
        <p className="text-sm">
          <Link href="/research" className={LINK}>
            Research
          </Link>{" "}
          <span className="text-muted-foreground">· Research note</span>
        </p>
        <h1 className="text-3xl font-semibold tracking-tight">{NOTE.title}</h1>
        <p className="text-lg text-text-secondary">{NOTE.subtitle}</p>
        <p className="text-sm text-muted-foreground">
          {AUTHOR.name} · {NOTE.publishedLabel ?? formatDate(NOTE.published)} · revised{" "}
          {formatDate(NOTE.updated)}
        </p>
      </header>

      <Card className="border-primary/40">
        <CardContent className="space-y-2">
          <p className="font-semibold">
            A price cap is a call option written for free. TotalEnergies already writes them; it
            could price them and sell them to the fleets that need them.
          </p>
          <p className="text-sm text-text-secondary">
            Priced on the French pump price, a one-year at-the-money cap is worth about 8.5 ct/L.
            Sold to professional fleets, it would bring little profit: the case is not revenue, it
            is that an integrated oil major is the one seller whose income rises in exactly the
            scenario where the option pays out.
          </p>
        </CardContent>
      </Card>

      <Section title="1. TotalEnergies already sells this option, for free">
        <p>
          In the 2026 Hormuz crisis TotalEnergies capped diesel at 2.25 €/L in its French stations,
          and all fuels at 1.99 €/L for its household electricity and gas customers. For the
          customer, a cap pays max(price − cap, 0) per litre: a call option. For TotalEnergies it is
          a call written without a premium, decided under political pressure rather than priced,
          offered to everyone rather than to those who need it, and unhedged. By my estimate it cost
          several hundred million euros in 2026, after a 10 ct/L discount at the end of 2022.
        </p>
        <p>
          A haulier, for whom diesel can be a third of costs, needs the opposite: a price fixed in
          advance to quote its own customers, and it is willing to pay for it. Airlines hedge jet
          fuel this way; small fleets have no simple tool.
        </p>
      </Section>

      <Section title="2. The product">
        <Table
          numeric={false}
          head={["Term", "Proposal"]}
          rows={[
            ["Underlying", "French weekly pump price of diesel (DGEC, reported to the EC)"],
            ["Strike", "At the money: the price of the week of purchase"],
            ["Maturity", "One year, settled on the price of the last week"],
            ["Payout", "(price − strike) × declared volume, if positive"],
            ["Clients", "Professional fleets, through the existing fuel-card relationship"],
          ]}
        />
      </Section>

      <Suspense fallback={<ChartCardSkeleton height={280} />}>
        <PumpChart />
      </Suspense>

      <Section title="3. Pricing it on the right underlying">
        <p>
          The pump price is far less volatile than oil futures: about half of it is excise duty and
          margins, fixed in euros per litre. Weekly pump prices of 2015–2025 give an annual
          volatility of 13.6 %, against roughly a third for heating-oil futures. Eleven weekly moves
          exceeded three times their recent standard deviation (about 1.1 jumps a year). Fitted into
          Merton&apos;s jump-diffusion model, those jumps add little on top of Black&apos;s price,
          because taxes damp them too.
        </p>
        <Table
          head={["One-year at-the-money call, strike 1.589 €/L (January 2026)", "ct/L"]}
          rows={[
            ["Black-76, volatility 13.6 %", "8.4"],
            ["Merton jump-diffusion (λ 1.1/yr, jump σ 7.5 %, diffusion σ 11.3 %)", "8.5"],
            ["Commercial price: fair value × 1.25 (15 % costs, 10 % margin)", "10.6"],
          ]}
        />
        <p>
          Revised on 2 December 2026: the June version priced the option on heating-oil futures and
          overstated income about threefold. The numbers here come from the official French weekly
          pump price and a{" "}
          <a href={SCRIPT_URL} className={LINK} target="_blank" rel="noreferrer">
            reproducible script
          </a>
          .
        </p>
      </Section>

      <Section title="4. What the seller would earn">
        <p>
          For a conservative market of about 39,600 professional clients averaging 18,200 litres a
          year (721 million litres, under 10 % of TotalEnergies&apos; French diesel volume),
          premiums would bring about 77 M€ a year. The expected profit is only the loading: in
          200,000 simulated years under the calibrated process, the seller earns 14 M€ on average,
          loses money in 29 % of years, and loses 207 M€ in one year in twenty and 438 M€ in one in
          two hundred.
        </p>
        <Table
          head={[
            "Year",
            "Strike €/L",
            "Settlement €/L",
            "Premium ct/L",
            "Payout ct/L",
            "Seller P&L",
          ]}
          rows={[
            ["2022", "1.537", "1.749", "6.3", "21.3", "−108 M€"],
            ["2023", "1.767", "1.742", "11.2", "0", "+81 M€"],
            ["2024", "1.749", "1.655", "11.5", "0", "+83 M€"],
            ["2025", "1.670", "1.560", "11.0", "0", "+79 M€"],
            ["2026, to 23 Nov", "1.589", "2.098 (not settled)", "10.6", "50.9 so far", "≈ −290 M€"],
          ]}
        />
        <p>
          Each year is priced only with the data available at the start of it. Three calm years pay
          for one crisis year, and 2026 would take more than all of them back. As a standalone
          business, this is an insurer&apos;s book with a fat left tail.
        </p>
      </Section>

      <Section title="5. Why TotalEnergies, and nobody else">
        <p>
          For an insurer the risk is not diversifiable: in a crisis every client is paid at once.
          TotalEnergies is the exception. Its published sensitivity is about $2.3 billion of
          adjusted net operating income for each $10/bbl on the average liquids price (2025 filings,
          stated for a $70–80 Brent environment). Brent averaged about $27/bbl more in 2026 than in
          2025 (EIA data): extrapolated, roughly €5.8 billion for the group, an order of magnitude
          rather than an estimate. The option book would have lost about 0.3 billion, around 5 % of
          it. The scenario that makes the product pay out is the one in which the seller earns most.
        </p>
        <p>
          The case is therefore not profit. It is to turn an ad hoc, political cap into a priced,
          targeted product: clients who need certainty buy it at a fair price, the cost is known in
          advance and sized against the upstream windfall, and in a crisis part of that windfall
          goes back to the businesses most exposed to it.
        </p>
      </Section>

      <Section title="6. Open questions">
        <ul className="list-disc space-y-1 pl-5">
          <li>
            <span className="font-medium text-foreground">Regulation.</span> A cash payout indexed
            on a price, sold for a premium, is likely a commodity derivative or an insurance
            contract. A legal opinion comes before anything else.
          </li>
          <li>
            <span className="font-medium text-foreground">Adverse selection.</span> Clients buy when
            they fear a rise: the price must follow current volatility (repriced monthly), or the
            book fills up just before crises.
          </li>
          <li>
            <span className="font-medium text-foreground">Basis.</span> The national weekly price is
            not what each client pays; the product hedges the market, not the client&apos;s station.
          </li>
          <li>
            <span className="font-medium text-foreground">The household cap stays.</span> Selling
            options to fleets does not remove the political pressure for a public cap in a crisis.
          </li>
          <li>
            <span className="font-medium text-foreground">Competition law.</span> Settling on the
            national price, whatever station the client uses, avoids tying the product to the
            network.
          </li>
        </ul>
      </Section>

      <p className="text-xs text-muted-foreground">
        Independent research for discussion; not investment advice. The author is not affiliated
        with TotalEnergies. Cap levels and the group&apos;s oil-price sensitivity are as published
        by TotalEnergies (sensitivity: 2025 results filed with the SEC); the cost of the caps is the
        author&apos;s estimate. Pricing, simulation and backtest: EC Weekly Oil Bulletin (French
        diesel, taxes included, 2005–2026), Merton (1976), seed 42; see the{" "}
        <a href={SCRIPT_URL} className={LINK} target="_blank" rel="noreferrer">
          script
        </a>
        .
      </p>
    </main>
  );
}

async function PumpChart() {
  // Prerendered and rebuilt at most hourly (ADR 0030); a failed load is retried within minutes.
  "use cache";
  cacheLife("hours");
  const ctx = isDatabaseConfigured() ? await loadContext(new Date(), "research") : null;
  if (!ctx) {
    cacheLife("minutes");
    return null;
  }
  return (
    <LinesCard
      ctx={ctx}
      title="The French pump price the option would settle on"
      method={
        <>
          <p className="font-medium text-foreground">What it shows</p>
          <p>
            Weekly French diesel price at the pump, taxes included (European Commission Weekly Oil
            Bulletin, as reported by the DGEC). The 2022 and 2026 crises are the two years in which
            a one-year cap bought in January would have paid out.
          </p>
        </>
      }
      source="European Commission"
      lines={[{ code: PUMP, name: "France diesel, taxes included", colorIndex: 1 }]}
      days={365 * 12}
      decimals={2}
      height={280}
      ariaLabel="French weekly pump price of diesel, taxes included, since 2015"
    />
  );
}
