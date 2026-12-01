"""Forecast evaluations (migration 013): stored per version, kind, horizon and benchmark."""

from datetime import UTC, date, datetime, timedelta

import psycopg

from tests.db.test_forecasts import CODE, add, model  # noqa: F401  (fixture)
from tests.db.test_seasonal import insert_values
from worker.forecast import registry
from worker.forecast.evaluation import evaluate_benchmarks


class _Model:
    id = "test_model"
    version = "v1"


def test_evaluations_round_trip_and_intervals_view(conn: psycopg.Connection, model: str) -> None:  # noqa: F811
    found = conn.execute("select id from market.series where code = %s", (CODE,)).fetchone()
    assert found is not None
    start = date(2026, 1, 2)
    days = [start + timedelta(days=i) for i in range(30)]
    insert_values(conn, int(found[0]), {d: 100.0 + i % 3 for i, d in enumerate(days)})
    for i, d in enumerate(days):
        add(
            conn,
            model,
            kind="backtest",
            target=datetime(d.year, d.month, d.day, tzinfo=UTC),
            point=100.0 + i % 3 + 0.5,
            interval=(98.0, 104.0),
            baselines={"naive": 95.0},
        )
    forecasts, realised = registry.scored_forecasts(conn, model, "v1", "backtest")
    assert len(forecasts) == 30 and realised[date(2026, 1, 2)] == 100.0
    evaluations = evaluate_benchmarks(forecasts, realised)
    registry.replace_evaluations(conn, _Model(), "backtest", evaluations)
    row = conn.execute(
        "select benchmark, n, skill, p_value from web.forecast_evaluations where model_id = %s",
        (model,),
    ).fetchone()
    assert row is not None and row[0] == "naive" and row[1] == 30
    assert row[2] > 0.8 and row[3] < 0.001
    # Replacing keeps one row per benchmark. (target.replace(day - 1) in add() needs days >= 2.)
    registry.replace_evaluations(conn, _Model(), "backtest", evaluations)
    count = conn.execute("select count(*) from market.forecast_evaluations").fetchone()
    assert count == (1,)
    interval = conn.execute(
        "select n, coverage90, mean_width, interval_score from web.forecast_intervals"
        " where model_id = %s",
        (model,),
    ).fetchone()
    assert interval == (30, 1.0, 6.0, 6.0)
