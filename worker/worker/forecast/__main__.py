"""Forecast registry command line (M6).

    uv run python -m worker.forecast --model all --backtest --since 2019-01-01  # walk-forward
    uv run python -m worker.forecast --model all --issue                        # live, today
    uv run python -m worker.forecast --model eu_storage_30d --issue --dry-run   # print only
    uv run python -m worker.forecast --model all --evaluate      # re-run the tests only (ADR 0018)

Live forecasts are written once and never changed (migration 007). Backtests replace the stored
backtest of the same model version.
"""

import argparse
import sys
import time
from collections.abc import Callable, Sequence
from datetime import UTC, date, datetime, timedelta

import httpx
import psycopg

from worker.catalog import load_catalog
from worker.config import get_settings, require
from worker.forecast import archived_weather, ensemble, outlook, registry
from worker.forecast import price_weather as price_weather_module
from worker.forecast.backtest import backtest
from worker.forecast.core import Forecast, Model, with_interval
from worker.forecast.data import History
from worker.forecast.evaluation import compare_forecasts, evaluate_benchmarks
from worker.forecast.live_inputs import (
    city_locations,
    corrected_price_weather,
    fetch_holidays,
    forecast_price_weather,
    forecast_temperature_as_of,
    forecast_weather,
)
from worker.forecast.metrics import score
from worker.forecast.models import da_price, fr_power
from worker.forecast.models.da_price_v3 import DayAheadPriceV3, DayAheadPriceV4, DayAheadPriceV5
from worker.forecast.models.eu_storage import EuStorage30d
from worker.forecast.models.fr_power import CITY_WEIGHTS, FrPowerDemand, observed_weather
from worker.forecast.models.fr_power_v2 import FrPowerDemandV2, observed_temperatures
from worker.forecast.models.us_crude import UsCrudeStocks
from worker.http_client import make_client

MODEL_CLASSES: dict[str, type[Model]] = {
    "eu_storage_30d": EuStorage30d,
    "fr_power_demand": FrPowerDemandV2,
    "us_crude_stocks": UsCrudeStocks,
    "de_lu_da_price": DayAheadPriceV4,
    "fr_da_price": DayAheadPriceV4,
}

#: Models that no longer issue live forecasts (their record and evaluations stay). US crude stocks:
#: no skill against no change (DM p = 0.87 over 409 backtest weeks), retired on 2 Dec 2026.
RETIRED = {"us_crude_stocks"}

#: Other versions that can still be run (--version), e.g. to backtest a candidate before it
#: replaces the current one, or to re-run an old one on the same inputs.
OTHER_VERSIONS: dict[str, dict[str, type[Model]]] = {
    "fr_power_demand": {"1": FrPowerDemand, "2": FrPowerDemandV2},
    "de_lu_da_price": {
        "2": da_price.DayAheadPrice,
        "3": DayAheadPriceV3,
        "4": DayAheadPriceV4,
        "5": DayAheadPriceV5,
    },
    "fr_da_price": {
        "2": da_price.DayAheadPrice,
        "3": DayAheadPriceV3,
        "4": DayAheadPriceV4,
        "5": DayAheadPriceV5,
    },
}

#: Archived weather forecasts exist for all eight French cities from this date (ADR 0020).
ARCHIVED_WEATHER_START = date(2024, 1, 1)


def model_class(model_id: str, version: str | None) -> type[Model]:
    if version is None or version == MODEL_CLASSES[model_id].version:
        return MODEL_CLASSES[model_id]
    try:
        return OTHER_VERSIONS[model_id][version]
    except KeyError:
        raise ValueError(f"{model_id} has no version {version!r}") from None


# The workflow is scheduled at 22:30 UTC, but GitHub can start scheduled runs hours late (seen:
# 04:15 UTC the next day). A run before this hour belongs to the previous evening's slot.
LATE_RUN_CUTOFF_HOUR = 12


