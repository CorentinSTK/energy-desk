import {
  AtomIcon,
  DropletsIcon,
  FactoryIcon,
  FlameIcon,
  type LucideIcon,
  SunIcon,
  WindIcon,
} from "lucide-react";

import { formatNumber } from "@/lib/format";
import type { Mix } from "@/lib/power/mix";

export type FuelIcon = "gas" | "coal" | "nuclear" | "wind" | "solar" | "hydro";

const ICONS: Record<FuelIcon, LucideIcon> = {
  gas: FlameIcon,
  coal: FactoryIcon,
  nuclear: AtomIcon,
  wind: WindIcon,
  solar: SunIcon,
  hydro: DropletsIcon,
};

export interface MixFuel {
  key: string;
  name: string;
  icon: FuelIcon;
  /** Index in the chart palette (--chart-series-N, N = index + 1), as in the line chart. */
  colorIndex: number;
}

const color = (i: number) => `var(--chart-series-${i + 1})`;

/** One day's generation mix: a stacked bar of shares, then a tile per fuel with its icon. */
export function GenerationMix({ mix, fuels, unit }: { mix: Mix; fuels: MixFuel[]; unit: string }) {
  const byKey = new Map(fuels.map((f) => [f.key, f]));
  return (
    <div className="space-y-4">
      <div
        className="flex h-3 w-full overflow-hidden rounded-full bg-muted"
        role="img"
        aria-label={mix.items
          .map((i) => `${byKey.get(i.key)?.name ?? i.key} ${formatNumber(i.share, 0)}%`)
          .join(", ")}
      >
        {mix.items.map((item) => {
          const fuel = byKey.get(item.key);
          return (
            <span
              key={item.key}
              className="h-full first:rounded-l-full last:rounded-r-full"
              style={{
                width: `${item.share}%`,
                backgroundColor: fuel ? color(fuel.colorIndex) : undefined,
              }}
            />
          );
        })}
      </div>
      <ul className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
        {mix.items.map((item) => {
          const fuel = byKey.get(item.key);
          if (!fuel) return null;
          const Icon = ICONS[fuel.icon];
          return (
            <li key={item.key} className="flex items-center gap-3 rounded-lg border p-3">
              <span
                className="flex size-9 shrink-0 items-center justify-center rounded-full"
                style={{
                  color: color(fuel.colorIndex),
                  backgroundColor: `color-mix(in oklab, ${color(fuel.colorIndex)} 14%, transparent)`,
                }}
              >
                <Icon className="size-[18px]" aria-hidden />
              </span>
              <span className="min-w-0">
                <span className="block truncate text-xs text-text-secondary">{fuel.name}</span>
                <span className="block font-mono text-lg leading-tight font-semibold">
                  {formatNumber(item.share, 0)}%
                </span>
                <span className="block font-mono text-[11px] text-muted-foreground">
                  {formatNumber(item.value, 2)} {unit}
                </span>
              </span>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
