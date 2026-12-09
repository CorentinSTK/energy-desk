"""Hourly day-ahead model (ADR 0028): local days, no look-ahead, intervals, daily losses."""

from datetime import UTC, date, datetime, timedelta

import numpy as np
import pytest

from worker.forecast import hourly
from worker.forecast.hourly import (
    HOURS,
    HourForecast,
    HourlyPrice,
    backtest,
    complete_days,
    evaluate_daily,
    features,
    hour_ts,
    seasonal_shape,
    shape,
    with_hourly_interval,
)

START = date(2024, 1, 1)


Weather = dict[date, tuple[list[float], list[float]]]


def synthetic(days: int = 420, seed: int = 0) -> tuple[dict[date, list[float]], Weather]:
    """Prices whose shape follows the sun (midday dip) and whose level follows the wind."""
    rng = np.random.default_rng(seed)
    prices, weather = {}, {}
    for k in range(days):
        d = START + timedelta(days=k)
        wind = [20 + 10 * np.sin(k / 9) + rng.normal(0, 1) for _ in range(HOURS)]
        sun = [
            max(0.0, 400 * np.sin(np.pi * (h - 6) / 12)) * (1 + 0.5 * np.sin(k / 5))
            for h in range(HOURS)
        ]
        level = 100 - float(np.mean(wind))
        prices[d] = [
            level - 0.05 * sun[h] + (10 if 17 <= h <= 20 else 0) + rng.normal(0, 1)
            for h in range(HOURS)
        ]
        weather[d] = ([float(w) for w in wind], [float(s) for s in sun])
    return prices, weather


def test_local_days_need_24_hours_and_hours_map_to_utc() -> None:
    # 2026-03-29: clocks go forward in Berlin, the day has 23 hours and is left out.
    rows = [
        (datetime(2026, 3, 28, 23, tzinfo=UTC) + timedelta(hours=k), float(k)) for k in range(23)
    ]
    rows += [(datetime(2026, 1, 14, 23, tzinfo=UTC) + timedelta(hours=k), 1.0) for k in range(24)]
    days = complete_days(rows)
    assert list(days) == [date(2026, 1, 15)]
    assert hour_ts(date(2026, 1, 15), 0) == datetime(2026, 1, 14, 23, tzinfo=UTC)
    assert hour_ts(date(2026, 7, 15), 12) == datetime(2026, 7, 15, 10, tzinfo=UTC)


def test_shape_and_seasonal_shape_use_only_earlier_weeks() -> None:
    assert shape([1.0, 3.0]) == [-1.0, 1.0]
    prices, _ = synthetic(40)
    target = START + timedelta(days=35)
    expected = np.mean([shape(prices[target - timedelta(days=7 * k)]) for k in range(1, 5)], axis=0)
    assert seasonal_shape(prices, target) == pytest.approx(list(expected))
    assert seasonal_shape(prices, START + timedelta(days=20)) is None  # four weeks back missing


def test_features_need_tomorrow_and_have_one_row_per_hour() -> None:
    prices, weather = synthetic(40)
    target = START + timedelta(days=35)
    rows = features(prices, target, 80.0, weather[target], set())
    assert rows is not None and len(rows) == HOURS and all(len(r) == 16 for r in rows)
    gap = {d: p for d, p in prices.items() if d != target - timedelta(days=1)}
    assert features(gap, target, 80.0, weather[target], set()) is None


def levels_of(prices: dict[date, list[float]]) -> dict[date, float]:
    """A daily model's level forecasts, here the true mean plus a bias."""
    return {d: float(np.mean(p)) + 1.0 for d, p in prices.items()}


def model_for(
    prices: dict[date, list[float]], weather: Weather, levels: dict[date, float] | None = None
) -> HourlyPrice:
    return HourlyPrice(
        prices, levels or levels_of(prices), lambda issued, target: weather.get(target), set()
    )


