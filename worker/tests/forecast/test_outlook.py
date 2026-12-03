from datetime import date

import pytest

from tests.forecast.test_engine import power_history
from worker.forecast.outlook import build_outlook, normals


def test_normals_are_five_prior_years_of_the_same_day() -> None:
    history = power_history()  # French temperatures, 2015-2022
    mean, low, high = normals(history, "fr_temperature", date(2022, 1, 15))
    assert mean is not None and low is not None and high is not None
    assert low <= mean <= high
    # Before three prior years exist there is no normal.
    assert normals(history, "fr_temperature", date(2016, 1, 15)) == (None, None, None)


def test_outlook_keeps_days_from_the_issue_day_with_units() -> None:
    history = power_history()
    rows = build_outlook(
        history,
        date(2022, 1, 15),
        {
            "fr_temperature": {
                date(2022, 1, 14): 1.0,
                date(2022, 1, 15): 2.0,
                date(2022, 1, 16): 3.0,
            }
        },
    )
    assert [r.target_day for r in rows] == [date(2022, 1, 15), date(2022, 1, 16)]
    assert all(r.unit == "°C" for r in rows)
    assert rows[0].forecast == pytest.approx(2.0)
