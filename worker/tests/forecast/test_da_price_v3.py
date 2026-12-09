from datetime import date, timedelta

import numpy as np
import pytest

from tests.forecast.test_da_price import synthetic_history
from worker.forecast.data import History, Series
from worker.forecast.models import da_price
from worker.forecast.models.da_price import observed_weather
from worker.forecast.models.da_price_v3 import (
    CANDIDATES,
    CARBON,
    FEATURE_NAMES,
    FEATURE_NAMES_V5,
    HOURLY_CODES,
    NUCLEAR,
    PRICE_CODES,
    TTF,
    DayAheadPriceV3,
    DayAheadPriceV5,
    inputs_v3,
)

ZONE = da_price.ZONES["de_lu"]


def v3_history() -> History:
    """The v2 synthetic market, plus a coupled French price, hourly stats, gas and carbon."""
    base = synthetic_history(noise=2.0)
    price = base[PRICE_CODES["de_lu"]]
    dates = price.dates
    extra = {
        PRICE_CODES["fr"]: Series(dates, [v + 5 for v in price.values]),
        f"{HOURLY_CODES['de_lu']}#max": Series(dates, [v + 30 for v in price.values]),
        f"{HOURLY_CODES['de_lu']}#min": Series(dates, [v - 30 for v in price.values]),
        f"{HOURLY_CODES['de_lu']}#negative_hours": Series(dates, [0.0] * len(dates)),
        TTF: Series(
            [d for d in dates if d.weekday() < 5], [40.0] * sum(d.weekday() < 5 for d in dates)
        ),
        CARBON: Series(dates, [70.0] * len(dates)),
    }
    return History({**base.series, **extra})


def test_inputs_and_cutoffs() -> None:
    model = DayAheadPriceV3(ZONE, observed_weather(v3_history(), french=False), set())
    issued = date(2022, 6, 15)
    cutoffs = model.cutoffs(issued)
    assert set(cutoffs) == set(inputs_v3(ZONE))
    # Tomorrow's auction results are known in both zones; gas and carbon closed today.
    assert cutoffs[PRICE_CODES["fr"]] == issued + timedelta(days=1)
    assert cutoffs[f"{HOURLY_CODES['de_lu']}#max"] == issued + timedelta(days=1)
    assert cutoffs[TTF] == issued
    # Observed weather is published late.
    assert cutoffs[da_price.WIND_SITES[0]] == issued - timedelta(days=da_price.WEATHER_LAG_DAYS)


def test_forecasts_the_day_after_tomorrow_and_learns_wind() -> None:
    history = v3_history()
    trees = {"max_iter": 150, "learning_rate": 0.1, "random_state": 0}
    model = DayAheadPriceV3(ZONE, observed_weather(history, french=False), set(), trees)
    issued = date(2022, 11, 16)
    [f] = model.forecast(history.as_of(model.cutoffs(issued)), issued)
    assert f.target == issued + timedelta(days=2) and f.horizon == 2
    truth = history[ZONE.price_code].get(f.target)
    naive = f.baselines["naive"]
    assert truth is not None and naive is not None
    assert abs(f.point - truth) < abs(naive - truth) or abs(f.point - truth) < 5
    assert f.inputs["price_tomorrow"] == pytest.approx(naive, abs=0.01)
    assert len(FEATURE_NAMES) == 23


def test_nested_selection_picks_the_candidate_that_validates_best() -> None:
    from worker.forecast.models.da_price_v3 import select_candidate

    rng = np.random.default_rng(0)
    end = date(2024, 12, 31)
    days_ = [end - timedelta(days=k) for k in range(600)][::-1]
    x = rng.normal(size=(600, 1))
    y = 3 * x[:, 0] + rng.normal(scale=0.1, size=600)
    stump = {"max_iter": 1, "learning_rate": 0.01, "max_depth": 1, "random_state": 0}
    good = {"max_iter": 100, "learning_rate": 0.1, "random_state": 0}
    rows = x.tolist()
    assert select_candidate(rows, list(y), days_, end, ((90, stump), (90, good))) == 1
    assert select_candidate(rows, list(y), days_, end, ((90, good), (90, stump))) == 0