def test_forecast_ignores_prices_after_tomorrow(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(hourly, "MIN_TRAINING_DAYS", 100)
    prices, weather = synthetic()
    issued = START + timedelta(days=300)
    levels = levels_of(prices)
    first = model_for(prices, weather, levels).forecast(issued)
    changed = dict(prices)
    for k in range(2, 60):  # the target and every later day
        changed[issued + timedelta(days=k)] = [9999.0] * HOURS
    second = model_for(changed, weather, levels).forecast(issued)
    assert len(first) == HOURS
    assert [f.point for f in first] == pytest.approx([f.point for f in second])
    assert first[0].target_ts == hour_ts(issued + timedelta(days=2), 0)
    assert first[5].baselines["naive"] == prices[issued + timedelta(days=1)][5]


def test_learned_shape_beats_tomorrows_prices(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(hourly, "MIN_TRAINING_DAYS", 100)
    prices, weather = synthetic()
    forecasts = backtest(
        model_for(prices, weather), prices, START + timedelta(days=300), START + timedelta(days=400)
    )
    [naive, seasonal] = evaluate_daily(forecasts, prices)
    assert naive.benchmark == "naive" and naive.days > 90
    assert naive.skill > 0.1 and naive.p_value is not None and naive.p_value < 0.01
    assert seasonal.benchmark == "seasonal"
    # Intervals appear once an hour has enough published errors, from earlier targets only.
    assert any(f.lo90 is not None for f in forecasts[-HOURS:])
    assert all(f.lo90 is None for f in forecasts[:HOURS])


def test_hourly_interval_needs_enough_errors_and_contains_the_point() -> None:
    f = HourForecast(START, START, 0, 50.0, {"naive": 40.0})
    assert with_hourly_interval(f, [1.0] * 10) == f
    g = with_hourly_interval(f, [float(e) for e in range(1, 101)])
    assert g.lo90 == 50.0 and g.hi90 is not None and g.hi90 > 140.0


def test_daily_loss_counts_only_days_with_all_24_hours() -> None:
    days = [START + timedelta(days=k) for k in (10, 11, 12)]
    prices = {d: [10.0] * HOURS for d in days}
    forecasts = [
        HourForecast(START, d, h, 12.0, {"naive": 15.0, "seasonal": 20.0})
        for d in days
        for h in range(HOURS if d != days[2] else HOURS - 1)
    ]
    naive, seasonal = evaluate_daily(forecasts, prices)
    assert (naive.days, naive.mae_model, naive.mae_benchmark) == (2, 2.0, 5.0)
    assert naive.skill == pytest.approx(0.6)
    assert seasonal.mae_benchmark == 10.0


def test_clock_change_days_are_neither_used_nor_forecast(monkeypatch: pytest.MonkeyPatch) -> None:
    assert not hourly.is_24_hour_day(date(2026, 3, 29))  # 23 hours
    assert not hourly.is_24_hour_day(date(2026, 10, 25))  # 25 hours
    assert hourly.is_24_hour_day(date(2026, 10, 26))
    # The 25-hour day has every local hour once at least: it must still be left out.
    start = datetime(2026, 10, 24, 22, tzinfo=UTC)
    rows = [(start + timedelta(hours=k), 1.0) for k in range(25)]
    assert complete_days(rows) == {}
    monkeypatch.setattr(hourly, "MIN_TRAINING_DAYS", 1)
    model = HourlyPrice({}, {}, lambda issued, target: None, set())
    assert model.forecast(date(2026, 3, 27)) == []


def test_live_issue_trains_on_archived_weather_and_forecasts_with_the_live_one() -> None:
    issued = date(2026, 12, 7)
    archived = {date(2026, 12, 1): ([1.0] * HOURS, [2.0] * HOURS)}
    live = {date(2026, 12, 9): ([3.0] * HOURS, [4.0] * HOURS)}
    weather = hourly.combined_weather(
        lambda day, target: archived.get(target),
        lambda day, target: live.get(target) if day == issued else None,
        issued,
    )
    assert weather(date(2026, 11, 29), date(2026, 12, 1)) == archived[date(2026, 12, 1)]
    assert weather(issued, date(2026, 12, 9)) == live[date(2026, 12, 9)]
