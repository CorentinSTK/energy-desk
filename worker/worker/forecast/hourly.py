"""Hourly day-ahead prices, Germany-Luxembourg (ADR 0028).

Same issue time and target as the daily model (ADR 0016): the evening after the noon auction has
priced tomorrow, for the day after (horizon 2). The hourly forecast is the daily model's forecast
of the base price (the level) plus a forecast of each hour's gap from the day's mean (the shape):

    price(D, h) = level(D) + shape(D, h)

The shape comes from gradient-boosted trees (absolute-error loss) on the hour, weekdays and
holidays, the season, the target day's hourly wind and sunshine as forecast two days before,
tomorrow's known hourly shape and the mean shape of the same weekday over the four previous weeks.
It is refitted on the first of each month on every complete earlier day. Weather is the raw
forecast in training and in use (archived Open-Meteo Previous Runs at lead 2 in backtests, the
current forecast live), so the trees learn on the same kind of input they are given.

Prices are hourly local (Europe/Berlin) days: days with 23 or 25 hours (clock changes) are neither
forecast nor used. Intervals are split-conformal per hour of the day, from that hour's errors over
the previous year. The evaluation uses the mean absolute error over each day's 24 hours as the loss,
so the Diebold-Mariano test runs on daily losses: hours of one day share their errors.

Baselines stored with each hour: `naive`, tomorrow's price at the same hour (known at issue), and
`seasonal`, the price at the same hour a week before the target.
"""

import argparse
import json
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import httpx
import numpy as np
import psycopg
from sklearn.ensemble import HistGradientBoostingRegressor  # type: ignore[import-untyped]

from worker.forecast.archived_weather import PREVIOUS_RUNS_URL, TIMEOUT, WINDOW_DAYS
from worker.forecast.core import MIN_ERRORS_FOR_INTERVAL, conformal_quantiles
from worker.forecast.evaluation import diebold_mariano
from worker.forecast.price_weather import site_locations
from worker.http_client import get_json, make_client

MODEL_ID = "de_lu_da_price_hourly"
VERSION = "1"
NAME = "Germany-Luxembourg day-ahead hourly prices"
TARGET_CODE = "smard.de_lu.price_da"
LEVEL_MODEL = "de_lu_da_price"
HORIZON = 2
HOURS = 24
BERLIN = ZoneInfo("Europe/Berlin")
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
#: Archived 100 m wind forecasts start in March 2024 (ADR 0021).
WEATHER_START = date(2024, 3, 1)
SEASONAL_WEEKS = 4
MIN_TRAINING_DAYS = 150
INTERVAL_DAYS = 365
TREES: Mapping[str, float | int | str] = {
    "max_iter": 400,
    "learning_rate": 0.05,
    "max_leaf_nodes": 31,
    "min_samples_leaf": 40,
    "loss": "absolute_error",
    "random_state": 0,
}
DESCRIPTION = (
    "Germany-Luxembourg day-ahead price for each hour, two days ahead: the daily model's base "
    "price "
    "plus each hour's gap from the daily mean, from gradient-boosted trees on the hour, weekday, "
    "season, hourly wind and sunshine forecasts and tomorrow's known hourly shape."
)

#: Complete local days: {day: 24 hourly prices}.
Prices = Mapping[date, Sequence[float]]
#: Hourly site-mean weather of a target day as known at issue: (wind km/h, radiation W/m²) x 24.
HourlyWeather = Callable[[date, date], tuple[list[float], list[float]] | None]


@dataclass(frozen=True)
class HourForecast:
    issued: date
    target: date
    hour: int
    point: float
    baselines: Mapping[str, float]
    inputs: Mapping[str, object] = field(default_factory=dict)
    lo90: float | None = None
    hi90: float | None = None

    @property
    def target_ts(self) -> datetime:
        return hour_ts(self.target, self.hour)


def hour_ts(day: date, hour: int) -> datetime:
    """UTC start of local hour `hour` of `day` (a 24-hour day, so no ambiguous hour)."""
    return datetime.combine(day, time(hour), tzinfo=BERLIN).astimezone(UTC)


def is_24_hour_day(day: date) -> bool:
    """Whether the local Berlin day lasts 24 hours (not a clock-change day)."""
    start = datetime.combine(day, time(0), tzinfo=BERLIN).astimezone(UTC)
    end = datetime.combine(day + timedelta(days=1), time(0), tzinfo=BERLIN).astimezone(UTC)
    return end - start == timedelta(hours=HOURS)


