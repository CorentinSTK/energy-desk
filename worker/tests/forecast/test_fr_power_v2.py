from datetime import date, timedelta

from tests.forecast.test_engine import perturb_after, power_history
from worker.forecast.data import History, Series
from worker.forecast.models import fr_power
from worker.forecast.models.fr_power_v2 import (
    RTE_FORECAST,
    FrPowerDemandV2,
    anchor,
    features,
    observed_temperatures,
)


def with_rte(history: History) -> History:
    load = history[fr_power.TARGET]
    rte = Series(load.dates, [v + 100.0 for v in load.values])
    return History({**history.series, RTE_FORECAST: rte})


def model_for(history: History) -> FrPowerDemandV2:
    observed = observed_temperatures(history)
    # Fewer, faster trees: the tests check the plumbing, not the tuning.
    trees = {"max_iter": 80, "learning_rate": 0.2, "random_state": 0}
    return FrPowerDemandV2(set(), lambda issued, day: observed.get(day), "test weather", trees)


def test_features_and_weekly_anchor() -> None:
    row = features(
        date(2024, 1, 3), 1, [5.0, 4.0, 3.0, 2.0], 60_000, 59_000, 4.0, {date(2024, 1, 2)}
    )
    assert row[0] == 5.0 and row[2] == 10.0  # temperature, heating degrees below 15 °C
    assert row[1] == 0.5 * 5 + 0.3 * 4 + 0.15 * 3 + 0.05 * 2
    assert row[6] == 0.0 and row[7] == 1.0  # not a holiday; the day before is
    assert anchor(date(2024, 1, 3)) == date(2024, 1, 1)  # a Wednesday → that week's Monday


def test_learns_a_known_temperature_response_and_adds_the_rte_benchmark_at_one_day() -> None:
    history = with_rte(power_history())
    model = model_for(history)
    issued = date(2022, 2, 9)
    forecasts = model.forecast(history.as_of(model.cutoffs(issued)), issued)
    assert [f.horizon for f in forecasts] == list(range(1, 8))
    truth = history[fr_power.TARGET].as_dict()
    errors = [abs(f.point - truth[f.target]) / truth[f.target] for f in forecasts]
    assert max(errors) < 0.03
    assert forecasts[0].baselines["rte"] == truth[forecasts[0].target] + 100.0
    assert "rte" not in forecasts[1].baselines


def test_the_future_cannot_change_a_forecast() -> None:
    history = with_rte(power_history())
    issued = date(2021, 2, 10)
    model = model_for(history)
    cutoffs = model.cutoffs(issued)
    # Everything after the last published day may change, except RTE's forecast for tomorrow (which
    # is published on the issue day) and the target-day weather (given from outside).
    tampered = perturb_after(history, issued - timedelta(days=1))
    tampered = History({**tampered.series, RTE_FORECAST: history[RTE_FORECAST]})
    original = model.forecast(history.as_of(cutoffs), issued)
    assert original
    assert model_for(history).forecast(tampered.as_of(cutoffs), issued) == original
