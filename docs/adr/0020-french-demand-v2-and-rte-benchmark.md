# ADR 0020 — French demand forecast v2, archived weather in backtests, RTE benchmark

- Status: accepted
- Date: 2026-12-02

## Context

Version 1 of the French daily demand model (ADR 0009) is a linear regression on degree-days,
weekday, holidays and month. Two problems (ADR 0018):

1. Its backtest used the observed temperature of each target day, a perfect weather forecast. At
   7 days it showed 52 % skill against the seasonal baseline; live, 0.6 %.
2. It was compared with naive baselines only. The professional reference is RTE's own day-ahead
   forecast, which is public: `prevision_j1` in éCO2mix (ODRÉ, Licence Ouverte; checked live on
   2026-12-01, quarter-hourly from 2015, published the morning before the target day). Live, in
   November 2026, RTE's mean absolute error on the daily average was 438 MW, version 1's 1,917 MW.

## Decision

1. **RTE benchmark.** Ingest `prevision_j1` as `odre.fr.load_forecast_j1` (daily mean, MW, dated on
   the target day, `delivery_lead_days: 1`). Version 2 stores it as the `rte` baseline at horizon 1.
2. **Archived weather in backtests** (`worker/forecast/archived_weather.py`). Open-Meteo's Previous
   Runs API gives, for every hour, the forecast made N days earlier (`temperature_2m_previous_dayN`,
   N = 1..7), for all eight cities from 20 January 2024. Backtests read the forecast of each day as it
   was on the issue date; they start in March 2024.
3. **Bias correction by lead.** Against the reanalysis the model is trained on (the archive series),
   the one-day forecasts were +0.76 °C too warm on average in 2024–2026, more than the two-day ones
   (+0.33 °C): the short-range forecast blends other weather models. Each lead's forecast is corrected
   by its mean error over the 60 days ending a week before the issue date (the reanalysis is
   published about five days late). After correction, errors grow with the lead as they should
   (0.38 °C at one day, 1.42 °C at seven) and the bias is about zero. Live forecasts use the same
   correction, from the archived forecasts of the last weeks.
4. **Version 2 model** (`worker/forecast/models/fr_power_v2.py`): per horizon, scikit-learn's
   `HistGradientBoostingRegressor` (the LightGBM algorithm; LightGBM itself needs a system OpenMP
   library on macOS, scikit-learn bundles its own). Features: temperature of the target day and an
   inertia-weighted mean of it and the three days before (0.5/0.3/0.15/0.05), heating and cooling
   degree-days, weekday, holiday, bridge day, season (sine and cosine of the day of year), trend,
   yesterday's consumption and temperature, the latest same-weekday consumption. Six years of
   training, refitted every Monday (deterministic in backtests and live). Hyperparameters fixed once,
   not tuned on the evaluation period. Each forecast stores a weather effect: the forecast minus the
   same forecast with the five-year mean temperature of each day.

## Results (walk-forward, March 2024 – November 2026, archived weather for both versions)

| Horizon | v2 vs v1 (skill, DM) | v2 vs naive | v2 vs RTE |
|---|---|---|---|
| 1 day | +43 %, DM −14.9 | +73 % | **+24 %, DM −7.9** (n = 992) |
| 2 days | +42 %, DM −10.6 | +71 % | — |
| 4 days | +40 %, DM −8.2 | +68 % | — |
| 7 days | +30 %, DM −6.8 | +61 % | — |

All p < 0.0001. Version 2: mean absolute error 1,052 MW over all horizons (version 1: 1,697 MW);
90 % interval coverage 88.7 %. A robustness check with one-day-older weather forecasts (less
information than RTE had) still beat RTE by 21 % in the prototype.

Caveats, shown on the model page: this model is issued in the evening and RTE's forecast in the
morning; RTE optimises an hourly forecast, compared here on the daily average only.

## Consequences

- `fr_power_demand` runs version 2 from 2 December 2026; version 1 can still be run
  (`--version 1`, with `--archived-weather` for a comparable backtest). Version 1's stored backtest
  was replaced by its archived-weather run.
- New dependency: scikit-learn. The forecast job also reads the Open-Meteo Previous Runs API (two
  requests) at issue time.
- The forecast database connection uses TCP keepalives: a half-hour backtest had its idle connection
  dropped by the hosted database before writing.
