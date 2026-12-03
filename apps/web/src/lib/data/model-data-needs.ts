/**
 * Data the forecast models would use with access to licensed or restricted sources, and what each
 * would change. Shown on /data#better-data. The models are built so that a new input is a new
 * series in the catalogue plus a feature: nothing else in the pipeline changes. Every entry names
 * why the data is not used here; keep it in step with the declared gaps and ADRs.
 */

export interface DataNeed {
  /** Forecast model id (worker/forecast/models), or "all" for the framework. */
  model: string;
  modelName: string;
  data: string;
  /** What it would change, concretely. */
  gain: string;
  /** Why it is not used: licence, cost, or terms. */
  whyNot: string;
}

export const MODEL_DATA_NEEDS: DataNeed[] = [
  {
    model: "de_lu_da_price",
    modelName: "Day-ahead power prices",
    data: "TSO day-ahead wind and solar generation forecasts (ENTSO-E 14.1), hourly",
    gain: "Replaces our own weather-based wind and solar proxy with the forecast the market itself trades on: residual load (demand minus renewables) becomes a direct input, the main driver of hourly prices.",
    whyNot:
      "Not on ENTSO-E's free re-use list (ADR 0017); also published after the auction for some TSOs.",
  },
  {
    model: "de_lu_da_price",
    modelName: "Day-ahead power prices",
    data: "Power futures (EEX base and peak, week-ahead and month-ahead) and official EUA prices",
    gain: "The market's own expectation as a benchmark and an input: a model then forecasts the day-ahead price against the forward curve, which is how a desk reads it. EUA settlements would replace the unofficial carbon proxy.",
    whyNot: "Exchange data under licence; redistribution needs EEX's agreement (ADR 0003).",
  },
  {
    model: "de_lu_da_price",
    modelName: "Day-ahead power prices",
    data: "Tradable prices for the target day before its auction (OTC day-ahead-of-day-ahead or weekend products)",
    gain: "Measures a forecast's value in euros: trade only when the forecast differs from the market price, settle at the auction. Tested against tomorrow's known price instead, a trading rule looked absurdly good (Sharpe ratio about 10): that price ignores weekday and weather effects a real market price already contains, so no value figure is shown.",
    whyNot: "Broker and exchange prices for these products are not public.",
  },
  {
    model: "de_lu_da_price",
    modelName: "Day-ahead power prices",
    data: "A daily gas price for the same day (TTF day-ahead) and official EUA prices",
    gain: "The clean spark spread, the margin of a gas plant (power price minus gas and carbon costs), the number a power desk watches to see which plants run. The only free TTF price is a futures contract, and this site never mixes spot and futures in one spread.",
    whyNot: "Exchange spot gas and carbon prices are licensed (ICE Endex, EEX).",
  },
  {
    model: "fr_da_price",
    modelName: "Day-ahead power prices",
    data: "French nuclear availability by unit (planned and forced outages)",
    gain: "Nuclear availability sets French prices in winter; a 5 GW outage moves the price far more than a degree of temperature. Tested with nuclear output as a proxy: no gain, availability is what matters.",
    whyNot:
      "EDF's open dataset was withdrawn; RTE's outage API and ENTSO-E 15.1 have no open licence.",
  },
  {
    model: "fr_power_demand",
    modelName: "French daily demand",
    data: "Ensemble weather forecasts (tens of scenarios per run)",
    gain: "Probabilistic demand forecasts driven by the weather uncertainty itself, rather than intervals learned from past errors: wider ahead of uncertain cold snaps, narrower in settled weather.",
    whyNot: "Not used yet: the free forecast API gives one deterministic forecast per model.",
  },
  {
    model: "fr_power_demand",
    modelName: "French daily demand",
    data: "Hourly demand modelling with intraday updates (RTE's own forecast vintages)",
    gain: "An hourly model compared with each of RTE's forecast updates (J-1, intraday), not only the daily mean of the J-1 forecast.",
    whyNot: "Only the final J-1 and J forecasts are published openly, not their vintages.",
  },
  {
    model: "us_crude_stocks",
    modelName: "US crude stocks",
    data: "Analyst consensus survey and the API weekly report (Tuesday)",
    gain: "The professional benchmark for the Wednesday EIA number, and the earlier API figure as an input: the model would forecast the surprise against consensus, which is what moves prices.",
    whyNot: "Commercial (news-agency polls; the American Petroleum Institute's report is paid).",
  },
  {
    model: "us_crude_stocks",
    modelName: "US crude stocks",
    data: "Tanker tracking of US crude imports and exports (Kpler, Vortexa)",
    gain: "Imports and exports are the largest weekly swing factor and are visible days before EIA reports them.",
    whyNot: "Commercial data.",
  },
  {
    model: "eu_storage_30d",
    modelName: "EU gas storage",
    data: "Daily TTF forward curve (summer–winter spread) and LNG send-out nominations",
    gain: "The storage injection pace follows the summer–winter spread; nominations show next week's flows.",
    whyNot:
      "Exchange data under licence; only the unofficial front-month and M1–M2 spread are shown.",
  },
];
