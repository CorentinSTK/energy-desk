"""Weather outlook (migrations 014, 015): the web view shows the latest issue only, with the
ensemble band."""

from datetime import date

import psycopg
import pytest

from worker.forecast import outlook
from worker.forecast.ensemble import Band


def test_view_shows_the_latest_issue_and_reruns_replace_it(conn: psycopg.Connection) -> None:
    def row(issued: date, value: float) -> outlook.OutlookRow:
        return outlook.OutlookRow(issued, "fr_temperature", issued, value, 5.0, 2.0, 8.0, "°C")

    outlook.store(conn, [row(date(2026, 12, 1), 1.0)])
    outlook.store(conn, [row(date(2026, 12, 2), 2.0)])
    outlook.store(conn, [row(date(2026, 12, 2), 3.0)])  # a re-run the same day
    rows = conn.execute("select issued_on, forecast from web.weather_outlook").fetchall()
    assert rows == [(date(2026, 12, 2), 3.0)]


def test_ensemble_band_is_stored_and_must_be_ordered(conn: psycopg.Connection) -> None:
    day = date(2026, 12, 9)
    band = Band(20.0, 25.0, 31.0, 51)
    outlook.store(
        conn, [outlook.OutlookRow(day, "de_wind", day, 24.0, 26.0, 15.0, 40.0, "km/h", band)]
    )
    row = conn.execute(
        "select ensemble_p10, ensemble_p50, ensemble_p90, ensemble_members from web.weather_outlook"
    ).fetchone()
    assert row == (20.0, 25.0, 31.0, 51)
    with pytest.raises(psycopg.errors.CheckViolation):
        outlook.store(
            conn,
            [
                outlook.OutlookRow(
                    day, "de_wind", day, 24.0, None, None, None, "km/h", Band(30.0, 25.0, 31.0, 51)
                )
            ],
        )