def test_nested_selection_never_reads_after_the_refit_day() -> None:
    from worker.forecast.models.da_price_v3 import select_candidate

    end = date(2024, 12, 31)
    days_ = [end - timedelta(days=k) for k in range(600)][::-1]
    rows = [[float(i % 7)] for i in range(600)]
    ys = [float(i % 7) for i in range(600)]
    cands = (
        (90, {"max_iter": 1, "learning_rate": 0.01, "max_depth": 1, "random_state": 0}),
        (90, {"max_iter": 50, "learning_rate": 0.1, "random_state": 0}),
    )
    # Rows after `end` (none here) cannot matter; with the validation window empty, the first wins.
    assert select_candidate(rows, ys, days_, end, cands) == 1
    assert select_candidate(rows, ys, days_, end - timedelta(days=700), cands) == 0


def test_version_4_selects_at_refit_and_records_the_choice() -> None:
    from worker.forecast.models.da_price_v3 import DayAheadPriceV4

    history = v3_history()
    small = (
        (90, {"max_iter": 20, "learning_rate": 0.1, "max_leaf_nodes": 7, "random_state": 0}),
        (180, {"max_iter": 20, "learning_rate": 0.1, "max_leaf_nodes": 15, "random_state": 0}),
    )
    model = DayAheadPriceV4(ZONE, observed_weather(history, french=False), set(), small)
    issued = date(2022, 11, 16)
    [f] = model.forecast(history.as_of(model.cutoffs(issued)), issued)
    assert model.version == "4"
    assert str(f.inputs["selected"]).startswith(("half-life 90 d", "half-life 180 d"))


def v5_history(gap: date | None = None) -> History:
    """The v3 market plus French nuclear output (MW), optionally missing one day."""
    base = v3_history()
    dates = base[PRICE_CODES["de_lu"]].dates
    kept = [d for d in dates if d != gap]
    nuclear = Series(kept, [40_000.0 + 100 * (d.toordinal() % 30) for d in kept])
    return History({**base.series, NUCLEAR: nuclear})


def test_v5_reads_nuclear_up_to_the_day_before_the_issue() -> None:
    history = v5_history()
    model = DayAheadPriceV5(ZONE, observed_weather(history, french=False), set(), CANDIDATES[:1])
    issued = date(2022, 11, 16)
    assert model.cutoffs(issued)[NUCLEAR] == issued - timedelta(days=1)
    assert NUCLEAR in model.inputs and model.inputs[: len(inputs_v3(ZONE))] == inputs_v3(ZONE)
    [f] = model.forecast(history.as_of(model.cutoffs(issued)), issued)
    assert f.inputs["selected"]
    row = model._row(
        history,
        f.target,
        observed_weather(history, False)(issued, [f.target])[0][f.target],
        observed_weather(history, False)(issued, [issued + timedelta(days=1)])[0][
            issued + timedelta(days=1)
        ],
    )
    assert row is not None and len(row) == len(FEATURE_NAMES_V5) == 25
    latest = issued - timedelta(days=1)
    expected = history[NUCLEAR].get(latest)
    week_before = history[NUCLEAR].get(latest - timedelta(days=7))
    assert expected is not None and week_before is not None
    assert row[-2:] == [expected, expected - week_before]


def test_v5_issues_nothing_without_the_nuclear_value() -> None:
    issued = date(2022, 11, 16)
    history = v5_history(gap=issued - timedelta(days=1))
    model = DayAheadPriceV5(ZONE, observed_weather(history, french=False), set(), CANDIDATES[:1])
    assert model.forecast(history.as_of(model.cutoffs(issued)), issued) == []
