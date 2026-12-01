# ADR 0018 — Forecast significance tests and conformal intervals

- Status: accepted
- Date: 2026-12-01

## Context

Forecasts were judged by MAE skill against naive baselines only. That leaves two questions a
quantitative reader asks first unanswered: is the gain larger than chance, and are the intervals
calibrated? Measured on the stored forecasts (1 Dec 2026):

- the 90 % intervals of the day-ahead price models covered 85–87 % in backtest: price errors cluster
  by volatility regime, and quantiles of all past errors are too narrow in volatile periods;
- the French demand model covered 68 % live at 7 days against 92 % in backtest, and its live skill
  against the seasonal baseline at 7 days was 0.6 % against 52 % in backtest. Backtests use the
  observed temperature (a perfect weather forecast); live forecasts use the weather forecast. The
  backtest therefore overstates accuracy and understates errors at long horizons. This is fixed in
  ADR 0020 (archived weather forecasts in backtests).

A rolling error window (180, 365, 730 days instead of all) did not fix price coverage (84–88 %).

## Decision

1. **Diebold-Mariano tests** (`worker/forecast/evaluation.py`) on absolute errors, one-sided, with the
   Harvey-Leybourne-Newbold small-sample correction and a long-run variance using autocovariances up
   to lag h−1 (rectangular kernel, Bartlett if not positive). A Monte Carlo test checks the size: under
   the null with MA(6) errors, a 5 % test rejects 2–9 % of the time. Tests need ≥ 30 pairs.
2. Every baseline key in a forecast's `baselines` is a benchmark, and so is every other stored version
   of the same model on the same (target, horizon) pairs. Results are written after each run to
   `market.forecast_evaluations` (migration 013) and shown on each model page.
3. **Split-conformal intervals** with the finite-sample correction (upper level
   ⌈(n+1)(1−α/2)⌉/n). For the day-ahead price models, errors are normalised by the mean absolute error
   of the 30 errors before each one (locally scaled conformal), and the interval is rescaled by the
   latest 30 errors. Live intervals use the backtest's errors followed by the live ones, so live
   errors take over the scaling window as they accumulate.
4. Interval quality is reported as coverage, mean width and the interval score of Gneiting and
   Raftery (2007) (`web.forecast_intervals`).

## Results (backtests, 1 Dec 2026)

Stored backtests, v1 (empirical intervals) against v2 (scaled conformal intervals); the point
forecasts also differ (ADR 0016), so the interval score reflects both:

| Model | Coverage v1 → v2 | Mean width, €/MWh | Interval score, €/MWh (lower is better) |
|---|---|---|---|
| DE-LU day-ahead | 86.6 % → 90.0 % | 91.1 → 81.8 | 154.1 → 110.7 |
| FR day-ahead | 85.1 % → 90.0 % | 70.6 → 78.6 | 132.2 → 104.9 |

Significance: every model except US crude stocks beats its naive and seasonal baselines with
p < 0.001 in backtest. Day-ahead v2 beats v1 (DE-LU +13.6 %, DM −9.4; FR +7.5 %, DM −5.6; p < 0.001),
which confirms the version change of ADR 0016 after the fact. US crude stocks: skill −3.6 % vs naive,
p = 0.87 (no skill).

Scaling was kept empirical (no normalisation) for demand and storage: normalisation lowered their
coverage (storage 30 days: 79 % instead of 89 %).

## Consequences

- The day-ahead models keep version 2: only the interval rule changed (dated here); their backtests
  were re-run on 1 Dec 2026 with the new intervals.
- `python -m worker.forecast --model all --evaluate` recomputes the tests without issuing.
- New dependency: scipy (Student t distribution).
