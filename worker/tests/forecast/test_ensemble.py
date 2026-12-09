from collections.abc import Sequence
from datetime import date

import pytest

from worker.forecast.data import History
from worker.forecast.ensemble import Band, bands, daily_by_run, weighted_runs
from worker.forecast.outlook import build_outlook

DAY1, DAY2 = date(2026, 12, 9), date(2026, 12, 10)


def hourly(
    control: Sequence[float | None], member: Sequence[float | None]
) -> dict[str, Sequence[object]]:
    times = [f"{DAY1}T{h:02d}:00" for h in range(24)] + [f"{DAY2}T{h:02d}:00" for h in range(24)]
    return {"time": times, "wind_speed_100m": control, "wind_speed_100m_member01": member}


def test_daily_mean_or_sum_per_run_and_partial_days_are_skipped() -> None:
    control = [10.0] * 24 + [20.0] * 23 + [None]
    member = [12.0] * 48
    runs = daily_by_run(hourly(control, member), "wind_speed_100m")
    assert runs == [{DAY1: 10.0}, {DAY1: 12.0, DAY2: 12.0}]
    summed = daily_by_run(hourly(control, member), "wind_speed_100m", total=True)
    assert summed[1][DAY1] == pytest.approx(288.0)


def test_weighted_site_mean_per_run_on_common_days() -> None:
    site_a = [{DAY1: 10.0, DAY2: 1.0}, {DAY1: 20.0}]
    site_b = [{DAY1: 30.0}, {DAY1: 40.0}]
    runs = weighted_runs([site_a, site_b], [3.0, 1.0])
    assert runs == [{DAY1: 15.0}, {DAY1: 25.0}]
    with pytest.raises(ValueError):
        weighted_runs([site_a, [{DAY1: 1.0}]], [1.0, 1.0])


def test_band_is_the_10th_to_90th_percentile_of_the_runs() -> None:
    runs = [{DAY1: float(v)} for v in range(51)]
    band = bands(runs)[DAY1]
    assert band == Band(5.0, 25.0, 45.0, 51)
    assert bands([]) == {}


def test_outlook_rows_carry_the_band_of_their_day_only() -> None:
    rows = build_outlook(
        History({}),
        DAY1,
        {"de_wind": {DAY1: 20.0, DAY2: 25.0}},
        {"de_wind": {DAY2: Band(15.0, 24.0, 35.0, 51)}},
    )
    assert [r.ensemble for r in rows] == [None, Band(15.0, 24.0, 35.0, 51)]