def scheduled_issue_date(now: datetime) -> date:
    """Issue date of a scheduled run: today, or yesterday for a late run after midnight."""
    if now.hour < LATE_RUN_CUTOFF_HOUR:
        return now.date() - timedelta(days=1)
    return now.date()


def model_inputs(model_id: str, version: str | None = None) -> Sequence[str]:
    """Series a model reads, known before it is built (the price models have one per zone)."""
    if model_id.endswith("_da_price"):
        zone = da_price.ZONES[model_id.removesuffix("_da_price")]
        cls = model_class(model_id, version)
        if issubclass(cls, DayAheadPriceV3):
            return cls.inputs_for(zone)
        return da_price.inputs_for(zone)
    return model_class(model_id, version).inputs


def archived_temperatures(
    client: httpx.Client, history: History
) -> archived_weather.TemperatureAsOf:
    """Backtests: the bias-corrected weather forecast of each day as it was on the issue date."""
    by_lead = archived_weather.fetch_temperature_by_lead(
        client, city_locations(), CITY_WEIGHTS, ARCHIVED_WEATHER_START, datetime.now(UTC).date()
    )
    return archived_weather.as_of(by_lead, observed_temperatures(history))


def targets_weather(as_of: archived_weather.TemperatureAsOf) -> fr_power.WeatherForTargets:
    """Version 1's interface (target days only): its targets are issue + 1 … issue + 7 days."""

    def target_weather(targets: list[date]) -> tuple[dict[date, float], str]:
        issued = min(targets) - timedelta(days=1)
        values = {t: v for t in targets if (v := as_of(issued, t)) is not None}
        return values, "archived weather forecast, bias-corrected (Open-Meteo Previous Runs)"

    return target_weather


def archived_price_weather(
    client: httpx.Client, history: History, french: bool
) -> da_price.WeatherForTargets:
    """Backtests: German wind and sunshine (and the French temperature) as forecast on the issue
    date, bias-corrected per lead (worker.forecast.price_weather)."""
    wind, solar = price_weather_module.fetch_price_weather_by_lead(
        client, price_weather_module.ARCHIVED_PRICE_WEATHER_START, datetime.now(UTC).date()
    )
    temperature = archived_temperatures(client, history) if french else None
    return price_weather_module.price_weather(
        wind,
        solar,
        history,
        temperature,
        "archived weather forecast, bias-corrected (Open-Meteo Previous Runs)",
    )


def build_models(
    ids: Sequence[str],
    history: History,
    live: bool,
    version: str | None = None,
    issued: date | None = None,
    archived: bool = False,
) -> list[Model]:
    """Instantiate models; weather-driven models need target-day weather (and French holidays)."""
    models: list[Model] = []
    with make_client() as client:
        for model_id in ids:
            cls = model_class(model_id, version) if model_id == "fr_power_demand" else None
            if cls is FrPowerDemandV2:
                if live:
                    observed = observed_temperatures(history)
                    day = issued or scheduled_issue_date(datetime.now(UTC))
                    as_of = forecast_temperature_as_of(client, observed, day)
                    label = "Open-Meteo weather forecast, bias-corrected"
                else:
                    as_of = archived_temperatures(client, history)
                    label = "archived weather forecast, bias-corrected (Open-Meteo Previous Runs)"
                models.append(FrPowerDemandV2(fetch_holidays(client), as_of, label))
            elif cls is FrPowerDemand:
                if live:
                    weather = forecast_weather(client)
                elif archived:
                    weather = targets_weather(archived_temperatures(client, history))
                else:
                    weather = observed_weather(history)
                models.append(FrPowerDemand(fetch_holidays(client), weather))
            elif model_id.endswith("_da_price"):
                zone = da_price.ZONES[model_id.removesuffix("_da_price")]
                if live:
                    day = issued or scheduled_issue_date(datetime.now(UTC))
                    price_weather = corrected_price_weather(client, history, day, zone.french)
                elif archived:
                    price_weather = archived_price_weather(client, history, zone.french)
                else:
                    price_weather = da_price.observed_weather(history, zone.french)
                cls = model_class(model_id, version)
                if isinstance(cls, type) and issubclass(cls, DayAheadPriceV3):
                    models.append(cls(zone, price_weather, fetch_holidays(client)))
                else:
                    holidays = fetch_holidays(client) if zone.french else None
                    models.append(da_price.DayAheadPrice(zone, price_weather, holidays))
            else:
                models.append(MODEL_CLASSES[model_id]())
    return models


