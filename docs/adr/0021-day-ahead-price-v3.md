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

## Consequences

- Backtests still use the observed weather of the target day (a perfect weather forecast), for all
  versions alike; archived wind and solar forecasts (as ADR 0020 does for temperature) are the next
  step.
- Backtests write their results on a new database connection after computing: the hosted database
  closed connections idle for the length of a backtest even with TCP keepalives.
