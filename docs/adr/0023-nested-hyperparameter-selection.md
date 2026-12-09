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

## Stored backtests (8 December 2026)

The three versions were re-stored on archived weather from 15 April 2024 and evaluated by the
evaluation job (what the model pages show). The period runs a week longer than the runs above, to 8
December 2026; that week was unusually volatile (live errors near 90 €/MWh in DE-LU), so every MAE is
higher and the gains a little smaller. MAE in €/MWh, Diebold-Mariano on the common targets:

| Zone | naive | v2 | v3 | v4 | v4 vs v3 | v4 vs v2 | v3 vs v2 |
|---|---|---|---|---|---|---|---|
| DE-LU | 25.18 | 16.09 | 14.53 | **13.94** | +4.1 %, p = 0.0003 | +13.4 %, p < 0.0001 | +7.3 %, p = 0.011 |
| FR | 19.34 | 16.11 | 16.11 | **15.42** | +4.3 %, p < 0.0001 | +4.3 %, p = 0.022 | −0.2 %, p = 0.53 |

n = 956 (DE-LU) and 957 (FR). The conclusions above are unchanged.

## Consequences

- A weekly live refit fits seven models instead of one (seconds); a backtest is about seven times
  slower.
- The candidate grid is small on purpose: a larger grid selected on 91 days would overfit the
  validation window.