def print_forecasts(model: Model, forecasts: Sequence[Forecast]) -> None:
    for f in forecasts[-10:]:
        interval = f"[{f.lo90:.2f}, {f.hi90:.2f}]" if f.lo90 is not None else "(no interval)"
        print(
            f"  {model.id} issued {f.issued} → {f.target} (h={f.horizon}): {f.point:.2f} {interval}"
            f" baselines {dict(f.baselines)}"
        )


def run(args: argparse.Namespace) -> int:
    """Each model is built and run on its own: a failing input (e.g. the weather forecast API)
    stops only the models that need it. Any failure makes the exit code 1, so the run shows red."""
    ids = list(MODEL_CLASSES) if args.model == "all" else [args.model]
    if args.issue:
        retired = [i for i in ids if i in RETIRED]
        for model_id in retired:
            print(f"[{model_id}] retired: no live forecast issued")
        ids = [i for i in ids if i not in RETIRED]
    url = require(get_settings().database_url, "DATABASE_URL")
    failed: list[str] = []
    with connect(url) as conn:
        codes = {code for model_id in ids for code in model_inputs(model_id, args.version)}
        history = registry.load_history(conn, set() if args.evaluate else codes)
        for model_id in ids:
            if args.evaluate:
                evaluate(conn, StoredModel(model_id, args.version))
                conn.commit()
                continue
            try:
                [model] = build_models(
                    [model_id],
                    history,
                    live=not args.backtest,
                    version=args.version,
                    issued=args.date,
                    archived=args.archived_weather,
                )
                run_model(conn, model, history, args)
            except Exception as error:
                conn.rollback()
                failed.append(model_id)
                print(f"[{model_id}] FAILED: {type(error).__name__}: {error}", file=sys.stderr)
        if args.issue and args.model == "all":
            try:
                issue_outlook(conn, history, args.dry_run)
            except Exception as error:
                conn.rollback()
                failed.append("weather_outlook")
                print(f"[weather_outlook] FAILED: {type(error).__name__}: {error}", file=sys.stderr)
    if failed:
        print(f"{len(failed)} model(s) failed: {', '.join(failed)}", file=sys.stderr)
        return 1
    return 0


#: Days of weather outlook shown, from today (ADR 0022).
OUTLOOK_DAYS = 10


def outlook_ensembles(client: httpx.Client) -> dict[str, dict[date, ensemble.Band]]:
    """ECMWF ensemble bands of the three outlook variables, built as the single forecast is."""
    cities: dict[str, tuple[str, str]] = {}
    for spec in load_catalog("open_meteo").series:
        lat, lon = spec.source_ref.split(",")
        cities[spec.code.split(".")[2]] = (lat, lon)
    wind = price_weather_module.site_locations("wind100")
    solar = price_weather_module.site_locations("radiation")
    return {
        "fr_temperature": ensemble.fetch_bands(
            client,
            cities,
            {c: CITY_WEIGHTS[c] for c in cities},
            "temperature_2m",
            "Europe/Paris",
        ),
        "de_wind": ensemble.fetch_bands(
            client, wind, dict.fromkeys(wind, 1.0), "wind_speed_100m", price_weather_module.TIMEZONE
        ),
        "de_solar": ensemble.fetch_bands(
            client,
            solar,
            dict.fromkeys(solar, 1.0),
            "shortwave_radiation",
            price_weather_module.TIMEZONE,
            total=True,
            unit=("Wh/m²", "MJ/m²"),
        ),
    }


