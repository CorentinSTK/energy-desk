"""Forecast evaluation beyond MAE: significance against each benchmark, and interval quality.

- Diebold-Mariano test (Diebold and Mariano, 1995) with the small-sample correction of Harvey,
  Leybourne and Newbold (1997): is the model's loss significantly lower than a benchmark's on the
  same targets? Forecast errors h steps ahead overlap, so the loss differential is autocorrelated up
  to lag h-1; its variance uses the autocovariances up to that lag (rectangular kernel, as in the
  original test) and falls back to a Bartlett kernel if that estimate is not positive.
- Pinball (quantile) loss and the interval score of Gneiting and Raftery (2007): the interval score
  rewards narrow intervals and penalises every miss by its distance, so a model cannot look good by
  giving very wide intervals.

All functions are pure; inputs are aligned arrays of the same targets.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Literal

import numpy as np
import numpy.typing as npt
from scipy import stats

from worker.forecast.core import Forecast

Loss = Literal["abs", "squared"]
#: Aligned values: a list or a numpy array.
Values = Sequence[float] | npt.NDArray[np.float64]

#: Fewer paired forecasts than this give no test: the statistic would mean nothing.
MIN_PAIRS = 30
#: Nominal coverage of the stored intervals (5th to 95th percentile).
INTERVAL_ALPHA = 0.10


@dataclass(frozen=True)
class DmResult:
    n: int
    #: HLN-corrected statistic; negative means the model's loss is lower than the benchmark's.
    statistic: float
    #: One-sided p-value of "the model is better" (Student t with n-1 degrees of freedom).
    p_value: float
    mean_loss_model: float
    mean_loss_benchmark: float


def _loss(errors: npt.NDArray[np.float64], loss: Loss) -> npt.NDArray[np.float64]:
    return np.abs(errors) if loss == "abs" else errors**2


def _long_run_variance(d: npt.NDArray[np.float64], max_lag: int) -> float:
    """Variance of the mean of `d` times n, from autocovariances up to `max_lag`."""
    n = d.size
    centred = d - d.mean()
    gamma = [float(centred @ centred) / n]
    gamma += [float(centred[k:] @ centred[:-k]) / n for k in range(1, max_lag + 1)]
    rectangular = gamma[0] + 2 * sum(gamma[1:])
    if rectangular > 0:
        return rectangular
    bartlett = gamma[0] + 2 * sum((1 - k / (max_lag + 1)) * g for k, g in enumerate(gamma[1:], 1))
    return bartlett


def diebold_mariano(
    errors_model: Values,
    errors_benchmark: Values,
    horizon: int,
    loss: Loss = "abs",
) -> DmResult | None:
    """Test whether the model beats the benchmark on paired errors (same targets, same order).

    Returns None with fewer than MIN_PAIRS pairs or when the losses are identical.
    """
    e1 = np.asarray(errors_model, dtype=float)
    e2 = np.asarray(errors_benchmark, dtype=float)
    if e1.shape != e2.shape:
        raise ValueError("errors must be paired")
    n = e1.size
    if n < MIN_PAIRS:
        return None
    l1, l2 = _loss(e1, loss), _loss(e2, loss)
    d = l1 - l2
    variance = _long_run_variance(d, max(horizon - 1, 0))
    if variance <= 0:
        return None
    dm = d.mean() / np.sqrt(variance / n)
    h = horizon
    correction = np.sqrt((n + 1 - 2 * h + h * (h - 1) / n) / n)
    statistic = float(dm * correction)
    return DmResult(
        n=n,
        statistic=statistic,
        p_value=float(stats.t.cdf(statistic, df=n - 1)),
        mean_loss_model=float(l1.mean()),
        mean_loss_benchmark=float(l2.mean()),
    )


def pinball(realised: Values, quantile: Values, tau: float) -> float:
    """Mean pinball loss of a `tau` quantile forecast."""
    y = np.asarray(realised, dtype=float)
    q = np.asarray(quantile, dtype=float)
    diff = y - q
    return float(np.mean(np.maximum(tau * diff, (tau - 1) * diff)))


def interval_score(
    realised: Values,
    lower: Values,
    upper: Values,
    alpha: float = INTERVAL_ALPHA,
) -> float:
    """Mean interval score of central (1 - alpha) intervals (lower is better)."""
    y = np.asarray(realised, dtype=float)
    lo = np.asarray(lower, dtype=float)
    hi = np.asarray(upper, dtype=float)
    below = (lo - y) * (y < lo)
    above = (y - hi) * (y > hi)
    return float(np.mean((hi - lo) + (2 / alpha) * (below + above)))


@dataclass(frozen=True)
class BenchmarkEvaluation:
    horizon: int
    benchmark: str
    n: int
    mae_model: float
    mae_benchmark: float
    #: 1 - MAE model / MAE benchmark, on the same targets.
    skill: float | None
    dm: DmResult | None


def _evaluate(
    horizon: int, name: str, triples: list[tuple[date, float, float]]
) -> BenchmarkEvaluation:
    """Scores of (target, model error, benchmark error) triples, in target order for the DM test."""
    triples = sorted(triples, key=lambda t: t[0])
    e_model = [t[1] for t in triples]
    e_bench = [t[2] for t in triples]
    mae_m = float(np.mean(np.abs(e_model)))
    mae_b = float(np.mean(np.abs(e_bench)))
    return BenchmarkEvaluation(
        horizon=horizon,
        benchmark=name,
        n=len(triples),
        mae_model=mae_m,
        mae_benchmark=mae_b,
        skill=1 - mae_m / mae_b if mae_b > 0 else None,
        dm=diebold_mariano(e_model, e_bench, horizon),
    )


def evaluate_benchmarks(
    forecasts: Sequence[Forecast], realised: Mapping[date, float]
) -> list[BenchmarkEvaluation]:
    """Every (horizon, benchmark) pair found in the forecasts' baselines, on the targets where the
    model, the benchmark and the outcome all exist. Pairs are ordered by target date, as the DM
    variance assumes a time series."""
    rows: dict[tuple[int, str], list[tuple[date, float, float]]] = {}
    for f in forecasts:
        y = realised.get(f.target)
        if y is None:
            continue
        for name, value in f.baselines.items():
            if value is None:
                continue
            rows.setdefault((f.horizon, name), []).append((f.target, f.point - y, value - y))
    return [_evaluate(h, name, triples) for (h, name), triples in sorted(rows.items())]


def compare_forecasts(
    model: Sequence[Forecast],
    benchmark: Sequence[Forecast],
    realised: Mapping[date, float],
    name: str,
) -> list[BenchmarkEvaluation]:
    """The model against another model's forecasts (e.g. an earlier version), per horizon, on the
    (target, horizon) pairs both forecast and whose outcome is known."""
    other = {(f.target, f.horizon): f.point for f in benchmark}
    rows: dict[int, list[tuple[date, float, float]]] = {}
    for f in model:
        y = realised.get(f.target)
        b = other.get((f.target, f.horizon))
        if y is None or b is None:
            continue
        rows.setdefault(f.horizon, []).append((f.target, f.point - y, b - y))
    return [_evaluate(h, name, triples) for h, triples in sorted(rows.items())]
