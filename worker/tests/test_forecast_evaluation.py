from datetime import date, timedelta

import numpy as np
import pytest

from worker.forecast.core import Forecast
from worker.forecast.evaluation import (
    MIN_PAIRS,
    diebold_mariano,
    evaluate_benchmarks,
    interval_score,
    pinball,
)


def test_dm_needs_enough_pairs_and_paired_inputs() -> None:
    assert diebold_mariano([1.0] * (MIN_PAIRS - 1), [2.0] * (MIN_PAIRS - 1), 1) is None
    with pytest.raises(ValueError):
        diebold_mariano([1.0, 2.0], [1.0], 1)


def test_dm_identical_losses_give_no_test() -> None:
    e = list(np.random.default_rng(0).normal(size=100))
    assert diebold_mariano(e, e, 1) is None


def test_dm_horizon_one_matches_a_one_sample_t_statistic() -> None:
    rng = np.random.default_rng(1)
    e1, e2 = rng.normal(0, 1, 400), rng.normal(0, 1.3, 400)
    result = diebold_mariano(e1, e2, 1)
    assert result is not None
    d = np.abs(e1) - np.abs(e2)
    # h = 1: no autocovariance terms; the HLN factor is sqrt((n - 1) / n) and the variance uses 1/n.
    expected = d.mean() / np.sqrt(d.var() / d.size) * np.sqrt((d.size - 1) / d.size)
    assert result.statistic == pytest.approx(expected)


def test_dm_detects_a_clearly_better_model() -> None:
    rng = np.random.default_rng(2)
    result = diebold_mariano(rng.normal(0, 1, 300), rng.normal(0, 2, 300), 1)
    assert result is not None and result.p_value < 0.001 and result.statistic < 0


def test_dm_one_sided_p_value_is_high_for_a_worse_model() -> None:
    rng = np.random.default_rng(3)
    result = diebold_mariano(rng.normal(0, 2, 300), rng.normal(0, 1, 300), 1)
    assert result is not None and result.p_value > 0.99


def test_dm_size_is_close_to_nominal_with_overlapping_errors() -> None:
    """Null of equal accuracy, MA(h-1) errors: a 5 % test rejects about 5 % of the time."""
    rng = np.random.default_rng(4)
    horizon, n, trials = 7, 300, 600
    kernel = np.ones(horizon) / np.sqrt(horizon)
    rejections = 0
    for _ in range(trials):
        shocks = rng.normal(size=(2, n + horizon - 1))
        e1 = np.convolve(shocks[0], kernel, mode="valid")
        e2 = np.convolve(shocks[1], kernel, mode="valid")
        result = diebold_mariano(e1, e2, horizon)
        rejections += result is not None and result.p_value < 0.05
    assert 0.02 <= rejections / trials <= 0.09


def test_pinball_and_interval_score() -> None:
    assert pinball([10.0], [8.0], 0.9) == pytest.approx(1.8)
    assert pinball([10.0], [12.0], 0.9) == pytest.approx(0.2)
    # Inside: width only. Outside by 1 with alpha 0.1: width + 20 * 1.
    assert interval_score([5.0], [4.0], [6.0]) == pytest.approx(2.0)
    assert interval_score([7.0], [4.0], [6.0]) == pytest.approx(22.0)


def test_evaluate_benchmarks_pairs_every_baseline_by_horizon() -> None:
    start = date(2024, 1, 1)
    rng = np.random.default_rng(5)
    forecasts, realised = [], {}
    for i in range(60):
        day = start + timedelta(days=i)
        y = float(rng.normal(100, 10))
        realised[day] = y
        forecasts.append(
            Forecast(
                issued=day - timedelta(days=1),
                target=day,
                horizon=1,
                point=y + float(rng.normal(0, 1)),
                baselines={"naive": y + float(rng.normal(0, 5)), "rte": None},
            )
        )
    [result] = evaluate_benchmarks(forecasts, realised)
    assert result.benchmark == "naive" and result.n == 60 and result.horizon == 1
    assert result.skill is not None and result.skill > 0.5
    assert result.dm is not None and result.dm.p_value < 0.001
