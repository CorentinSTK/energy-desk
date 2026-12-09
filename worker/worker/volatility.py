"""Forecasting the realised volatility of a daily price series (ADR 0029, Brent research note).

The target at day t is the realised variance of the next H trading days, the sum of their squared
daily log returns (in % squared). Daily closes are the only free official data, so this is the
standard "daily realised variance" proxy: noisy, which is why the evaluation uses the QLIKE loss
(Patton 2011), whose ranking of forecasts is not distorted by that noise.

Models, all fitted on data known at the forecast date:

- naive: the realised variance of the last H days;
- EWMA: RiskMetrics exponential smoothing of squared returns, lambda 0.94;
- GARCH(1,1): Gaussian maximum likelihood, H-day sum of the variance path;
- HAR (Corsi 2009): log of the next-H-day mean variance on the logs of the last 1, 5 and 22 days'
  mean squared returns, ordinary least squares;
- HAR-L: HAR plus the latest negative return and the mean negative return over five days
  (leverage: falls raise volatility more than rises);
- gradient boosting on the HAR inputs, the 66-day variance, the latest return and its negative part;
- hybrid: HAR plus shallow, heavily regularised boosting on the HAR's residuals.

Log-models are turned back into variances with the log-normal correction exp(sigma^2 / 2). Every
setting is fixed before the evaluation; nothing is tuned on the test years.
"""

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
import numpy.typing as npt
from scipy.optimize import minimize
from sklearn.ensemble import HistGradientBoostingRegressor  # type: ignore[import-untyped]

Array = npt.NDArray[np.float64]

HORIZON = 5
EWMA_LAMBDA = 0.94
TRADING_DAYS = 252
FIT_YEARS = 15
MODELS = ("naive", "ewma", "garch", "har", "har_l", "boosting", "hybrid")


def log_returns(prices: Sequence[float]) -> Array:
    """Daily log returns in %."""
    p = np.asarray(prices, dtype=float)
    return np.diff(np.log(p)) * 100


def trailing_mean(x: Array, k: int) -> Array:
    """Mean of the last k values (NaN before k are available)."""
    out = np.full(len(x), np.nan)
    c = np.cumsum(np.insert(x, 0, 0.0))
    out[k - 1 :] = (c[k:] - c[:-k]) / k
    return out


def forward_variance(r: Array, h: int = HORIZON) -> Array:
    """Target: sum of squared returns over the next h days (NaN at the end)."""
    out = np.full(len(r), np.nan)
    r2 = r**2
    for t in range(len(r) - h):
        out[t] = float(np.sum(r2[t + 1 : t + 1 + h]))
    return out


def ewma_variance(r: Array, lam: float = EWMA_LAMBDA, warmup: int = 22) -> Array:
    """RiskMetrics variance known at the close of each day."""
    v = np.empty(len(r))
    v[0] = float(np.mean(r[:warmup] ** 2))
    for t in range(1, len(r)):
        v[t] = lam * v[t - 1] + (1 - lam) * r[t] ** 2
    return v


@dataclass(frozen=True)
class Garch:
    omega: float
    alpha: float
    beta: float

    @property
    def persistence(self) -> float:
        return self.alpha + self.beta


def garch_filter(r: Array, g: Garch) -> Array:
    """Conditional variance of each day given the days before it; the last value is tomorrow's."""
    s = np.empty(len(r) + 1)
    s[0] = float(np.var(r[:TRADING_DAYS]))  # the first year only: no later return leaks in
    for t in range(len(r)):
        s[t + 1] = g.omega + g.alpha * r[t] ** 2 + g.beta * s[t]
    return s


def garch_fit(r: Array) -> Garch:
    """Gaussian maximum likelihood (Nelder-Mead), stationarity imposed."""
    v0 = float(np.var(r))

    def nll(theta: Array) -> float:
        g = Garch(*theta)
        if g.omega <= 0 or g.alpha < 0 or g.beta < 0 or g.persistence >= 0.999:
            return 1e10
        s = garch_filter(r, g)[:-1]
        return float(0.5 * np.sum(np.log(s) + r**2 / s))

    res = minimize(nll, [v0 * 0.05, 0.08, 0.9], method="Nelder-Mead", options={"maxiter": 2000})
    return Garch(*res.x)


def garch_horizon(next_variance: float, g: Garch, h: int = HORIZON) -> float:
    """Sum of the expected variances of the next h days, mean-reverting to the long-run level."""
    long_run = g.omega / (1 - g.persistence)
    total, s = 0.0, next_variance
    for _ in range(h):
        total += s
        s = long_run + g.persistence * (s - long_run)
    return total


