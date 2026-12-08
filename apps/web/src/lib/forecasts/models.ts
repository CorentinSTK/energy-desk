/**
 * The forecast models as the site presents them: plain-language method, baselines, limits and how to
 * read the numbers. The models themselves run in the worker (worker/forecast/models); ids must match.
 */

import type { Commodity } from "@/lib/commodities";
import type { ForecastScore } from "@/lib/data/forecasts";
import { formatNumber } from "@/lib/format";

export interface ForecastModelInfo {
  id: string;
  name: string;
  /** What is forecast, in a few words. */
  target: string;
  targetCode: string;
  commodity: Commodity;
  /** Horizons the model issues, and the one shown first. */
  horizons: number[];
  headlineHorizon: number;
  horizonUnit: "day" | "week";
  /** How often a forecast is issued. */
  cadence: string;
  decimals: number;
  method: string[];
  baselines: { naive: string; seasonal: string };
  limits: string[];
  /** Market page with the target series. */
  href: string;
  /** Set when the model no longer issues forecasts: its record stays, with the reason. */
  retired?: { since: string; reason: string };
}

export const FORECAST_MODELS: ForecastModelInfo[] = [
  {
    id: "eu_storage_30d",
    name: "EU gas storage in 30 days",
    target: "EU storage filling level, 30 days after the latest published gas day",
    targetCode: "agsi.eu.full",
    commodity: "natgas",
    horizons: [30],
    headlineHorizon: 30,
    horizonUnit: "day",
    cadence: "Daily, in the evening after GIE AGSI+ publishes the previous gas day",
    decimals: 1,
    method: [
      "Start from the latest filling level and add the change seen over the same 30 calendar days in the five previous years: the seasonal trajectory.",
      "Then correct for how fast storage has been filling or emptying over the last 14 days compared with the same 14 days in those years. The weight of that correction is learned from past dates by least squares, using only outcomes already known.",
      "Two richer versions were tested on the same 2,853 targets (2019–2026) and rejected: gradient-boosted trees adding LNG send-out against normal, recent net withdrawals, the level against its five-year norm and recent French temperature (19 % worse), and a linear regression on the same inputs (1 % better, Diebold-Mariano p = 0.44, not significant). Without a weather forecast for the next 30 days, the recent pace already carries what is known.",
    ],
    baselines: {
      naive: "No change: the latest level stays where it is.",
      seasonal: "The latest level plus the average seasonal change, without the pace correction.",
    },
    limits: [
      "Policy decisions (storage targets, releases) and weather shocks are not modelled.",
      "GIE publishes estimates first and confirms them later; backtests use the latest values.",
    ],
    href: "/markets/gas?tab=storage",
  },
  {
    id: "fr_power_demand",
    name: "France daily power demand",
    target: "French daily consumption (average power) 1 to 7 days ahead",
    targetCode: "odre.fr.load",
    commodity: "power",
    horizons: [1, 2, 3, 4, 5, 6, 7],
    headlineHorizon: 1,
    horizonUnit: "day",
    cadence: "Daily, after RTE éCO2mix publishes the previous day",
    decimals: 1,
    method: [
      "French demand rises steeply in the cold because many homes heat with electricity. Version 2 is a gradient-boosted tree ensemble per horizon (scikit-learn's histogram gradient boosting, the LightGBM algorithm), trained on six years of history and refitted every Monday.",
      "Inputs: the population-weighted temperature of the target day (eight cities) and of the three days before it (buildings take days to cool down), heating and cooling degree-days, weekday, public holidays and bridge days, the season, a slow trend, and the latest known consumption. Trees capture what a linear model cannot: heating that saturates in deep cold, weekday effects that change with the season.",
      "Temperatures not yet observed come from the weather forecast, corrected for its recent bias by lead time. Backtests use the weather forecasts as they were issued at the time (Open-Meteo archives, from 2024), not the observed weather, so backtest and live are comparable.",
      "Version 2 replaced version 1 (a linear regression on degree-days) on 2 December 2026 after beating it at every horizon by 30–43 % in mean absolute error on the same archived forecasts (Diebold-Mariano p < 0.001).",
    ],
    baselines: {
      naive: "The latest known consumption on the same weekday (one or two weeks earlier).",
      seasonal: "The average of the same calendar day over the five previous years.",
    },
    limits: [
      "RTE's day-ahead forecast is published the morning before the target day; this model is issued in the evening, with a few more hours of weather forecasts. RTE optimises an hourly forecast; the comparison here is on the daily average only.",
      "Strikes, exceptional events and school holidays are not modelled.",
      "Recent days are real-time data, later replaced by consolidated values; scores follow the revision.",
    ],
    href: "/markets/power?zone=fr&tab=balance",
  },
  {
    id: "us_crude_stocks",
    name: "US crude stocks, next EIA report",
    target: "US commercial crude stocks in the next weekly EIA report",
    targetCode: "eia.us_crude_stocks",
    commodity: "crude",
    horizons: [1],
    headlineHorizon: 1,
    horizonUnit: "week",
    cadence: "Weekly, on Tuesday, for the report EIA publishes on Wednesday (retired)",
    retired: {
      since: "2026-12-02",
      reason:
        "No skill: over 409 backtest weeks it was 3.6% less accurate than assuming no change (Diebold-Mariano p = 0.87), and its first live weeks were no better. The professional benchmark for this report, the analysts' consensus survey, is not public, and the largest weekly swing factor, crude imports and exports, needs commercial tanker tracking. New forecasts are no longer issued; the record stays as a documented negative result.",
    },
    decimals: 1,
    method: [
      "Start from the average change of US crude stocks for that week of the year over the five previous years.",
      "Correct it with a regression, fitted on all earlier weeks, on what was already published: the previous week's surprise against its seasonal norm, refinery utilisation against its norm, and crude net imports against their four-week average.",
    ],
    baselines: {
      naive: "No change: stocks stay at the last published level.",
      seasonal: "The last level plus the average seasonal change for that week.",
    },
    limits: [
      "Weekly stock changes are dominated by cargo timing and are hard to forecast from public data; little skill is expected, and the scores show it.",
      "Industry estimates published the day before EIA (API) are licensed and not used.",
    ],
    href: "/markets/crude?tab=balance",
  },
  {
    id: "de_lu_da_price",
    name: "Germany-Luxembourg day-ahead price",
    target:
      "Germany-Luxembourg day-ahead base price (average of the hourly auction prices) of the day after tomorrow",
    targetCode: "smard.de_lu.price_da_base",
    commodity: "power",
    horizons: [2],
    headlineHorizon: 2,
    horizonUnit: "day",
    cadence: "Daily, in the evening, after the noon auction has priced tomorrow",
    decimals: 1,
    method: [
      "Forecasts are issued in the evening, when the noon auction has already priced tomorrow, so the target is the day after tomorrow and tomorrow's price is the latest known value. That price carries the cost level of gas and carbon.",
      "Version 3 forecasts the change from tomorrow's price with gradient-boosted trees (scikit-learn's histogram gradient boosting, the LightGBM algorithm): trees cannot extrapolate price levels they have not seen, but day-to-day changes are bounded. Inputs: German wind and sunshine on the target day and tomorrow (Open-Meteo, six sites each), the gas price (TTF front month) and a carbon proxy, the other coupled zone's price for tomorrow, the shape of tomorrow's hourly prices (peak, trough, negative hours), the weekday, holidays and the season. Two years of history, recent days weighted more, refitted every Monday. Version 4 chooses the weighting (half-life 45, 90 or 180 days) and the tree size at each refit, by testing six settings on the latest three months known at that date: no setting is chosen by looking at the period it is scored on.",
      "Version 4 replaced version 3 on 7 December 2026: on the weather forecasts as they were issued (956 targets, April 2024 – December 2026), choosing the settings at each refit made it 4.1 % more accurate than version 3 (Diebold-Mariano p < 0.001) and 13 % more accurate than version 2, a weighted linear regression (p < 0.001). Version 3 itself was 7 % more accurate than version 2 (p = 0.01).",
    ],
    baselines: {
      naive: "Tomorrow's price, the latest known: no change.",
      seasonal: "The price on the same weekday one week before the target.",
    },
    limits: [
      "Backtests use the archived weather forecasts (Open-Meteo Previous Runs, from March 2024) as they were on each issue date, corrected for their recent bias as live forecasts are, so backtest and live are comparable. The auction itself clears on forecasts, which is why the forecast weather does as well as the observed weather.",
      "Wind and sunshine are proxies for wind and solar output, which are not forecast directly: the official day-ahead generation forecasts are published after the auction.",
      "Holidays are French public holidays for both zones; most German national holidays fall on the same days.",
      "The carbon input is an unofficial exchange-traded proxy, not the EUA settlement price; plant outages and interconnector limits are not modelled.",
    ],
    href: "/markets/power",
  },
  {
    id: "fr_da_price",
    name: "France day-ahead price",
    target:
      "France day-ahead base price (average of the hourly auction prices) of the day after tomorrow",
    targetCode: "smard.fr.price_da_base",
    commodity: "power",
    horizons: [2],
    headlineHorizon: 2,
    horizonUnit: "day",
    cadence: "Daily, in the evening, after the noon auction has priced tomorrow",
    decimals: 1,
    method: [
      "Forecasts are issued in the evening, when the noon auction has already priced tomorrow, so the target is the day after tomorrow and tomorrow's price is the latest known value. That price carries the cost level of gas and carbon.",
      "Version 3 forecasts the change from tomorrow's price with gradient-boosted trees (scikit-learn's histogram gradient boosting, the LightGBM algorithm): trees cannot extrapolate price levels they have not seen, but day-to-day changes are bounded. Inputs: German wind and sunshine on the target day and tomorrow (Open-Meteo, six sites each), the gas price (TTF front month) and a carbon proxy, the other coupled zone's price for tomorrow, the shape of tomorrow's hourly prices (peak, trough, negative hours), the weekday, holidays and the season, and the cold (heating degree-days of the population-weighted temperature of eight French cities). Two years of history, recent days weighted more, refitted every Monday. Version 4 chooses the weighting (half-life 45, 90 or 180 days) and the tree size at each refit, by testing six settings on the latest three months known at that date: no setting is chosen by looking at the period it is scored on.",
      "Version 4 replaced version 3 on 7 December 2026: on the weather forecasts as they were issued (957 targets, April 2024 – December 2026), choosing the settings at each refit made it 4.3 % more accurate than version 3 (Diebold-Mariano p < 0.001) and than version 2, a weighted linear regression (p = 0.02). Version 3 had not beaten version 2 in France (equally accurate, p = 0.53), although a first test on the observed weather had suggested 4 %.",
    ],
    baselines: {
      naive: "Tomorrow's price, the latest known: no change.",
      seasonal: "The price on the same weekday one week before the target.",
    },
    limits: [
      "Backtests use the archived weather forecasts (Open-Meteo Previous Runs, from March 2024) as they were on each issue date, corrected for their recent bias as live forecasts are, so backtest and live are comparable. The auction itself clears on forecasts, which is why the forecast weather does as well as the observed weather.",
      "Wind and sunshine are proxies for wind and solar output, which are not forecast directly: the official day-ahead generation forecasts are published after the auction.",
      "French prices depend heavily on nuclear availability, for which there is no free source: the edge over tomorrow's price is smaller than in Germany.",
      "The carbon input is an unofficial exchange-traded proxy, not the EUA settlement price; plant outages and interconnector limits are not modelled.",
    ],
    href: "/markets/power?zone=fr",
  },
];

