# ADR 0024 — EU gas storage forecast: richer versions tested, version 1 kept

- Status: accepted
- Date: 2026-12-03

## Context

The 30-day EU storage forecast (`worker/forecast/models/eu_storage.py`) is the seasonal trajectory of
the five previous years plus a least-squares correction for the recent 14-day pace. Its stored
backtest (2,859 daily targets, January 2019 – November 2026) beats the seasonal baseline by 18 % in
mean absolute error (1.85 vs 2.27 percentage points of fill, Diebold-Mariano −4.56 with overlap-robust
variance, p < 0.0001) and no change by 77 %. The question was whether a richer model does better.

## Experiment

Walk-forward, refitted each month on the days whose 30-day outcome was already known, same targets
as version 1 (n = 2,853, 2019 – October 2026). Inputs known on the issue date: the level and its gap
to the five-year norm for the day, the seasonal 30-day change, the pace gap, LNG send-out over the
last 14 days against the same days of the five previous years (GIE ALSI+), net withdrawal over the
last week (AGSI+), the French population-weighted temperature anomaly of the last observed week (a
proxy for European heating demand; the archive lags about five days) and the season. Target: the
30-day change minus the seasonal change.

| Model | MAE (pp) | vs version 1 |
|---|---|---|
| Seasonal baseline | 2.27 | |
| **Version 1 (seasonal + pace)** | **1.85** | |
| Gradient-boosted trees (absolute error) | 2.20 | −19 %, DM +2.48, p = 0.99 |
| Linear regression on the same inputs | 1.83 | +1 %, DM −0.15, p = 0.44 |

## Decision

Keep version 1. The trees overfit the few independent seasons available (each year is one draw of
the storage cycle; 30-day targets overlap heavily). The linear extension is not significantly
better. What would move the 30-day outcome — the weather of the next 30 days and policy decisions —
is not known at issue time; a 30-day temperature forecast (extended-range ensembles) is not free.
The model page states that both versions were tried.

## Consequences

- The experiment is reproducible: `uv run python -m scripts.research_storage_v2 trees|linear`.
- To revisit when a free extended-range weather forecast or a longer LNG history makes a difference.
