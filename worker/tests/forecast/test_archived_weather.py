from datetime import date

import pytest

from worker.forecast.archived_weather import daily_means_by_lead, weighted_by_lead


def body(day_values: dict[str, list[float | None]], leads: int = 2) -> dict[str, object]:
    times = [f"{d}T{h:02d}:00" for d, vs in day_values.items() for h in range(len(vs))]
    flat = [v for vs in day_values.values() for v in vs]
    hourly: dict[str, object] = {"time": times}
    for lead in range(1, leads + 1):
        hourly[f"temperature_2m_previous_day{lead}"] = [
            None if v is None else v + lead for v in flat
        ]
    return {"hourly": hourly}


def test_daily_means_per_lead_need_a_full_local_day() -> None:
    b = body({"2024-01-01": [1.0] * 24, "2024-01-02": [2.0] * 20 + [None] * 4})
    out = daily_means_by_lead(b, "temperature_2m", leads=(1, 2))
    assert out[1] == {date(2024, 1, 1): 2.0}  # 20 hours is not a day
    assert out[2] == {date(2024, 1, 1): 3.0}


def test_daily_sums_for_irradiance() -> None:
    b = body({"2024-06-01": [100.0] * 24})
    out = daily_means_by_lead(b, "temperature_2m", leads=(1,), total=True)
    assert out[1] == {date(2024, 6, 1): 101.0 * 24}  # hourly W/m² summed: Wh/m²


def test_a_missing_lead_fails_loudly() -> None:
    with pytest.raises(ValueError):
        daily_means_by_lead(body({"2024-01-01": [1.0] * 24}, leads=1), "temperature_2m", (1, 2))


def test_weighted_mean_over_locations_on_common_days() -> None:
    d1, d2 = date(2024, 1, 1), date(2024, 1, 2)
    per = {"a": {1: {d1: 10.0, d2: 0.0}}, "b": {1: {d1: 0.0}}}
    assert weighted_by_lead(per, {"a": 3.0, "b": 1.0}) == {1: {d1: 7.5}}


def test_lead_bias_uses_a_window_that_ends_a_week_before_the_issue() -> None:
    from datetime import timedelta

    from worker.forecast.archived_weather import corrected_forecast, lead_bias

    issued = date(2024, 6, 1)
    days = [issued - timedelta(days=k) for k in range(1, 120)]
    observed = {d: 10.0 for d in days}
    # +1 °C bias in the window, +50 °C in the last week (must be ignored).
    forecasts = {d: 11.0 if (issued - d).days > 7 else 60.0 for d in days}
    assert lead_bias(forecasts, observed, issued) == 1.0
    target = issued + timedelta(days=2)
    by_lead = {2: {**forecasts, target: 15.0}}
    assert corrected_forecast(by_lead, observed, issued, target) == 14.0
    # Too few days in the window: no corrected value rather than an uncorrected one.
    assert lead_bias({days[10]: 11.0}, observed, issued) is None
