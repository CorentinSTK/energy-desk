# ADR 0021 — Day-ahead price forecasts, version 3: gradient boosting on structural drivers

- Status: accepted
- Date: 2026-12-02
- Amends: ADR 0016

## Context

Version 2 (ADR 0016) is a recency-weighted linear regression on tomorrow's known price, German wind
and sunshine, the weekday and, for France, heating degree-days and holidays. Gas and carbon prices,
the coupled neighbour and the hourly shape of the known day entered only through tomorrow's price.

## Decision

Version 3 (`worker/forecast/models/da_price_v3.py`), same issue time, target, horizon and baselines
as version 2, so both forecast the same targets and can be compared one to one:

- **Target:** the change from tomorrow's known price to the day after's, then added back. Trees
  cannot extrapolate price levels they have not seen (2022), but daily changes are bounded.
- **Model:** scikit-learn `HistGradientBoostingRegressor` (absolute-error loss), two years of
  history, sample weights halving every 90 days, refitted every Monday; hyperparameters fixed in the
  prototype, not tuned on the evaluation period.
- **Inputs (23):** tomorrow's, today's and the past week's price; German wind (and its square) and
  sunshine on the target day and tomorrow, and their change; TTF front month and the CO2 proxy as
  published on the issue day (and TTF / 0.5, the gas cost of a 50 %-efficient plant); the other
  zone's price for tomorrow and the spread to it (coupled markets); tomorrow's hourly maximum,
  minimum and number of negative hours (`<hourly code>#max|min|negative_hours`, summarised by delivery
  day in Europe/Berlin by `registry.load_history`); weekday, French public holidays (both zones),
  season, and for France heating degree-days.
- **Intervals:** locally scaled conformal, as version 2 (ADR 0018).

Considered and rejected: issuing in the morning before the auction (horizon 1). It would add fresher
weather but break the one-to-one comparison with version 2; kept for later. A € value test (trading
the forecast's direction against tomorrow's price) gave a Sharpe ratio of about 10, which says the
entry price is not a market price, not that the forecast is that valuable: not published (see
/data#better-data).

## Results (walk-forward, January 2023 – November 2026, same observed weather for all versions)

| Zone | v3 MAE (€/MWh) | vs v2 | vs v1 | vs naive | 90 % coverage |
|---|---|---|---|---|---|
| DE-LU | 13.38 | **+14.0 %, DM −5.18, p < 0.001** | +27.3 % | +42.1 % | 89.1 % |
| FR | 15.00 | **+4.2 %, DM −2.11, p = 0.018** | +13.6 % | +17.3 % | 89.9 % |

n = 1,419 targets per zone. Version 3 replaces version 2 for both zones from 2 December 2026.

## Revision (3 December 2026): backtests on the weather forecasts as issued

The results above gave every version the observed wind and sunshine of the target day, a perfect
weather forecast. Backtests now read the archived forecasts as they were on each issue date
(Open-Meteo Previous Runs, `worker/forecast/price_weather.py`): German 100 m wind (from early March
2024, checked live) and shortwave radiation (hourly W/m², summed over the local day and converted to
MJ/m² by `worker.units`), and for France the archived temperature already used by the demand model
(ADR 0020). Each is corrected per lead for its mean difference with the observed index over the 60
days ending a week before the issue, and live forecasts are now corrected the same way, so backtest
and live inputs are alike.

Same targets for all four runs (n = 950, 17 April 2024 – 1 December 2026), MAE in €/MWh:

| Zone | naive | v2 observed | v2 archived | v3 observed | v3 archived | v3 vs v2 (archived) |
|---|---|---|---|---|---|---|
| DE-LU | 24.57 | 15.01 | 15.58 | 14.05 | **13.92** | **+10.6 %, DM −3.50, p < 0.001** |
| FR | 19.04 | 15.78 | 15.88 | 16.00 | **15.84** | +0.3 %, DM −0.12, p = 0.45 |

- **Germany:** the gain of version 3 holds on the forecasts available at the time (+10.6 % against
  version 2, +43 % against tomorrow's price).
- **France:** the 4 % gain does not hold on this period: the two versions are equally accurate.
  Version 3 stays live for France because it is no worse and shares the German structure; the model
  page says so. Reverting would need the site to choose a version other than the latest.
- **Forecast weather is not worse than observed weather for version 3** (DE-LU 13.92 vs 14.05, FR
  15.84 vs 16.00, p = 0.17 and 0.006). The auction clears on the day before, on forecasts: the
  forecast is what the market priced, so it is the better input. Version 2, a linear model on the
  target's weather only, loses 1–4 % with the forecast.
- Stored backtests of both versions were replaced by the archived-weather runs (from 15 April 2024).
- The final stored figures (to 8 December 2026, including a volatile week) are in ADR 0023:
  version 3 against version 2 is +7.3 % in DE-LU (p = 0.011) and −0.2 % in FR (p = 0.53).

## Consequences

- Backtests write their results on a new database connection after computing: the hosted database
  closed connections idle for the length of a backtest even with TCP keepalives.