def qlike(realised: Array, forecast: Array) -> Array:
    """QLIKE loss per day: y/f - log(y/f) - 1 (zero for a perfect forecast)."""
    ratio = realised / forecast
    return ratio - np.log(ratio) - 1


def annualised_vol(variance_h: Array | float, h: int = HORIZON) -> Array:
    """Annualised volatility in % from an h-day variance in %²."""
    return np.sqrt(np.asarray(variance_h) * TRADING_DAYS / h)


@dataclass(frozen=True)
class Features:
    """Inputs known at each day's close."""

    rv1: Array
    rv5: Array
    rv22: Array
    rv66: Array
    ewma: Array
    r: Array
    neg: Array
    neg5: Array

    def har(self) -> Array:
        return np.column_stack(
            [np.ones(len(self.r)), np.log(self.rv1 + 1e-4), np.log(self.rv5), np.log(self.rv22)]
        )

    def har_l(self) -> Array:
        return np.column_stack([self.har(), self.neg, self.neg5])

    def trees(self) -> Array:
        return np.column_stack(
            [
                np.log(self.rv1 + 1e-4),
                np.log(self.rv5),
                np.log(self.rv22),
                np.log(self.rv66),
                self.r,
                self.neg,
                np.log(self.ewma),
            ]
        )


def features(r: Array) -> Features:
    r2 = r**2
    neg = np.minimum(r, 0)
    return Features(
        rv1=r2,
        rv5=trailing_mean(r2, 5),
        rv22=trailing_mean(r2, 22),
        rv66=trailing_mean(r2, 66),
        ewma=ewma_variance(r),
        r=r,
        neg=neg,
        neg5=trailing_mean(neg, 5),
    )


def _ols(x: Array, y: Array) -> tuple[Array, float]:
    beta, *_ = np.linalg.lstsq(x, y, rcond=None)
    return beta, float(np.var(y - x @ beta))


def walk_forward(
    years: Sequence[int], r: Array, start_year: int, h: int = HORIZON
) -> dict[str, Array]:
    """Forecasts of every model for each day from `start_year`, refitted at each new year on the
    FIT_YEARS years before it, using only targets fully known before the year starts."""
    n = len(r)
    target = forward_variance(r, h)
    f = features(r)
    out = {m: np.full(n, np.nan) for m in MODELS}
    year_of = np.asarray(years)
    first_usable = 66
    for year in sorted({y for y in years if y >= start_year}):
        days = np.where(year_of == year)[0]
        first = int(days[0])
        lo = max(first_usable, first - TRADING_DAYS * FIT_YEARS)
        train = np.arange(lo, first - h)  # their target ends before the year's first day
        train = train[~np.isnan(target[train])]
        y_log = np.log(target[train] / h)
        har_x, harl_x, tree_x = f.har(), f.har_l(), f.trees()
        b_har, s_har = _ols(har_x[train], y_log)
        b_harl, s_harl = _ols(harl_x[train], y_log)
        boost = HistGradientBoostingRegressor(
            max_iter=300, learning_rate=0.03, max_leaf_nodes=15, min_samples_leaf=50, random_state=0
        )
        boost.fit(tree_x[train], y_log)
        s_boost = float(np.var(y_log - boost.predict(tree_x[train])))
        residual = y_log - har_x[train] @ b_har
        hybrid = HistGradientBoostingRegressor(
            max_iter=150, learning_rate=0.02, max_leaf_nodes=7, min_samples_leaf=200, random_state=0
        )
        hybrid.fit(tree_x[train], residual)
        s_hybrid = float(np.var(residual - hybrid.predict(tree_x[train])))
        g = garch_fit(r[lo:first])
        path = garch_filter(r, g)  # path[t + 1]: variance of day t + 1 from returns up to t
        for t in days:
            out["naive"][t] = f.rv5[t] * h
            out["ewma"][t] = f.ewma[t] * h
            out["garch"][t] = garch_horizon(path[t + 1], g, h)
            out["har"][t] = h * np.exp(har_x[t] @ b_har + s_har / 2)
            out["har_l"][t] = h * np.exp(harl_x[t] @ b_harl + s_harl / 2)
            out["boosting"][t] = h * np.exp(boost.predict(tree_x[t : t + 1])[0] + s_boost / 2)
            out["hybrid"][t] = h * np.exp(
                har_x[t] @ b_har + hybrid.predict(tree_x[t : t + 1])[0] + s_hybrid / 2
            )
    return out
