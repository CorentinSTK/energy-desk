import { ChartCard } from "@/components/chart-card";
import { MultiLineChart } from "@/components/charts/multi-line-chart";
import { chartInfo } from "@/lib/data/chart-info";
import { attempt, daysAgo, type PageContext, seriesOf } from "@/lib/data/page-context";
import { getPointsMany, type Points } from "@/lib/data/series";
import { displayUnit, rescale } from "@/lib/display-units";
import { formatChange, formatDate, formatNumber } from "@/lib/format";
import { type SupplyComponent, weeklyMix } from "@/lib/gas/supply-mix";

const WEEKS = 52;
const HEIGHT = 320;
const LNG = "alsi.eu.send_out";
const WITHDRAWAL = "agsi.eu.withdrawal";
const INJECTION = "agsi.eu.injection";

/** Pipeline entry points grouped by origin (single-operator points only: see FlowsTab). */
const PIPELINES: { key: string; label: string; codes: string[] }[] = [
  {
    key: "norway",
    label: "Norway (into France, Belgium)",
    codes: ["entsog.dunkerque", "entsog.zeebrugge_zpt"],
  },
  {
    key: "north_africa",
    label: "North Africa",
    codes: ["entsog.mazara", "entsog.gela", "entsog.almeria"],
  },
  { key: "caspian", label: "Azerbaijan (TAP)", codes: ["entsog.melendugno"] },
  { key: "turkstream", label: "Türkiye (TurkStream)", codes: ["entsog.strandzha2"] },
  { key: "uk", label: "United Kingdom", codes: ["entsog.zeebrugge_izt", "entsog.bacton_bbl"] },
];

const IMPORT_KEYS = ["lng", ...PIPELINES.map((p) => p.key)];

/**
 * Where Europe's measured gas supply comes from, weekly: LNG send-out and pipeline entries by
 * origin, stacked; net storage withdrawal in the table. Not a full balance (see lib/gas/supply-mix).
 */
export async function SupplyMixCard({ ctx }: { ctx: PageContext }) {
  const codes = [LNG, WITHDRAWAL, INJECTION, ...PIPELINES.flatMap((p) => p.codes)];
  const loaded = await attempt(
    "gas supply mix",
    getPointsMany(codes, daysAgo(ctx.now, (WEEKS + 54) * 7)),
  );
  const metas = seriesOf(ctx, ...codes);
  const unitOf = new Map(metas.map((m) => [m.code, m.unit]));
  const unit = displayUnit("GWh/d").unit;
  const scaled = (code: string): Points =>
    rescale(loaded?.get(code) ?? [], unitOf.get(code) ?? "GWh/d");

  const components: SupplyComponent[] = [
    { key: "lng", label: "LNG send-out", series: [scaled(LNG)] },
    ...PIPELINES.map((p) => ({ key: p.key, label: p.label, series: p.codes.map(scaled) })),
    {
      key: "storage",
      label: "Net withdrawal from storage",
      series: [scaled(WITHDRAWAL), scaled(INJECTION)],
      difference: true,
    },
  ];
  // End on the last day every series has published, so the last week is complete everywhere.
  const lastDays = codes.map((c) => loaded?.get(c)?.at(-1)?.[0]).filter((d): d is string => !!d);
  const lastDay = lastDays.length === codes.length ? lastDays.sort()[0] : null;
  const mix = lastDay ? weeklyMix(components, lastDay, WEEKS + 52) : null;
  const shown = mix ? mix.weeks.slice(-WEEKS) : [];
  const complete = shown.filter((_, i) =>
    IMPORT_KEYS.every((k) => mix?.values[k][i + 52] !== null),
  );
  const lines = components
    .filter((c) => IMPORT_KEYS.includes(c.key))
    .map((c, ci) => ({
      name: c.label,
      colorIndex: ci,
      data: shown.flatMap((week, i): [string, number][] => {
        const v = mix?.values[c.key][i + 52];
        const allThere = IMPORT_KEYS.every((k) => mix?.values[k][i + 52] !== null);
        return v === null || v === undefined || !allThere ? [] : [[`${week}T00:00:00Z`, v]];
      }),
    }));

  const lastIndex = mix ? mix.weeks.length - 1 : -1;
  const latestWeek = mix?.weeks[lastIndex];
  const value = (key: string, back = 0) => mix?.values[key][lastIndex - back] ?? null;
  const imports = IMPORT_KEYS.map((k) => value(k));
  const total = imports.every((v) => v !== null)
    ? (imports as number[]).reduce((a, b) => a + b, 0)
    : null;
  const lng = value("lng");
  const storage = value("storage");
  const takeaway =
    latestWeek && total !== null && lng !== null
      ? `In the week of ${formatDate(latestWeek)}, measured imports averaged ${formatNumber(total, 0)} ${unit}, ${formatNumber((lng / total) * 100, 0)} % of it LNG${
          storage === null
            ? ""
            : storage >= 0
              ? `; storage supplied another ${formatNumber(storage, 0)} ${unit}`
              : `; ${formatNumber(-storage, 0)} ${unit} went into storage`
        }.`
      : undefined;

  return (
    <div className="grid gap-4">
      <ChartCard
        title="Where is Europe's gas coming from this week?"
        takeaway={takeaway}
        method={
          <>
            <p className="font-medium text-foreground">What it shows</p>
            <p>
              Weekly averages (Monday to Sunday) of the gas entering the EU that the site measures:
              LNG send-out from EU terminals (GIE ALSI+) and pipeline entries grouped by origin
              (ENTSOG). The table adds the net withdrawal from storage (GIE AGSI+, withdrawals minus
              injections).
            </p>
            <p className="font-medium text-foreground">Caveats</p>
            <p>
              Not a full balance: Norwegian flows into Germany (Emden, Dornum; reported by several
              operators with overlapping values) and EU production are not included, so no
              consumption is implied. A week is shown only when every series published every day of
              it; the chart ends on the last day all of them have published.
            </p>
          </>
        }
        info={{
          ...chartInfo(metas, ctx.extractionDates, ctx.now, { source: "GIE, ENTSOG", unit }),
          unit,
        }}
        status={loaded === null ? "error" : complete.length === 0 ? "empty" : "ready"}
        height={HEIGHT}
      >
        <MultiLineChart
          stacked
          series={lines}
          unit={unit}
          decimals={0}
          height={HEIGHT}
          ariaLabel="Weekly EU gas imports by source: LNG and pipelines by origin, last year"
        />
      </ChartCard>
      {mix && latestWeek && (
        <div className="overflow-x-auto rounded-lg border">
          <table className="w-full min-w-[560px] text-sm">
            <caption className="sr-only">
              Week of {formatDate(latestWeek)} against the same week a year earlier
            </caption>
            <thead className="bg-muted/50 text-left text-xs text-muted-foreground">
              <tr>
                <th className="px-3 py-2 font-medium">Week of {formatDate(latestWeek)}</th>
                <th className="px-3 py-2 text-right font-medium">{unit}</th>
                <th className="px-3 py-2 text-right font-medium">A year earlier</th>
                <th className="px-3 py-2 text-right font-medium">Change</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {components.map((c) => {
                const now = value(c.key);
                const before = value(c.key, 52);
                return (
                  <tr key={c.key}>
                    <td className="px-3 py-2">{c.label}</td>
                    <td className="px-3 py-2 text-right tabular-nums">{formatNumber(now, 0)}</td>
                    <td className="px-3 py-2 text-right tabular-nums">{formatNumber(before, 0)}</td>
                    <td className="px-3 py-2 text-right tabular-nums">
                      {now === null || before === null ? "—" : formatChange(now - before, 0)}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