def issue_outlook(conn: psycopg.Connection, history: History, dry_run: bool) -> None:
    """Store today's ten-day weather outlook with its normals (migration 014)."""
    today = datetime.now(UTC).date()
    targets = [today + timedelta(days=k) for k in range(OUTLOOK_DAYS)]
    with make_client() as client:
        temperatures, _ = forecast_weather(client)(targets)
        price_weather, _ = forecast_price_weather(client, False)(today, targets)
        try:
            spreads = outlook_ensembles(client)
        except (httpx.HTTPError, KeyError, ValueError) as error:
            # The band is an addition: without it the outlook is still stored, with the gap shown.
            print(f"[weather_outlook] ensemble unavailable: {error}", file=sys.stderr)
            spreads = {}
    rows = outlook.build_outlook(
        history,
        today,
        {
            "fr_temperature": temperatures,
            "de_wind": {d: w.wind for d, w in price_weather.items()},
            "de_solar": {d: w.solar for d, w in price_weather.items()},
        },
        spreads,
    )
    print(f"[weather_outlook] {len(rows)} rows for {today}")
    if not dry_run:
        outlook.store(conn, rows)
        conn.commit()


def connect(url: str | None = None) -> psycopg.Connection:
    """A database connection with TCP keepalives (long runs sit idle between reads and writes)."""
    return psycopg.connect(
        url or require(get_settings().database_url, "DATABASE_URL"),
        keepalives=1,
        keepalives_idle=30,
        keepalives_interval=10,
        keepalives_count=5,
    )


def run_model(
    conn: psycopg.Connection, model: Model, history: History, args: argparse.Namespace
) -> None:
    if args.backtest:
        forecasts = run_backtest(model, history, args.since, args.until)
        print_forecasts(model, forecasts)
        if not args.dry_run:
            # A backtest computes for up to an hour; the hosted database closes connections idle
            # that long even with keepalives (2 Dec 2026), so results are written on a new one.
            with_retries(lambda: store_backtest(model, forecasts))
        return
    if not args.dry_run:
        registry.sync_model(conn, model)
    now = datetime.now(UTC)
    issued = args.date or scheduled_issue_date(now)
    forecasts = issue(conn, model, history, issued)
    if registry.already_issued(conn, model, forecasts):
        print(f"[{model.id} v{model.version}] already issued for {issued}: nothing added")
        return
    if not args.dry_run:
        registry.insert_live(conn, model, forecasts, issued_at=now)
    print_forecasts(model, forecasts)
    if not args.dry_run:
        evaluate(conn, model)
        conn.commit()


#: Waits (seconds) before each new attempt to write a backtest: a dropped network or database
#: connection after an hour of computation should not lose the hour (8 Dec 2026).
STORE_RETRY_WAITS = (30.0, 120.0, 300.0)


def store_backtest(model: Model, forecasts: list[Forecast]) -> None:
    """Write a backtest and its evaluation in one transaction on a new connection."""
    with connect() as fresh:
        registry.sync_model(fresh, model)
        registry.replace_backtest(fresh, model, forecasts)
        evaluate(fresh, model)
        fresh.commit()


def with_retries(
    action: Callable[[], None],
    waits: Sequence[float] = STORE_RETRY_WAITS,
    sleep: Callable[[float], None] = time.sleep,
) -> None:
    """Run `action`, retrying after each wait on a connection error (psycopg.OperationalError).

    Safe for actions that run in one transaction: a failed attempt is rolled back by the server.
    """
    for wait in waits:
        try:
            action()
            return
        except psycopg.OperationalError as error:
            print(f"  database write failed ({error}); retrying in {wait:.0f} s", file=sys.stderr)
            sleep(wait)
    action()


class StoredModel:
    """A model as stored in the registry (id and version), for --evaluate: no inputs."""

    def __init__(self, model_id: str, version: str | None = None) -> None:
        self.id = model_id
        self.version = version or MODEL_CLASSES[model_id].version


