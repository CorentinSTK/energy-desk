"""What every forecast model provides, the forecast record, and empirical 90% intervals."""

from abc import ABC, abstractmethod
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from typing import Any

import numpy as np

from worker.forecast.data import History

# Intervals need this many past errors for the same horizon; with fewer, no interval is given.
MIN_ERRORS_FOR_INTERVAL = 50
#: Central 90 % intervals.
INTERVAL_ALPHA = 0.10


@dataclass(frozen=True)
class Forecast:
    """One forecast of the target series at `target`, issued on `issued`."""

    issued: date
    target: date
    horizon: int
    point: float
    baselines: Mapping[str, float | None]
    inputs: Mapping[str, Any] = field(default_factory=dict)
    lo90: float | None = None
    hi90: float | None = None


class Model(ABC):
    id: str
    name: str
    target_code: str
    horizon_unit: str  # "day" or "week"
    version: str
    description: str
    #: Every series the model reads.
    inputs: Sequence[str]
    #: Interval scaling (ADR 0018): None = empirical quantiles of past errors; an integer S =
    #: errors normalised by the mean absolute error of the S errors known before each one, for
    #: targets whose volatility changes by regime (power prices).
    interval_scale_window: int | None = None

    @abstractmethod
    def cutoffs(self, issued: date) -> dict[str, date]:
        """Last observation date of each input that was published when issuing on `issued`."""

    @abstractmethod
    def forecast(self, history: History, issued: date) -> list[Forecast]:
        """Forecasts made on `issued` from `history`, which only holds what was known then."""

    def issue_dates(self, start: date, end: date) -> list[date]:
        """Dates on which the model issues forecasts (daily unless overridden)."""
        from worker.forecast.data import days

        return days(start, end)


def conformal_quantiles(scores: Sequence[float]) -> tuple[float, float]:
    """Lower and upper bounds of a central (1 - INTERVAL_ALPHA) interval from past scores, with the
    split-conformal finite-sample correction: the upper level is ceil((n + 1)(1 - alpha / 2)) / n,
    so the interval covers at least its nominal level when the scores are exchangeable."""
    n = len(scores)
    upper_level = min(1.0, np.ceil((n + 1) * (1 - INTERVAL_ALPHA / 2)) / n)
    low, high = np.quantile(np.asarray(scores, dtype=float), (1 - upper_level, upper_level))
    return float(low), float(high)


def with_interval(
    forecast: Forecast, errors: Sequence[float], scale_window: int | None = None
) -> Forecast:
    """Add a 90 % interval from past errors (realised - point) for the same horizon, oldest first.

    Without `scale_window`: empirical quantiles of the errors (no normality assumption). With it:
    each error is divided by the mean absolute error of the `scale_window` errors before it, the
    quantiles of these normalised scores are taken, and they are multiplied by the mean absolute
    error of the latest `scale_window` errors, so the interval widens when recent errors are large.
    The interval is widened to include the point if all past errors had the same sign. Without
    enough past errors the forecast has no interval rather than a guessed one.
    """
    e = np.asarray(errors, dtype=float)
    if scale_window is None:
        if e.size < MIN_ERRORS_FOR_INTERVAL:
            return forecast
        low, high = conformal_quantiles(list(e))
    else:
        if e.size < MIN_ERRORS_FOR_INTERVAL + scale_window:
            return forecast
        scales = np.array(
            [np.mean(np.abs(e[j - scale_window : j])) for j in range(scale_window, e.size)]
        )
        if np.any(scales <= 0):
            return forecast
        scores = e[scale_window:] / scales
        now = float(np.mean(np.abs(e[-scale_window:])))
        q_low, q_high = conformal_quantiles(list(scores))
        low, high = q_low * now, q_high * now
    return Forecast(
        issued=forecast.issued,
        target=forecast.target,
        horizon=forecast.horizon,
        point=forecast.point,
        baselines=forecast.baselines,
        inputs=forecast.inputs,
        lo90=forecast.point + min(low, 0.0),
        hi90=forecast.point + max(high, 0.0),
    )