def complete_days(rows: Sequence[tuple[datetime, float]]) -> dict[date, list[float]]:
    """Hourly UTC observations grouped into local 24-hour days that have every hour. Clock-change
    days are left out: a 25-hour day repeats a local hour, a 23-hour day lacks one."""
    by_day: dict[date, dict[int, float]] = {}
    for ts, value in rows:
        local = ts.astimezone(BERLIN)
        if not is_24_hour_day(local.date()):
            continue
        by_day.setdefault(local.date(), {})[local.hour] = float(value)
    return {
        d: [h[k] for k in range(HOURS)]
        for d, h in by_day.items()
        if sorted(h) == list(range(HOURS))
    }


def shape(prices: Sequence[float]) -> list[float]:
    """Each hour's gap from the day's mean."""
    mean = float(np.mean(prices))
    return [p - mean for p in prices]


def seasonal_shape(prices: Prices, target: date) -> list[float] | None:
    """Mean shape of the same weekday over the SEASONAL_WEEKS weeks before the target (all known
    at issue: the latest is a week before the target, five days before the issue)."""
    past = [target - timedelta(days=7 * k) for k in range(1, SEASONAL_WEEKS + 1)]
    if not all(p in prices for p in past):
        return None
    shapes = np.asarray([shape(prices[p]) for p in past])
    return [float(v) for v in shapes.mean(axis=0)]


def features(
    prices: Prices,
    target: date,
    level: float,
    weather: tuple[list[float], list[float]],
    holidays: set[date],
) -> list[list[float]] | None:
    """24 feature rows of a target day, from what is known on its issue day."""
    tomorrow = target - timedelta(days=1)
    seasonal = seasonal_shape(prices, target)
    if tomorrow not in prices or seasonal is None:
        return None
    wind, sun = weather
    known = shape(prices[tomorrow])
    sun_total = float(np.sum(sun))
    wind_mean = float(np.mean(wind))
    day_of_year = target.timetuple().tm_yday
    season = (np.sin(2 * np.pi * day_of_year / 365.25), np.cos(2 * np.pi * day_of_year / 365.25))
    return [
        [
            float(h),
            float(target.weekday()),
            float(tomorrow.weekday()),
            1.0 if target in holidays else 0.0,
            1.0 if tomorrow in holidays else 0.0,
            float(season[0]),
            float(season[1]),
            sun[h],
            wind[h],
            wind_mean,
            sun_total,
            known[h],
            seasonal[h],
            level,
            float(np.mean(prices[tomorrow])),
            sun[h] / sun_total if sun_total > 0 else 0.0,
        ]
        for h in range(HOURS)
    ]


def refit_anchor(issued: date) -> date:
    """Refits happen on the first of each month."""
    return issued.replace(day=1)


