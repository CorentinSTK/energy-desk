"""Reading inputs from and writing forecasts to the database (migration 007)."""

import json
from collections.abc import Iterable, Sequence
from datetime import UTC, date, datetime, time
from typing import Protocol

import psycopg

from worker.forecast.core import Forecast, Model
from worker.forecast.data import History, Series
from worker.forecast.evaluation import BenchmarkEvaluation

#: Daily summaries of an hourly series, read as `<code>#<stat>` (version 3 price models).
HOURLY_STATS = {
    "max": "max(o.value)",
    "min": "min(o.value)",
    "negative_hours": "sum(case when o.value < 0 then 1 else 0 end)",
}
#: Days of hourly prices are delivery days in the market's local time.
HOURLY_STATS_TZ = "Europe/Berlin"


def _hourly_stat(conn: psycopg.Connection, code: str, stat: str) -> Series:
    rows = conn.execute(
        f"select (o.ts at time zone %s)::date, {HOURLY_STATS[stat]} from market.observations o"
        " join market.series s on s.id = o.series_id where s.code = %s group by 1 order by 1",
        (HOURLY_STATS_TZ, code),
    ).fetchall()
    return Series([r[0] for r in rows], [float(r[1]) for r in rows])


def load_history(conn: psycopg.Connection, codes: Iterable[str]) -> History:
    series: dict[str, Series] = {}
    for code in codes:
        if "#" in code:
            base, stat = code.split("#", 1)
            series[code] = _hourly_stat(conn, base, stat)
            continue
        rows = conn.execute(
            "select (o.ts at time zone 'UTC')::date, o.value from market.observations o"
            " join market.series s on s.id = o.series_id where s.code = %s order by o.ts",
            (code,),
        ).fetchall()
        series[code] = Series([r[0] for r in rows], [float(r[1]) for r in rows])
    return History(series)


def sync_model(conn: psycopg.Connection, model: Model) -> None:
    conn.execute(
        """
        insert into market.forecast_models (id, name, target_code, horizon_unit, description)
        values (%s, %s, %s, %s, %s)
        on conflict (id) do update set
            name = excluded.name, target_code = excluded.target_code,
            horizon_unit = excluded.horizon_unit, description = excluded.description
        """,
        (model.id, model.name, model.target_code, model.horizon_unit, model.description),
    )


def _timestamp(day: date, at: time = time(0, 0)) -> datetime:
    return datetime.combine(day, at, tzinfo=UTC)


def _row(
    model: Model, kind: str, f: Forecast, issued_at: datetime | None = None
) -> tuple[object, ...]:
    """Backtests are stamped at midnight of their simulated issue date; live forecasts at the real
    time they were made (`issued_at`)."""
    return (
        model.id,
        model.version,
        kind,
        issued_at or _timestamp(f.issued),
        _timestamp(f.target),
        f.horizon,
        f.point,
        f.lo90,
        f.hi90,
        json.dumps({k: v for k, v in f.baselines.items() if v is not None}),
        json.dumps(f.inputs),
    )


INSERT = """
    insert into market.forecasts (model_id, version, kind, issued_at, target_ts, horizon, point,
                                  lo90, hi90, baselines, inputs)
    values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
    on conflict (model_id, version, kind, issued_at, target_ts) do nothing
"""


def replace_backtest(conn: psycopg.Connection, model: Model, forecasts: Sequence[Forecast]) -> int:
    """Store a model version's backtest, replacing any earlier backtest of that version."""
    conn.execute(
        "delete from market.forecasts where model_id = %s and version = %s and kind = 'backtest'",
        (model.id, model.version),
    )
    with conn.cursor() as cur:
        cur.executemany(INSERT, [_row(model, "backtest", f) for f in forecasts])
    return len(forecasts)


def already_issued(conn: psycopg.Connection, model: Model, forecasts: Sequence[Forecast]) -> bool:
    """Whether a live forecast of this model version already exists for one of these (target,
    horizon) pairs. Keyed on what is forecast, not on the run's clock: a run GitHub starts after
    midnight still belongs to the previous evening's issue (see __main__.scheduled_issue_date)."""
    if not forecasts:
        return False
    pairs = [(_timestamp(f.target), f.horizon) for f in forecasts]
    row = conn.execute(
        "select exists (select 1 from market.forecasts f"
        " join unnest(%s::timestamptz[], %s::int[]) as p(target_ts, horizon)"
        "   on f.target_ts = p.target_ts and f.horizon = p.horizon"
        " where f.model_id = %s and f.version = %s and f.kind = 'live')",
        ([t for t, _ in pairs], [h for _, h in pairs], model.id, model.version),
    ).fetchone()
    return bool(row and row[0])


