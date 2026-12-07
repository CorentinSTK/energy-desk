"""Price-model weather as known at issue time: lead choice, bias correction, no look-ahead."""

from datetime import date, timedelta

from worker.forecast.data import History, Series, days
from worker.forecast.models import da_price
from worker.forecast.price_weather import observed_index, price_weather

ISSUED = date(2024, 6, 1)
START = ISSUED - timedelta(days=120)


def history(end: date) -> History:
    dates = days(START, end)
    return History(
        {c: Series(dates, [20.0] * len(dates)) for c in da_price.WIND_SITES}
        | {c: Series(dates, [10.0] * len(dates)) for c in da_price.SOLAR_SITES}
    )


def by_lead(value: float, last_week: float, lead_value: dict[date, float]) -> dict[date, float]:
    """A forecast `value` on every archive day, `last_week` in the week before the issue."""
    out = {d: (last_week if (ISSUED - d).days <= 7 else value) for d in days(START, ISSUED)}
    return out | lead_value


def test_backtest_reads_each_lead_and_removes_its_bias() -> None:
    tomorrow, target = ISSUED + timedelta(days=1), ISSUED + timedelta(days=2)
    # Lead 1 forecasts 2 km/h too much, lead 2 4 km/h; the week before the issue (not yet observed)
    # is ignored; the target day's own value is what the forecast said.
    wind = {
        1: by_lead(22.0, 99.0, {tomorrow: 30.0}),
        2: by_lead(24.0, 99.0, {target: 40.0}),
    }
    solar = {1: by_lead(11.0, 0.0, {tomorrow: 5.0}), 2: by_lead(11.0, 0.0, {target: 5.0})}
    weather = price_weather(wind, solar, history(ISSUED), None, "archived")
    out, label = weather(ISSUED, [tomorrow, target])
    assert label == "archived"
    assert out[tomorrow].wind == 28.0
    assert out[target].wind == 36.0
    assert out[target].solar == 4.0


def test_observed_weather_after_the_issue_does_not_change_the_forecast() -> None:
    target = ISSUED + timedelta(days=2)
    wind = {1: by_lead(20.0, 20.0, {}), 2: by_lead(20.0, 20.0, {target: 30.0})}
    solar = {1: by_lead(10.0, 10.0, {}), 2: by_lead(10.0, 10.0, {target: 3.0})}
    short = price_weather(wind, solar, history(ISSUED - timedelta(days=8)), None, "")
    full = price_weather(wind, solar, history(ISSUED + timedelta(days=30)), None, "")
    assert short(ISSUED, [target])[0] == full(ISSUED, [target])[0]


def test_live_reads_the_current_forecast_and_only_the_bias_from_the_archive() -> None:
    target = ISSUED + timedelta(days=2)
    wind = {2: by_lead(23.0, 23.0, {target: 0.0})}
    solar = {2: by_lead(10.0, 10.0, {target: 0.0})}
    weather = price_weather(
        wind, solar, history(ISSUED), None, "live", live=({target: 33.0}, {target: 6.0})
    )
    out, _ = weather(ISSUED, [target])
    assert out[target].wind == 30.0
    assert out[target].solar == 6.0


def test_no_value_without_enough_days_to_estimate_the_bias() -> None:
    target = ISSUED + timedelta(days=2)
    wind = {2: {target: 30.0}}
    solar = {2: {target: 3.0}}
    out, _ = price_weather(wind, solar, history(ISSUED), None, "")(ISSUED, [target])
    assert out == {}


def test_observed_index_needs_every_site() -> None:
    h = history(START + timedelta(days=2))
    assert len(observed_index(h, da_price.WIND_SITES)) == 3