class HourlyPrice:
    """The shape model: fitted on complete earlier days, applied to one target at a time."""

    def __init__(
        self,
        prices: Prices,
        levels: Mapping[date, float],
        weather: HourlyWeather,
        holidays: set[date],
    ) -> None:
        self._prices = prices
        self._levels = levels
        self._weather = weather
        self._holidays = holidays
        self._fits: dict[date, HistGradientBoostingRegressor | None] = {}

    def _training(self, anchor: date) -> tuple[np.ndarray, np.ndarray]:
        """Rows of every target known by the refit: the target and the weather it was given are
        before the refit's issue day."""
        xs, ys = [], []
        for target in sorted(self._prices):
            if target > anchor - timedelta(days=HORIZON) or target not in self._levels:
                continue
            weather = self._weather(target - timedelta(days=HORIZON), target)
            if weather is None:
                continue
            rows = features(self._prices, target, self._levels[target], weather, self._holidays)
            if rows is None:
                continue
            xs.extend(rows)
            ys.extend(shape(self._prices[target]))
        return np.asarray(xs, dtype=float), np.asarray(ys, dtype=float)

    def _fit(self, issued: date) -> HistGradientBoostingRegressor | None:
        anchor = refit_anchor(issued)
        if anchor not in self._fits:
            x, y = self._training(anchor)
            model = None
            if len(y) >= MIN_TRAINING_DAYS * HOURS:
                model = HistGradientBoostingRegressor(**TREES)
                model.fit(x, y)
            self._fits = {anchor: model}
        return self._fits[anchor]

    def forecast(self, issued: date, prices: Prices | None = None) -> list[HourForecast]:
        """24 forecasts for the day after tomorrow, or none if an input is missing.

        `prices` are the prices known on the issue day (default: all, for backtests that already
        hold only earlier days for the features used)."""
        known = prices if prices is not None else self._prices
        target = issued + timedelta(days=HORIZON)
        tomorrow = issued + timedelta(days=1)
        if not is_24_hour_day(target):
            return []  # clock change: not forecast (ADR 0028)
        level = self._levels.get(target)
        weather = self._weather(issued, target)
        if level is None or weather is None or tomorrow not in known:
            return []
        rows = features(known, target, level, weather, self._holidays)
        model = self._fit(issued)
        if rows is None or model is None:
            return []
        shapes = model.predict(np.asarray(rows))
        week_before = known.get(target - timedelta(days=7))
        return [
            HourForecast(
                issued=issued,
                target=target,
                hour=h,
                point=level + float(shapes[h]),
                baselines={
                    "naive": known[tomorrow][h],
                    **({"seasonal": week_before[h]} if week_before is not None else {}),
                },
                inputs={
                    "level": round(level, 2),
                    "shape": round(float(shapes[h]), 2),
                    "wind_kmh": round(weather[0][h], 1),
                    "radiation_wm2": round(weather[1][h], 1),
                    "refitted_on": refit_anchor(issued).isoformat(),
                },
            )
            for h in range(HOURS)
        ]


def with_hourly_interval(f: HourForecast, errors: Sequence[float]) -> HourForecast:
    """90 % split-conformal interval from this hour's past errors (realised - point)."""
    if len(errors) < MIN_ERRORS_FOR_INTERVAL:
        return f
    low, high = conformal_quantiles(list(errors))
    return HourForecast(
        f.issued,
        f.target,
        f.hour,
        f.point,
        f.baselines,
        f.inputs,
        lo90=f.point + min(low, 0.0),
        hi90=f.point + max(high, 0.0),
    )


def backtest(model: HourlyPrice, prices: Prices, since: date, until: date) -> list[HourForecast]:
    """Walk-forward: each issue day sees prices up to tomorrow only; intervals from the errors of
    targets already published at issue, over the previous year."""
    out: list[HourForecast] = []
    by_target: dict[date, list[HourForecast]] = {}
    errors: dict[int, list[tuple[date, float]]] = {h: [] for h in range(HOURS)}
    issued = since
    while issued <= until:
        # On the issue day, tomorrow's auction is published: that target's errors become known.
        published = issued + timedelta(days=1)
        if published in prices:
            for f in by_target.get(published, []):
                errors[f.hour].append((published, prices[published][f.hour] - f.point))
        known = {d: p for d, p in prices.items() if d <= published}
        for f in model.forecast(issued, known):
            start = published - timedelta(days=INTERVAL_DAYS)
            past = [e for d, e in errors[f.hour] if d > start]
            g = with_hourly_interval(f, past)
            out.append(g)
            by_target.setdefault(g.target, []).append(g)
        issued += timedelta(days=1)
    return out


@dataclass(frozen=True)
class DailyLossEvaluation:
    benchmark: str
    days: int
    mae_model: float
    mae_benchmark: float
    skill: float
    dm_stat: float | None
    p_value: float | None


def evaluate_daily(forecasts: Sequence[HourForecast], prices: Prices) -> list[DailyLossEvaluation]:
    """Model against each baseline on days where all 24 hours of both are known: the loss of a
    day is its mean absolute hourly error; Diebold-Mariano on those daily losses."""
    by_day: dict[date, list[HourForecast]] = {}
    for f in forecasts:
        by_day.setdefault(f.target, []).append(f)
    out = []
    for name in ("naive", "seasonal"):
        model_loss, bench_loss = [], []
        for day in sorted(by_day):
            hours = by_day[day]
            if (
                day not in prices
                or len(hours) != HOURS
                or any(name not in f.baselines for f in hours)
            ):
                continue
            real = prices[day]
            model_loss.append(float(np.mean([abs(real[f.hour] - f.point) for f in hours])))
            bench_loss.append(
                float(np.mean([abs(real[f.hour] - f.baselines[name]) for f in hours]))
            )
        if len(model_loss) < 2:
            continue
        dm = diebold_mariano(model_loss, bench_loss, HORIZON)
        mae_m, mae_b = float(np.mean(model_loss)), float(np.mean(bench_loss))
        out.append(
            DailyLossEvaluation(
                name,
                len(model_loss),
                mae_m,
                mae_b,
                1 - mae_m / mae_b if mae_b > 0 else 0.0,
                dm.statistic if dm else None,
                dm.p_value if dm else None,
            )
        )
    return out


