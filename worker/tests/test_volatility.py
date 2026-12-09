"""Volatility models of the Brent research note (ADR 0029)."""

import numpy as np
import pytest

from worker.volatility import (
    Garch,
    annualised_vol,
    forward_variance,
    garch_filter,
    garch_fit,
    garch_horizon,
    qlike,
    trailing_mean,
    walk_forward,
)


def simulated_garch(n: int, g: Garch, seed: int = 0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    r, s = np.empty(n), g.omega / (1 - g.persistence)
    for t in range(n):
        r[t] = np.sqrt(s) * rng.standard_normal()
        s = g.omega + g.alpha * r[t] ** 2 + g.beta * s
    return r


def test_target_is_the_next_days_squared_returns() -> None:
    r = np.array([1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0])
    target = forward_variance(r, 2)
    assert target[0] == 4 + 9 and target[4] == 36 + 49
    assert np.isnan(target[5]) and np.isnan(target[6])


def test_trailing_mean_uses_past_values_only() -> None:
    m = trailing_mean(np.array([1.0, 2.0, 3.0, 4.0]), 2)
    assert np.isnan(m[0]) and list(m[1:]) == [1.5, 2.5, 3.5]


def test_garch_recovers_its_parameters_and_reverts_to_the_long_run() -> None:
    true = Garch(0.05, 0.08, 0.9)
    g = garch_fit(simulated_garch(6000, true))
    assert g.alpha == pytest.approx(0.08, abs=0.03) and g.beta == pytest.approx(0.9, abs=0.04)
    long_run = true.omega / (1 - true.persistence)
    # From a high variance, the h-day sum lies between h x today's and h x the long-run level.
    assert long_run * 5 < garch_horizon(10 * long_run, true, 5) < 50 * long_run


def test_garch_filter_does_not_read_future_returns() -> None:
    r = simulated_garch(400, Garch(0.05, 0.08, 0.9))
    g = Garch(0.05, 0.08, 0.9)
    changed = r.copy()
    changed[300:] *= 10
    assert np.allclose(garch_filter(r, g)[:301], garch_filter(changed, g)[:301])


def test_qlike_is_zero_for_a_perfect_forecast_and_punishes_under_prediction_more() -> None:
    y = np.array([4.0])
    assert qlike(y, y)[0] == 0.0
    assert qlike(y, np.array([2.0]))[0] > qlike(y, np.array([8.0]))[0]
    assert annualised_vol(5.0)[()] == pytest.approx(np.sqrt(252))


def test_walk_forward_forecasts_ignore_later_years() -> None:
    r = simulated_garch(252 * 4, Garch(0.05, 0.08, 0.9), seed=1)
    years = [2020 + i // 252 for i in range(len(r))]
    first = walk_forward(years, r, 2022)
    changed = r.copy()
    changed[252 * 3 :] *= 5  # the last year changes
    second = walk_forward(years, changed, 2022)
    year_2022 = slice(252 * 2, 252 * 3 - 10)  # their targets end inside 2022
    for model in ("har", "garch", "ewma", "boosting"):
        assert np.allclose(first[model][year_2022], second[model][year_2022]), model
    assert np.all(np.isnan(first["har"][: 252 * 2]))
