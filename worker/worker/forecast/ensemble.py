"""Spread of the ten-day weather outlook: the ECMWF ensemble (ADR 0027).

A single forecast says nothing of its uncertainty; desks read the ensemble, 51 runs of the same
model from perturbed starting conditions (one control and 50 members). Open-Meteo serves the ECMWF
IFS 0.25° ensemble hourly for 15 days (`ensemble-api.open-meteo.com/v1/ensemble`,
`models=ecmwf_ifs025`; keys `<variable>` for the control and `<variable>_memberNN`, checked live on
2026-12-09: 51 runs for wind_speed_100m, shortwave_radiation and temperature_2m).

Each run is turned into the outlook's variable exactly as the single forecast is: the daily mean
(radiation: the daily sum, converted to MJ/m² through `worker.units`) at each site, then the
weighted site mean. The band is the 10th to 90th percentile of the 51 runs, with their median; a
day is skipped unless every run has all 24 hours at every site. Ensemble spread is known to be too
narrow at short leads (under-dispersion), so the band is labelled as the ensemble's range, not as a
probability.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from typing import Any

import httpx
import numpy as np

from worker.http_client import get_json
from worker.units import convert

ENSEMBLE_URL = "https://ensemble-api.open-meteo.com/v1/ensemble"
MODEL = "ecmwf_ifs025"
FORECAST_DAYS = 11
HOURS_PER_DAY = 24
LOW, MEDIAN, HIGH = 10, 50, 90


@dataclass(frozen=True)
class Band:
    low: float
    median: float
    high: float
    members: int


def run_keys(hourly: Mapping[str, Any], variable: str) -> list[str]:
    """The control run's key and every member's, in a fixed order."""
    members = sorted(k for k in hourly if k.startswith(f"{variable}_member"))
    return [variable, *members] if variable in hourly else members


def daily_by_run(
    hourly: Mapping[str, Any], variable: str, total: bool = False
) -> list[dict[date, float]]:
    """Per run, the daily mean (or sum) over local days that have all 24 hours."""
    times = [date.fromisoformat(t[:10]) for t in hourly["time"]]
    runs = []
    for key in run_keys(hourly, variable):
        by_day: dict[date, list[float]] = {}
        for day, value in zip(times, hourly[key], strict=True):
            if value is not None:
                by_day.setdefault(day, []).append(float(value))
        runs.append(
            {
                d: (sum(v) if total else sum(v) / len(v))
                for d, v in by_day.items()
                if len(v) == HOURS_PER_DAY
            }
        )
    return runs


def weighted_runs(
    sites: list[list[dict[date, float]]], weights: list[float]
) -> list[dict[date, float]]:
    """Per run, the weighted mean over sites of the days every site has."""
    n_runs = len(sites[0])
    if any(len(s) != n_runs for s in sites):
        raise ValueError("sites have different numbers of ensemble runs")
    total = sum(weights)
    out = []
    for r in range(n_runs):
        days = set.intersection(*(set(site[r]) for site in sites))
        out.append(
            {
                d: sum(w * site[r][d] for site, w in zip(sites, weights, strict=True)) / total
                for d in days
            }
        )
    return out


def bands(runs: list[dict[date, float]]) -> dict[date, Band]:
    """10th, 50th and 90th percentiles of the runs on the days every run has."""
    if not runs:
        return {}
    days = set.intersection(*(set(r) for r in runs))
    out = {}
    for d in sorted(days):
        values = np.asarray([r[d] for r in runs])
        low, median, high = (float(np.percentile(values, q)) for q in (LOW, MEDIAN, HIGH))
        out[d] = Band(low, median, high, len(runs))
    return out


def fetch_bands(
    client: httpx.Client,
    locations: Mapping[str, tuple[str, str]],
    weights: Mapping[str, float],
    variable: str,
    timezone: str,
    total: bool = False,
    unit: tuple[str, str] | None = None,
) -> dict[date, Band]:
    """Ensemble band of the weighted site mean of `variable`, by local day."""
    names = list(locations)
    body = get_json(
        client,
        ENSEMBLE_URL,
        {
            "latitude": ",".join(locations[n][0] for n in names),
            "longitude": ",".join(locations[n][1] for n in names),
            "hourly": variable,
            "models": MODEL,
            "forecast_days": FORECAST_DAYS,
            "timezone": timezone,
        },
    )
    bodies = body if isinstance(body, list) else [body]
    sites = [daily_by_run(b["hourly"], variable, total) for b in bodies]
    if unit is not None:
        sites = [[{d: convert(v, *unit) for d, v in run.items()} for run in s] for s in sites]
    return bands(weighted_runs(sites, [weights[n] for n in names]))
