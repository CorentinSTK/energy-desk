# ADR 0023 — Day-ahead price version 4: hyperparameters chosen inside the walk-forward

- Status: accepted
- Date: 2026-12-07
- Amends: ADR 0021

## Context

Version 3's hyperparameters (recency half-life 90 days, learning rate 0.03, 15 leaves) were fixed
once in the prototype. Even when not tuned on the evaluation period on purpose, a choice made after
looking at the data can leak into a backtest. The clean test is to make the choice inside the
walk-forward, with only what was known at each refit.

## Decision

Version 4 (`DayAheadPriceV4` in `worker/forecast/models/da_price_v3.py`): at each weekly refit,
six candidates — half-life 45, 90 or 180 days × (learning rate 0.03, 15 leaves) or (0.05, 31
leaves) — are fitted on the two-year training window minus its last 91 days and scored by mean
absolute error on those 91 days (`select_candidate`). The best is refitted on the whole window. The
choice is stored in each forecast's inputs (`selected`). Everything else is version 3.

## Results (archived weather forecasts as issued, ADR 0021 revision; 952 targets, April 2024 –
December 2026, same targets for both)

| Zone | Version 3 (fixed) MAE | Version 4 (nested) MAE | Gain | Diebold-Mariano |
|---|---|---|---|---|
| DE-LU | 14.22 €/MWh | **13.62 €/MWh** | +4.2 % | −3.50, p = 0.0002 |
| FR | 15.98 €/MWh | **15.27 €/MWh** | +4.4 % | −4.54, p < 0.0001 |

Choices made (share of targets): half-life 180 days in 89 % (DE-LU) and 84 % (FR) of refits, 90
days in 9 % and 10 %, 45 days in the rest. The fixed 90-day half-life was not overfitted to the
evaluation period: it was too short.

Version 4 replaces version 3 in both zones from 7 December 2026. Its comparison with version 2 and
the baselines is computed by the evaluation job on the stored backtests (model pages).

## Consequences

- A weekly live refit fits seven models instead of one (seconds); a backtest is about seven times
  slower.
- The candidate grid is small on purpose: a larger grid selected on 91 days would overfit the
  validation window.