# Inputs ------------------------------------------------------------------------------------------


def _site_mean_hours(
    bodies: Sequence[Mapping[str, object]], key: str
) -> dict[tuple[date, int], float]:
    """Mean over sites of each local hour every site has."""
    acc: dict[tuple[date, int], list[float]] = {}
    for body in bodies:
        hourly = body["hourly"]
        assert isinstance(hourly, Mapping)
        for t, v in zip(hourly["time"], hourly[key], strict=True):
            if v is not None:
                acc.setdefault((date.fromisoformat(t[:10]), int(t[11:13])), []).append(float(v))
    return {k: float(np.mean(v)) for k, v in acc.items() if len(v) == len(bodies)}


def _locations(kind: str) -> tuple[str, str]:
    sites = site_locations(kind)
    return ",".join(lat for lat, _ in sites.values()), ",".join(lon for _, lon in sites.values())


def _day(hours: Mapping[tuple[date, int], float], day: date) -> list[float] | None:
    values = [hours.get((day, h)) for h in range(HOURS)]
    return None if any(v is None for v in values) else [float(v) for v in values if v is not None]


def archived_weather(client: httpx.Client, start: date, end: date) -> HourlyWeather:
    """Hourly site-mean wind and radiation of each day as forecast two days before (Previous Runs
    API, `<variable>_previous_day2`), fetched once for [start, end]."""
    hours: dict[str, dict[tuple[date, int], float]] = {}
    for kind, variable in (("wind100", "wind_speed_100m"), ("radiation", "shortwave_radiation")):
        lat, lon = _locations(kind)
        key = f"{variable}_previous_day{HORIZON}"
        hours[kind] = {}
        window = start
        while window <= end:
            window_end = min(end, window + timedelta(days=WINDOW_DAYS - 1))
            body = get_json(
                client,
                PREVIOUS_RUNS_URL,
                {
                    "latitude": lat,
                    "longitude": lon,
                    "start_date": window.isoformat(),
                    "end_date": window_end.isoformat(),
                    "hourly": key,
                    "timezone": "Europe/Berlin",
                },
            )
            hours[kind].update(_site_mean_hours(body if isinstance(body, list) else [body], key))
            window = window_end + timedelta(days=1)

    def weather(issued: date, target: date) -> tuple[list[float], list[float]] | None:
        wind, sun = _day(hours["wind100"], target), _day(hours["radiation"], target)
        return None if wind is None or sun is None else (wind, sun)

    return weather


def live_weather(client: httpx.Client, issued: date) -> HourlyWeather:
    """The current Open-Meteo forecast of the target day's hourly wind and radiation."""
    hours: dict[str, dict[tuple[date, int], float]] = {}
    for kind, variable in (("wind100", "wind_speed_100m"), ("radiation", "shortwave_radiation")):
        lat, lon = _locations(kind)
        body = get_json(
            client,
            FORECAST_URL,
            {
                "latitude": lat,
                "longitude": lon,
                "hourly": variable,
                "forecast_days": 4,
                "timezone": "Europe/Berlin",
            },
        )
        hours[kind] = _site_mean_hours(body if isinstance(body, list) else [body], variable)

    def weather(day: date, target: date) -> tuple[list[float], list[float]] | None:
        if day != issued:
            return None  # only today's issue has a live forecast
        wind, sun = _day(hours["wind100"], target), _day(hours["radiation"], target)
        return None if wind is None or sun is None else (wind, sun)

    return weather


def combined_weather(archived: HourlyWeather, live: HourlyWeather, issued: date) -> HourlyWeather:
    """Live issue: refits learn on the archived forecasts of past days, as in backtests; only the
    day being issued reads the current forecast."""

    def weather(day: date, target: date) -> tuple[list[float], list[float]] | None:
        return live(day, target) if day == issued else archived(day, target)

    return weather


