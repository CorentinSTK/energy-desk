from datetime import date, timedelta

import pytest

from tests.forecast.test_da_price import synthetic_history
from worker.forecast.data import History, Series
from worker.forecast.models import da_price
from worker.forecast.models.da_price import observed_weather
from worker.forecast.models.da_price_v3 import (
    CARBON,
    FEATURE_NAMES,
    HOURLY_CODES,
    PRICE_CODES,
    TTF,
    DayAheadPriceV3,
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
