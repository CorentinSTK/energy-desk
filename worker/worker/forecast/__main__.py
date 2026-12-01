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
from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta

import psycopg

from worker.config import get_settings, require
from worker.forecast import registry
from worker.forecast.backtest import backtest
from worker.forecast.core import Forecast, Model, with_interval
from worker.forecast.data import History
from worker.forecast.evaluation import compare_forecasts, evaluate_benchmarks
from worker.forecast.live_inputs import fetch_holidays, forecast_price_weather, forecast_weather
from worker.forecast.metrics import score
from worker.forecast.models import da_price
from worker.forecast.models.eu_storage import EuStorage30d
from worker.forecast.models.fr_power import FrPowerDemand, observed_weather
from worker.forecast.models.us_crude import UsCrudeStocks
from worker.http_client import make_client

MODEL_CLASSES: dict[str, type[Model]] = {
    "eu_storage_30d": EuStorage30d,
    "fr_power_demand": FrPowerDemand,
    "us_crude_stocks": UsCrudeStocks,
    "de_lu_da_price": da_price.DayAheadPrice,
    "fr_da_price": da_price.DayAheadPrice,
}


# The workflow is scheduled at 22:30 UTC, but GitHub can start scheduled runs hours late (seen:
# 04:15 UTC the next day). A run before this hour belongs to the previous evening's slot.
LATE_RUN_CUTOFF_HOUR = 12


def scheduled_issue_date(now: datetime) -> date:
    """Issue date of a scheduled run: today, or yesterday for a late run after midnight."""
    if now.hour < LATE_RUN_CUTOFF_HOUR:
        return now.date() - timedelta(days=1)
    return now.date()


def model_inputs(model_id: str) -> Sequence[str]:
    """Series a model reads, known before it is built (the price models have one per zone)."""
    if model_id.endswith("_da_price"):
        return da_price.inputs_for(da_price.ZONES[model_id.removesuffix("_da_price")])
    return MODEL_CLASSES[model_id].inputs


def build_models(ids: Sequence[str], history: History, live: bool) -> list[Model]:
    """Instantiate models; weather-driven models need target-day weather (and French holidays)."""
    models: list[Model] = []
    with make_client() as client:
        for model_id in ids:
            if model_id == "fr_power_demand":
                weather = forecast_weather(client) if live else observed_weather(history)
                models.append(FrPowerDemand(fetch_holidays(client), weather))
            elif model_id.endswith("_da_price"):
                zone = da_price.ZONES[model_id.removesuffix("_da_price")]
                price_weather = (
                    forecast_price_weather(client, zone.french)
                    if live
                    else da_price.observed_weather(history, zone.french)
                )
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
    url = require(get_settings().database_url, "DATABASE_URL")
    failed: list[str] = []
    with psycopg.connect(url) as conn:
        codes = {code for model_id in ids for code in model_inputs(model_id)}
        history = registry.load_history(conn, set() if args.evaluate else codes)
        for model_id in ids:
            if args.evaluate:
                evaluate(conn, StoredModel(model_id))
                conn.commit()
                continue
            try:
                [model] = build_models([model_id], history, live=not args.backtest)
                run_model(conn, model, history, args)
            except Exception as error:
                conn.rollback()
                failed.append(model_id)
                print(f"[{model_id}] FAILED: {type(error).__name__}: {error}", file=sys.stderr)
    if failed:
        print(f"{len(failed)} model(s) failed: {', '.join(failed)}", file=sys.stderr)
        return 1
    return 0


def run_model(
    conn: psycopg.Connection, model: Model, history: History, args: argparse.Namespace
) -> None:
    if not args.dry_run:
        registry.sync_model(conn, model)
    if args.backtest:
        forecasts = run_backtest(model, history, args.since, args.until)
        if not args.dry_run:
            registry.replace_backtest(conn, model, forecasts)
    else:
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


class StoredModel:
    """A model as stored in the registry (id and current version), for --evaluate: no inputs."""

    def __init__(self, model_id: str) -> None:
        self.id = model_id
        self.version = MODEL_CLASSES[model_id].version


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
    args = parser.parse_args(argv)
    if args.date and args.issue and not args.dry_run:
        # A live forecast is made now: storing one for another date would misdate the registry.
        parser.error("--date with --issue is only allowed with --dry-run")
    return args


if __name__ == "__main__":
    sys.exit(run(parse_args()))
