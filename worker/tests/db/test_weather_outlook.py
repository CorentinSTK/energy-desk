"""Weather outlook (migration 014): the web view shows the latest issue only."""

from datetime import date

import psycopg

from worker.forecast import outlook


def test_view_shows_the_latest_issue_and_reruns_replace_it(conn: psycopg.Connection) -> None:
    def row(issued: date, value: float) -> outlook.OutlookRow:
        return outlook.OutlookRow(issued, "fr_temperature", issued, value, 5.0, 2.0, 8.0, "°C")

    outlook.store(conn, [row(date(2026, 12, 1), 1.0)])
    outlook.store(conn, [row(date(2026, 12, 2), 2.0)])
    outlook.store(conn, [row(date(2026, 12, 2), 3.0)])  # a re-run the same day
    rows = conn.execute("select issued_on, forecast from web.weather_outlook").fetchall()
    assert rows == [(date(2026, 12, 2), 3.0)]