def issued_live_on(conn: psycopg.Connection, model: Model, day: date) -> bool:
    """Whether this model version already issued live forecasts on `day` (UTC)."""
    row = conn.execute(
        "select exists (select 1 from market.forecasts where model_id = %s and version = %s"
        " and kind = 'live' and (issued_at at time zone 'UTC')::date = %s)",
        (model.id, model.version, day),
    ).fetchone()
    return bool(row and row[0])


def insert_live(
    conn: psycopg.Connection, model: Model, forecasts: Sequence[Forecast], issued_at: datetime
) -> int:
    """Store live forecasts with the real time they were made. One issue per model and day: the
    caller checks `already_issued` first, so a re-run never adds a second set."""
    with conn.cursor() as cur:
        cur.executemany(INSERT, [_row(model, "live", f, issued_at) for f in forecasts])
        return len(forecasts)


def known_errors(conn: psycopg.Connection, model: Model) -> dict[int, list[float]]:
    """Errors (realised - point) of this version per horizon, for live intervals: the backtest's,
    then the live forecasts' on targets after the backtest, oldest first."""
    rows = conn.execute(
        "with b as (select horizon, target_ts, realised - point as e from web.forecasts"
        "   where model_id = %(m)s and version = %(v)s and kind = 'backtest'"
        "   and realised is not null),"
        " l as (select horizon, target_ts, realised - point as e from web.forecasts"
        "   where model_id = %(m)s and version = %(v)s and kind = 'live' and realised is not null"
        "   and target_ts > coalesce((select max(target_ts) from b), '-infinity'))"
        " select horizon, e from (select * from b union all select * from l) x"
        " order by horizon, target_ts",
        {"m": model.id, "v": model.version},
    ).fetchall()
    errors: dict[int, list[float]] = {}
    for horizon, error in rows:
        errors.setdefault(int(horizon), []).append(float(error))
    return errors


def scored_forecasts(
    conn: psycopg.Connection, model_id: str, version: str, kind: str
) -> tuple[list[Forecast], dict[date, float]]:
    """Forecasts of one model version and kind whose outcome is published, with the outcomes."""
    rows = conn.execute(
        "select (issued_at at time zone 'UTC')::date, (target_ts at time zone 'UTC')::date,"
        " horizon, point, lo90, hi90, baselines, realised from web.forecasts"
        " where model_id = %s and version = %s and kind = %s and realised is not null"
        " order by target_ts, horizon",
        (model_id, version, kind),
    ).fetchall()
    forecasts = [
        Forecast(
            issued=issued,
            target=target,
            horizon=int(horizon),
            point=float(point),
            baselines={k: float(v) for k, v in baselines.items() if v is not None},
            lo90=None if lo is None else float(lo),
            hi90=None if hi is None else float(hi),
        )
        for issued, target, horizon, point, lo, hi, baselines, _ in rows
    ]
    realised = {r[1]: float(r[7]) for r in rows}
    return forecasts, realised


def versions(conn: psycopg.Connection, model_id: str, kind: str) -> list[str]:
    rows = conn.execute(
        "select distinct version from market.forecasts where model_id = %s and kind = %s",
        (model_id, kind),
    ).fetchall()
    return sorted(str(r[0]) for r in rows)


class _Versioned(Protocol):
    id: str
    version: str


def replace_evaluations(
    conn: psycopg.Connection,
    model: _Versioned,
    kind: str,
    evaluations: Sequence[BenchmarkEvaluation],
) -> int:
    """Store the evaluations of one model version and kind, replacing the previous ones."""
    conn.execute(
        "delete from market.forecast_evaluations where model_id = %s and version = %s"
        " and kind = %s",
        (model.id, model.version, kind),
    )
    with conn.cursor() as cur:
        cur.executemany(
            "insert into market.forecast_evaluations (model_id, version, kind, horizon, benchmark,"
            " n, mae_model, mae_benchmark, skill, dm_stat, p_value)"
            " values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            [
                (
                    model.id,
                    model.version,
                    kind,
                    e.horizon,
                    e.benchmark,
                    e.n,
                    e.mae_model,
                    e.mae_benchmark,
                    e.skill,
                    e.dm.statistic if e.dm else None,
                    e.dm.p_value if e.dm else None,
                )
                for e in evaluations
            ],
        )
    return len(evaluations)