export function modelInfo(id: string): ForecastModelInfo | undefined {
  return FORECAST_MODELS.find((m) => m.id === id);
}

/** Scored forecasts needed before the site says whether a model beats its baselines. */
export const MIN_SCORED_FORECASTS = 30;
/**
 * Skill needed against each baseline to call it beaten: a model only 1–2% better than a baseline
 * could be noise, so the site does not claim an edge below 5%.
 */
export const MIN_CLEAR_SKILL = 0.05;

export type Verdict =
  | { status: "beats"; n: number }
  | { status: "no-clear-edge"; n: number }
  | { status: "does-not-beat"; n: number }
  | { status: "too-few"; n: number };

/**
 * Rule: with at least MIN_SCORED_FORECASTS scored forecasts, a model "beats" its baselines when its
 * skill is at least MIN_CLEAR_SKILL against both the naive and the seasonal baseline; it has "no clear
 * edge" when it is better than both but by less than that; otherwise it "does not beat" them.
 */
export function verdict(score: ForecastScore | undefined): Verdict {
  if (!score || score.n < MIN_SCORED_FORECASTS) return { status: "too-few", n: score?.n ?? 0 };
  const skills = [score.skillNaive, score.skillSeasonal];
  if (skills.some((k) => k === null || k <= 0)) return { status: "does-not-beat", n: score.n };
  if (skills.every((k) => k !== null && k >= MIN_CLEAR_SKILL))
    return { status: "beats", n: score.n };
  return { status: "no-clear-edge", n: score.n };
}

/** The score of the headline horizon for one kind (latest model version first). */
export function headlineScore(
  scores: ForecastScore[],
  model: ForecastModelInfo,
  kind: ForecastScore["kind"],
): ForecastScore | undefined {
  return scores
    .filter((s) => s.kind === kind && s.horizon === model.headlineHorizon)
    .sort((a, b) => b.version.localeCompare(a.version, undefined, { numeric: true }))[0];
}

/** Skill as a signed percentage: "+77%" means 77% lower mean absolute error than the baseline. */
export function formatSkill(skill: number | null): string {
  if (skill === null) return "—";
  const pct = skill * 100;
  const sign = Math.round(pct) > 0 ? "+" : Math.round(pct) < 0 ? "−" : "";
  return `${sign}${formatNumber(Math.abs(pct), 0)}%`;
}
