# Model audit

Every statistical method the site uses, the assumption it makes, how that assumption was tested and
the verdict. Last reviewed 3 December 2026. Forecast models have their own ADRs (0016, 0018, 0020,
0021, 0023, 0024); this page covers them briefly and the descriptive methods in full.

## Summary

| Method | Where | Verdict | Change made |
|---|---|---|---|
| Latest-move z-score (`move_z`) | Home, Today, Data | Biased as a probability, fine as a scale | Labelled as a scale; empirical tail rates published |
| 5-year norm, min–max range | Market charts | Sound if read as a range of five years | None (labels already say "range") |
| 5-year percentile | Today, Data | Sound, descriptive | None |
| Seasonal deviation (% of norm) | Today, Data | Sound; unstable when the norm is near zero | None (null when the norm is 0) |
| Screener ranking | Today | Sound given the z-score caveat | None |
| Freight disruption threshold (−40 %) | Freight | Calibrated on known events | None |
| Lab backtester | Lab | Sound; Sharpe ratio lacked significance | Probabilistic Sharpe ratio added |
| Forecast evaluation (DM, conformal) | Forecasts | Sound | ADR 0018 |
| Many versions tested | Forecasts | p-values are per test | Bonferroni reading below |
| Day-ahead price backtests | Forecasts | Used a perfect weather forecast | Archived forecasts (ADR 0021 revision) |
| Day-ahead hyperparameters | Forecasts | Fixed once, not validated | Nested selection, version 4 (ADR 0023) |
| Day-ahead French nuclear input | Forecasts | Realised output adds nothing (p = 0.93, 0.85) | Version 5 rejected (ADR 0026) |
| EU storage forecast | Forecasts | Sound; richer versions do worse or no better | None (ADR 0024) |

## Latest-move z-score

**Method.** The latest change divided by the sample standard deviation of the changes over the year
before it (at least 20 changes). Migration 006, precomputed by 010.

**Assumption.** Read as "a 3σ move", a z-score implies a probability only if changes are roughly
normal and their volatility stable over the year.

**Test.** `scripts/research_move_z.py`: every non-hourly series in the snapshot (444 with enough
history, six years), each change scaled by the previous year's changes, three ways.

| Median across series | Excess kurtosis | Beyond 2 | Beyond 3 |
|---|---|---|---|
| Normal distribution | 0 | 4.6 % | 0.27 % |
| Standard deviation (site) | 4.6 | 6.4 % | 2.0 % |
| Median absolute deviation × 1.4826 | | 15.4 % | 7.0 % |
| EWMA, λ = 0.94 (RiskMetrics) | | 6.3 % | 1.7 % |

Daily series: kurtosis 3.5, beyond 3 on 1.7 % of days; weekly series: kurtosis 6.2, 2.8 %.

**Verdict.** Changes are fat-tailed: a "3σ" move happens about seven times more often than a normal
distribution says. The robust scale is far worse: it ignores the tails when sizing the scale, so it
flags 15 % of days beyond 2. The EWMA scale, which follows volatility clustering, barely helps.
The z-score is fine as a common scale for ranking moves across series of different units; it is not
a probability.

**Change.** The methodology page states the empirical rates and that the z-score is never turned
into odds. The screener's threshold of 2 flags about 6 % of days per series, close to its intent.

## 5-year norm and range

**Method.** Mean, minimum and maximum of the same calendar day (or ISO week) over the previous five
years, at least three of them present.

**Verdict.** Five values do not support a confidence band; the charts call the shaded area the
five-year range and the dashed line the mean, which is what they are. The "% vs 5-year average"
deviation is undefined when the mean is zero (it is then null) and large when the mean is small
(for example net flows): read it with the absolute value beside it.

## 5-year percentile

**Method.** Share of the past five years' values at or below the latest one.

**Verdict.** Descriptive and assumption-free. For seasonal series it mixes seasons (a winter low
storage level ranks low against summer highs), which is why the seasonal deviation is shown beside
it. For trending series (US production) a high percentile reflects the trend.