# Database ----------------------------------------------------------------------------------------


def load_prices(conn: psycopg.Connection, since: date) -> dict[date, list[float]]:
    rows = conn.execute(
        "select ts, value from web.observations where code = %s and ts >= %s order by ts",
        (TARGET_CODE, datetime.combine(since, time(0), tzinfo=UTC)),
    ).fetchall()
    return complete_days([(ts, float(v)) for ts, v in rows])


def load_levels(conn: psycopg.Connection, version: str) -> dict[date, float]:
    """The daily model's forecasts of each target's base price: backtest, then live (live wins)."""
    rows = conn.execute(
        "select kind, (target_ts at time zone 'UTC')::date, point from market.forecasts"
        " where model_id = %s and version = %s order by kind = 'live', issued_at",
        (LEVEL_MODEL, version),
    ).fetchall()
    return {day: float(point) for _, day, point in rows}


def sync_model(conn: psycopg.Connection) -> None:
    conn.execute(
        "insert into market.forecast_models (id, name, target_code, horizon_unit, description)"
        " values (%s, %s, %s, 'day', %s) on conflict (id) do update set name = excluded.name,"
        " target_code = excluded.target_code, description = excluded.description",
        (MODEL_ID, NAME, TARGET_CODE, DESCRIPTION),
    )


INSERT = """
    insert into market.forecasts (model_id, version, kind, issued_at, target_ts, horizon, point,
                                  lo90, hi90, baselines, inputs)
    values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
    on conflict (model_id, version, kind, issued_at, target_ts) do nothing
"""


def _rows(kind: str, forecasts: Sequence[HourForecast], issued_at: datetime | None):  # type: ignore[no-untyped-def]
    return [
        (
            MODEL_ID,
            VERSION,
            kind,
            issued_at or datetime.combine(f.issued, time(0), tzinfo=UTC),
            f.target_ts,
            HORIZON,
            f.point,
            f.lo90,
            f.hi90,
            json.dumps(dict(f.baselines)),
            json.dumps(dict(f.inputs)),
        )
        for f in forecasts
    ]


def store_backtest(conn: psycopg.Connection, forecasts: Sequence[HourForecast]) -> None:
    sync_model(conn)
    conn.execute(
        "delete from market.forecasts where model_id = %s and version = %s and kind = 'backtest'",
        (MODEL_ID, VERSION),
    )
    with conn.cursor() as cur:
        cur.executemany(INSERT, _rows("backtest", forecasts, None))


def store_evaluations(
    conn: psycopg.Connection, kind: str, evaluations: Sequence[DailyLossEvaluation]
) -> None:
    conn.execute(
        "delete from market.forecast_evaluations"
        " where model_id = %s and version = %s and kind = %s",
        (MODEL_ID, VERSION, kind),
    )
    for e in evaluations:
        conn.execute(
            "insert into market.forecast_evaluations (model_id, version, kind, horizon, benchmark,"
            " n, mae_model, mae_benchmark, skill, dm_stat, p_value)"
            " values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (
                MODEL_ID,
                VERSION,
                kind,
                HORIZON,
                e.benchmark,
                e.days,
                e.mae_model,
                e.mae_benchmark,
                e.skill,
                e.dm_stat,
                e.p_value,
            ),
        )


def stored(conn: psycopg.Connection, kind: str) -> list[HourForecast]:
    rows = conn.execute(
        "select issued_at, target_ts, point, lo90, hi90, baselines from market.forecasts"
        " where model_id = %s and version = %s and kind = %s order by target_ts",
        (MODEL_ID, VERSION, kind),
    ).fetchall()
    out = []
    for issued_at, target_ts, point, lo, hi, baselines in rows:
        local = target_ts.astimezone(BERLIN)
        out.append(
            HourForecast(
                issued_at.date(),
                local.date(),
                local.hour,
                float(point),
                {k: float(v) for k, v in baselines.items()},
                lo90=None if lo is None else float(lo),
                hi90=None if hi is None else float(hi),
            )
        )
    return out


def errors_by_hour(
    forecasts: Sequence[HourForecast], prices: Prices, before: date
) -> dict[int, list[float]]:
    """Errors of published targets within the year before `before`, per hour, oldest first."""
    out: dict[int, list[float]] = {h: [] for h in range(HOURS)}
    for f in sorted(forecasts, key=lambda g: g.target):
        if before - timedelta(days=INTERVAL_DAYS) < f.target < before and f.target in prices:
            out[f.hour].append(prices[f.target][f.hour] - f.point)
    return out