def evaluate(conn: psycopg.Connection, model: Model | StoredModel) -> None:
    """Re-evaluate this version, live and backtest: every stored baseline, and every other version
    of the same model on the targets both forecast (ADR 0018)."""
    for kind in ("backtest", "live"):
        forecasts, realised = registry.scored_forecasts(conn, model.id, model.version, kind)
        if not forecasts:
            continue
        results = evaluate_benchmarks(forecasts, realised)
        for other in registry.versions(conn, model.id, kind):
            if other == model.version:
                continue
            others, _ = registry.scored_forecasts(conn, model.id, other, kind)
            results += compare_forecasts(forecasts, others, realised, f"model:{model.id}@{other}")
        registry.replace_evaluations(conn, model, kind, results)
        for e in results:
            test = f"DM {e.dm.statistic:+.2f}, p {e.dm.p_value:.4f}" if e.dm else "no test (n < 30)"
            print(
                f"  {kind} h={e.horizon} vs {e.benchmark}: n {e.n}, skill {e.skill:+.3f}, {test}"
                if e.skill is not None
                else f"  {kind} h={e.horizon} vs {e.benchmark}: n {e.n}, {test}"
            )


def run_backtest(model: Model, history: History, since: date, until: date | None) -> list[Forecast]:
    end = until or datetime.now(UTC).date()
    forecasts = backtest(model, history, since, end)
    print(f"[{model.id} v{model.version}] backtest {since} → {end}: {len(forecasts)} forecasts")
    summary = score(forecasts, dict(history[model.target_code].as_dict()))
    if summary:
        print(
            f"  scored {summary.n}: MAE {summary.mae:.3f}, RMSE {summary.rmse:.3f},"
            f" bias {summary.bias:+.3f}, skill vs naive {summary.skill['naive']},"
            f" vs seasonal {summary.skill['seasonal']}, 90% coverage {summary.coverage90}"
        )
    return forecasts


def issue(conn: psycopg.Connection, model: Model, history: History, issued: date) -> list[Forecast]:
    """Live forecasts for `issued`, with intervals from this version's known errors (backtest, then
    live, in target order: live errors take over the scaling window as they accumulate)."""
    if issued not in model.issue_dates(issued, issued):
        print(f"[{model.id} v{model.version}] {issued} is not an issue day: nothing issued")
        return []
    vintage = history.as_of(model.cutoffs(issued))
    errors = registry.known_errors(conn, model)
    published = history[model.target_code].as_dict()
    forecasts = [
        with_interval(f, errors.get(f.horizon, []), model.interval_scale_window)
        for f in model.forecast(vintage, issued)
        if f.target not in published  # never forecast a known outcome
    ]
    print(f"[{model.id} v{model.version}] issued {issued}: {len(forecasts)} forecasts")
    return forecasts


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="worker.forecast", description=__doc__.splitlines()[0])
    parser.add_argument("--model", required=True, choices=[*MODEL_CLASSES, "all"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--issue", action="store_true", help="issue live forecasts")
    mode.add_argument("--backtest", action="store_true", help="run the walk-forward backtest")
    mode.add_argument(
        "--evaluate", action="store_true", help="re-evaluate stored forecasts, issue nothing"
    )
    parser.add_argument(
        "--date",
        type=date.fromisoformat,
        help="issue date for --dry-run tests (default: today, UTC)",
    )
    parser.add_argument("--since", type=date.fromisoformat, default=date(2019, 1, 1))
    parser.add_argument("--until", type=date.fromisoformat)
    parser.add_argument("--dry-run", action="store_true", help="print, write nothing")
    parser.add_argument("--version", help="run another version of the model (backtests, tests)")
    parser.add_argument(
        "--archived-weather",
        action="store_true",
        help="backtest the day-ahead price models or demand version 1 on archived weather forecasts"
        " (as known on each issue date) instead of observed weather",
    )
    args = parser.parse_args(argv)
    if args.date and args.issue and not args.dry_run:
        # A live forecast is made now: storing one for another date would misdate the registry.
        parser.error("--date with --issue is only allowed with --dry-run")
    return args


if __name__ == "__main__":
    sys.exit(run(parse_args()))
