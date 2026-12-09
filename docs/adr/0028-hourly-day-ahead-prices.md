# ADR 0028 — Hourly day-ahead prices for Germany-Luxembourg

- Status: accepted
- Date: 2026-12-09

## Context

The day-ahead models forecast the daily base price. A short-term desk trades hours (and, since
October 2025, quarter-hours): the shape of the day matters as much as its level, with solar pushing
middays down, sometimes below zero, and evening peaks. Free data allows an hourly model: SMARD
hourly prices since 2020 and Open-Meteo's archived hourly forecasts since March 2024.

## Decision

Forecast each hour of the day after tomorrow, issued with the daily model (evening, horizon 2):

    price(D, h) = level(D) + shape(D, h)

- **Level**: the live daily model's forecast of the base price (version 4 today). In backtests, the
  stored walk-forward backtest of that version, so the level is itself honest.
- **Shape**: each hour's gap from the day's mean, from gradient-boosted trees (absolute-error loss)
  on the hour, both weekdays, holidays, the season, the target day's hourly wind (100 m) and
  radiation as forecast two days before at the six German sites, tomorrow's known hourly shape, the
  mean shape of the same weekday over the four previous weeks, the level and tomorrow's mean.
  Refitted on the first of each month on every earlier complete day.
- **Weather**: raw forecasts in both training and use (archived Open-Meteo Previous Runs at lead 2
  in backtests; the current forecast live), so the trees learn on the inputs they get. No bias
  correction is needed for that reason.
- **Days**: local Berlin days with 24 hours; clock-change days are neither forecast nor used.
- **Intervals**: 90 % split-conformal per hour of the day, from that hour's errors over the
  previous year (backtest, then live).
- **Evaluation**: the loss of a day is the mean absolute error over its 24 hours; Diebold-Mariano
  runs on those daily losses (hours of one day share their errors; a test on 24 × n hours would
  overstate significance). Baselines: tomorrow's price at the same hour (known at issue) and the
  same hour a week before the target.
- **Storage**: the existing registry, as model `de_lu_da_price_hourly` with the hourly price series
  as target: one row per hour, so the immutability and known-outcome triggers apply unchanged. The
  web shows it on the German day-ahead page, not as a separate model.

## Research (before building; a one-off script with the same design)

806 test days, 1 September 2024 – 7 December 2026, monthly walk-forward refits; daily mean of the
hourly absolute error, €/MWh:

| Method | MAE | Model's gain | Diebold-Mariano |
|---|---|---|---|
| **Level + learned shape** | **19.89** | | |
| Tomorrow's prices at the same hour | 30.79 | +35 % | p < 0.0001 |
| Level + tomorrow's shape | 25.90 | +23 % | p < 0.0001 |
| Level + the same weekday's mean shape | 25.15 | +21 % | p < 0.0001 |
| Level, flat over the day | 35.76 | +44 % | p < 0.0001 |

On the shape alone (level removed), the learned shape's error is 15.27 against 22.83 for
tomorrow's shape (p < 0.0001): most of the gain is the shape, not the level.

## Stored backtest (`python -m worker.forecast.hourly --backtest`, 9 December 2026)

Issues from 1 September 2024 to 8 December 2026: 18 216 hourly forecasts, 758 complete days scored.
Not forecast: clock-change days, the day after one and the four same weekdays after one (their
features need that day's prices), and days without the archived weather or a stored level.

| Against | Model MAE | Baseline MAE | Skill | Diebold-Mariano |
|---|---|---|---|---|
| Tomorrow's price at the same hour | 20.12 | 30.87 | +35 % | −16.9, p < 0.0001 |
| Same hour a week before | 20.12 | 39.40 | +49 % | −13.5, p < 0.0001 |

The 90 % intervals covered 88.5 % of 16 992 hours: slightly narrow, because errors cluster on
volatile days that the yearly per-hour errors average out. Stated on the page; a scaled interval
like the daily model's (ADR 0018) is the next step if live coverage stays below 90 %.

## Consequences

- One more step in the nightly run, after the daily forecasts (it needs the German level); it runs
  even if another model failed and issues nothing without its inputs.
- France is not covered: its shape is driven by nuclear modulation and exports that free data does
  not describe hourly.
- A change of the daily model's version changes the level; the hourly model's version stays until
  its own method changes, and its inputs record the level used.