## Screener ranking (Today)

**Method.** Each fresh official series is ranked by the larger of |z| / 2 and its distance from the
middle of its five-year range (`apps/web/src/lib/today/screen.ts`); unofficial futures are left out
(contract rolls create false jumps).

**Verdict.** A ranking, not a test, so the z-score caveat above only scales how often a series shows
up. Fat tails mean a few volatile series (day-ahead prices) appear often; that is what a desk wants
to see.

## Freight disruption threshold

**Method.** A chokepoint is disrupted when tanker transits over the latest seven days are at least
40 % below the norm of the same days (`apps/web/src/lib/freight/route-map.ts`).

**Test.** Every day since January 2022, every chokepoint (PortWatch):

| Chokepoint | Days at or below −40 % | Episodes |
|---|---|---|
| Bab el-Mandeb | 579 | From 18 January 2024 (Red Sea attacks) |
| Hormuz | 275 | From 23 December 2025 |
| Panama | 18 | January – February 2024 (drought restrictions) |
| Cape of Good Hope | 28 | Short, scattered episodes |
| Suez | 16 | Short episodes during the Red Sea crisis |
| Malacca, Gibraltar | 0 | |

**Verdict.** The threshold catches the known disruptions from their start and rarely fires
otherwise (1st percentile of deviations: −16 % to −18 % on undisturbed straits). Kept.

## Lab backtester

**Method.** Decisions at the close of day t from the signal at t, executed at the close of t + 1;
P&L in the series' unit after a round-trip cost; history split 70 / 30 into tuning and control
periods; Sharpe ratio of daily P&L annualised with the series' observations per year
(`apps/web/src/lib/lab/backtest.ts`).

**Verdict.** No look-ahead (tested); the split is the right defence against data mining. Missing: any
measure of whether a Sharpe ratio is distinguishable from luck on a short or lumpy record.

**Change.** The results table shows P(Sharpe > 0), the probabilistic Sharpe ratio of Bailey and
López de Prado (2012), which accounts for the record's length, skewness and kurtosis; it assumes one
rule tried, which the table says. Tested against known values of the normal distribution and for the
expected effect of negative skew.

## Forecasts

- **Evaluation** (ADR 0018): Diebold-Mariano with the Harvey-Leybourne-Newbold correction and
  overlap-robust variance for multi-step horizons; split-conformal 90 % intervals, locally scaled for
  prices (backtest coverage 89–91 %).
- **French demand** (ADR 0020): archived weather forecasts in backtests, bias-corrected by lead;
  hyperparameters chosen before the evaluation period.
- **Day-ahead prices** (ADRs 0021, 0023): backtests now use archived wind, sunshine and temperature
  forecasts as issued (from April 2024); hyperparameters chosen inside the walk-forward.
- **EU storage** (ADR 0024): beats the seasonal trajectory by 18 % (p < 0.0001); trees and a linear
  extension with LNG and temperature did not beat it.
- **US crude stocks**: retired, no skill against no change (p = 0.87).

## Multiple testing

Each model change was kept only if a Diebold-Mariano test against the previous version gave p < 0.05.
Across the forecasts, about a dozen such tests have been run (day-ahead versions 2 to 5 in two zones,
French demand version 2, two richer storage versions, the hourly model), so a few p-values below 0.05
are expected by chance alone. With a Bonferroni threshold of 0.05 / 12 ≈ 0.004:

- **Survive**: day-ahead version 4 against version 3 (p = 0.0003 in DE-LU, < 0.0001 in FR), version 4
  against the baselines, French demand against RTE and the baselines, the hourly model against its
  baselines (all p < 0.0001).
- **Do not survive**: version 3 against version 2 in DE-LU (p = 0.011) and version 4 against
  version 2 in France (p = 0.022). Read as likely, not established.

Version 3 was first tested on the observed weather, then again on the archived forecasts, which
decided; since version 4, settings are chosen inside the walk-forward and never on the evaluation
period (nested selection, ADR 0023), which is the main defence. The
Bonferroni reading is conservative because the tests are positively correlated.