# Command line ------------------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    from worker.forecast.__main__ import MODEL_CLASSES, connect, scheduled_issue_date
    from worker.forecast.live_inputs import fetch_holidays

    parser = argparse.ArgumentParser(prog="worker.forecast.hourly", description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--issue", action="store_true", help="issue today's live forecasts")
    mode.add_argument("--backtest", action="store_true", help="walk-forward backtest, stored")
    mode.add_argument("--evaluate", action="store_true", help="recompute stored evaluations")
    parser.add_argument("--since", type=date.fromisoformat, default=date(2024, 9, 1))
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    level_version = MODEL_CLASSES[LEVEL_MODEL].version
    with connect() as conn:
        prices = load_prices(conn, WEATHER_START - timedelta(days=60))
        levels = load_levels(conn, level_version)
        if args.evaluate:
            for kind in ("backtest", "live"):
                store_evaluations(conn, kind, evaluate_daily(stored(conn, kind), prices))
            conn.commit()
            return 0
    today = datetime.now(UTC)
    with make_client() as client:
        holidays = fetch_holidays(client)
        if args.backtest:
            client.timeout = TIMEOUT
            weather = archived_weather(client, WEATHER_START, today.date())
        else:
            issued = scheduled_issue_date(today)
            client.timeout = TIMEOUT
            weather = combined_weather(
                archived_weather(client, WEATHER_START, issued),
                live_weather(client, issued),
                issued,
            )
    model = HourlyPrice(prices, levels, weather, holidays)
    if args.backtest:
        forecasts = backtest(model, prices, args.since, today.date())
        evaluations = evaluate_daily(forecasts, prices)
        print(
            f"[{MODEL_ID} v{VERSION}] backtest from {args.since}: {len(forecasts)} hourly forecasts"
        )
        for e in evaluations:
            print(
                f"  vs {e.benchmark}: {e.days} days, MAE {e.mae_model:.2f}"
                f" vs {e.mae_benchmark:.2f},"
                f" skill {e.skill:+.3f}, DM {e.dm_stat}, p {e.p_value}"
            )
        covered = [f for f in forecasts if f.lo90 is not None and f.target in prices]
        if covered:
            inside = np.mean(
                [f.lo90 <= prices[f.target][f.hour] <= f.hi90 for f in covered]  # type: ignore[operator]
            )
            print(f"  90% interval coverage {inside:.3f} on {len(covered)} hours")
        if not args.dry_run:
            with connect() as conn:
                store_backtest(conn, forecasts)
                store_evaluations(conn, "backtest", evaluations)
                conn.commit()
        return 0
    known = {d: p for d, p in prices.items() if d <= issued + timedelta(days=1)}
    forecasts = model.forecast(issued, known)
    if not forecasts:
        print(f"[{MODEL_ID}] {issued}: an input is missing (level, weather or tomorrow's prices)")
        return 0
    with connect() as conn:
        history = stored(conn, "backtest") + stored(conn, "live")
        errors = errors_by_hour(history, prices, issued)
        forecasts = [with_hourly_interval(f, errors[f.hour]) for f in forecasts]
        for f in forecasts[:: HOURS // 4]:
            print(f"  {f.target} {f.hour:02d}h: {f.point:.1f} [{f.lo90}, {f.hi90}]")
        if args.dry_run:
            return 0
        sync_model(conn)
        exists = conn.execute(
            "select 1 from market.forecasts where model_id = %s and version = %s and kind = 'live'"
            " and target_ts = %s",
            (MODEL_ID, VERSION, forecasts[0].target_ts),
        ).fetchone()
        if exists:
            print(f"[{MODEL_ID}] already issued for {issued}: nothing added")
            return 0
        with conn.cursor() as cur:
            cur.executemany(INSERT, _rows("live", forecasts, today))
        store_evaluations(conn, "live", evaluate_daily(stored(conn, "live"), prices))
        conn.commit()
    print(f"[{MODEL_ID} v{VERSION}] issued {issued}: {len(forecasts)} hourly forecasts")
    return 0


if __name__ == "__main__":
    sys.exit(main())
