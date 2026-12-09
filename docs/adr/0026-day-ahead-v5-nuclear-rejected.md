# ADR 0026 — Day-ahead version 5 (French nuclear output): rejected

- Status: rejected
- Date: 2026-12-09

## Context

French nuclear availability is the largest driver of French power prices that the day-ahead models
(versions 2–4) did not read. Free data has no availability forecast, but the realised nuclear output
(RTE éCO2mix via ODRÉ, `odre.fr.gen.nuclear`, Licence Ouverte) is in the database and very
persistent: outages last weeks.

## Decision tested

Version 5 = version 4 (nested hyperparameter selection, ADR 0023) plus two features: French nuclear
output on the day before the issue (complete at 22:30 UTC) and its change over a week. Both zones,
since France exports to Germany when its nuclear runs high. Adopt per zone only if it beats version
4 on the archived-weather backtest (Diebold-Mariano p < 0.05).

## Results (archived weather forecasts, 15 April 2024 – 8 December 2026, same targets)

| Zone | n | v5 MAE | v4 MAE | DM | p (v5 better) |
|---|---|---|---|---|---|
| DE-LU | 948 | 14.04 | 13.87 | +1.51 | 0.93 |
| FR | 949 | 15.53 | 15.39 | +1.04 | 0.85 |

Version 5 is slightly worse in both zones; not adopted. Version 4 stays live.

## Why, probably

The models already read the coupled zone's price and tomorrow's auction result, which price the
nuclear fleet's state at the issue date. Realised output adds nothing new; what would help is the
planned availability of the coming days (REMIT outage notices, EDF's availability forecast), which
is not available as free data with reuse terms checked.

## Consequences

- `DayAheadPriceV5` stays in the code as an alternative version (`--version 5`) so the test can be
  rerun; it is never issued live and no backtest of it is stored.
- One more test in the multiple-testing count of `docs/model-audit.md`.
