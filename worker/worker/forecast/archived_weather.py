"""Archived weather forecasts for honest backtests (ADR 0020).

A backtest that uses the observed weather of the target day gives the model a perfect weather
forecast, which live forecasts never have: the gap grows with the horizon (French demand, 7 days:
52 % skill against the seasonal baseline in such a backtest, 0.6 % live). Backtests of
weather-driven models therefore read what the forecast said at the time.

Source: Open-Meteo Previous Runs API (checked live on 2026-12-01; same terms as the forecast API,
CC BY 4.0). For every hour, `temperature_2m_previous_dayN` is the value forecast by the model run
N * 24 hours earlier. The daily mean of a target day from `previous_dayN` therefore uses runs made
during the day N days before it: for a forecast issued in the evening of day D for day D + N, about
the information available at issue time (a few hours of later runs at most). Temperature has values
from 2022 for some places and for all eight French cities from 20 January 2024; backtests start
when every city has them.

Fetched at backtest time and never stored as observations; each backtest forecast keeps the
temperature it used in its inputs.
"""

from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from datetime import date, timedelta
from typing import Any

import httpx

from worker.http_client import get_json

PREVIOUS_RUNS_URL = "https://previous-runs-api.open-meteo.com/v1/forecast"
LEADS = range(1, 8)
#: Temperature of a day as known on an issue date: (issued, day) -> °C.
TemperatureAsOf = Callable[[date, date], float | None]
#: A local day has 23 to 25 hours; fewer values than this make no daily mean.
MIN_HOURS = 23
#: Days per request: a year of hourly values for eight places times seven leads times out.
WINDOW_DAYS = 46
#: These answers are slow (seen: over 30 s for a quarter): a longer read timeout than the default.
TIMEOUT = httpx.Timeout(120.0, connect=10.0)


def daily_means_by_lead(
    body: Mapping[str, Any], variable: str, leads: Sequence[int] = LEADS, total: bool = False
) -> dict[int, dict[date, float]]:
    """Daily means (or, with `total`, sums) of `variable` per lead day from one location's hourly
    answer (local times). A sum of hourly mean irradiances (W/m²) is in Wh/m²."""
    hourly = body["hourly"]
    times: list[str] = hourly["time"]
    out: dict[int, dict[date, float]] = {}
    for lead in leads:
        values = hourly.get(f"{variable}_previous_day{lead}")
        if values is None:
            raise ValueError(f"{variable}_previous_day{lead} missing from the answer")
        by_day: dict[date, list[float]] = defaultdict(list)
        for t, v in zip(times, values, strict=True):
            if v is not None:
                by_day[date.fromisoformat(t[:10])].append(float(v))
        out[lead] = {
            d: sum(vs) if total else sum(vs) / len(vs)
            for d, vs in by_day.items()
            if len(vs) >= MIN_HOURS
        }
    return out


def weighted_by_lead(
    per_location: Mapping[str, dict[int, dict[date, float]]], weights: Mapping[str, float]
) -> dict[int, dict[date, float]]:
    """Weighted mean over locations, per lead, for days every location has a value."""
    total = sum(weights.values())
    out: dict[int, dict[date, float]] = {}
    leads = set.intersection(*(set(v) for v in per_location.values()))
    for lead in sorted(leads):
        days = set.intersection(*(set(per_location[k][lead]) for k in weights))
        out[lead] = {
            d: sum(per_location[k][lead][d] * w for k, w in weights.items()) / total
            for d in sorted(days)
        }
    return out


def fetch_temperature_by_lead(
    client: httpx.Client,
    locations: Mapping[str, tuple[str, str]],
    weights: Mapping[str, float],
    start: date,
    end: date,
    timezone: str = "Europe/Paris",
) -> dict[int, dict[date, float]]:
    """Weighted daily mean temperature forecast per lead day 1-7, one request per WINDOW_DAYS."""
    return fetch_by_lead(client, locations, weights, start, end, "temperature_2m", timezone)


def fetch_by_lead(
    client: httpx.Client,
    locations: Mapping[str, tuple[str, str]],
    weights: Mapping[str, float],
    start: date,
    end: date,
    variable: str,
    timezone: str,
    leads: Sequence[int] = LEADS,
    total: bool = False,
) -> dict[int, dict[date, float]]:
    """Weighted daily mean (or sum, see daily_means_by_lead) of an hourly variable, per lead day,
    as forecast by the runs `lead` days before; one request per WINDOW_DAYS."""
    default_timeout = client.timeout
    client.timeout = TIMEOUT
    try:
        return _fetch(client, locations, weights, start, end, variable, timezone, leads, total)
    finally:
        client.timeout = default_timeout


def _fetch(
    client: httpx.Client,
    locations: Mapping[str, tuple[str, str]],
    weights: Mapping[str, float],
    start: date,
    end: date,
    variable: str,
    timezone: str,
    leads: Sequence[int],
    total: bool,
) -> dict[int, dict[date, float]]:
    names = list(locations)
    per_location: dict[str, dict[int, dict[date, float]]] = {
        n: {lead: {} for lead in leads} for n in names
    }
    variables = ",".join(f"{variable}_previous_day{lead}" for lead in leads)
    window_start = start
    while window_start <= end:
        window_end = min(end, window_start + timedelta(days=WINDOW_DAYS - 1))
        body = get_json(
            client,
            PREVIOUS_RUNS_URL,
            {
                "latitude": ",".join(locations[n][0] for n in names),
                "longitude": ",".join(locations[n][1] for n in names),
                "start_date": window_start.isoformat(),
                "end_date": window_end.isoformat(),
                "hourly": variables,
                "timezone": timezone,
            },
        )
        window_start = window_end + timedelta(days=1)
        bodies = body if isinstance(body, list) else [body]
        for name, one in zip(names, bodies, strict=True):
            for lead, days in daily_means_by_lead(one, variable, leads, total).items():
                per_location[name][lead].update(days)
    return weighted_by_lead(per_location, weights)


#: Bias correction window (days) and gap before the issue date: the reference (ERA5 reanalysis, the
#: archive series) is published about five days late, so the last week before an issue is not used.
BIAS_WINDOW_DAYS = 60
BIAS_GAP_DAYS = 7
MIN_BIAS_DAYS = 30


def lead_bias(
    forecasts: Mapping[date, float],
    observed: Mapping[date, float],
    issued: date,
) -> float | None:
    """Mean (forecast - observed) of one lead over the window ending BIAS_GAP_DAYS before `issued`.

    The forecasts of the shortest lead differ from the reanalysis by a few tenths of a degree on
    average (e.g. +0.76 °C at one day in 2024-2026, more than at two days): the forecast blends
    other weather models than the reanalysis. Subtracting the recent mean difference, per lead,
    puts the forecast on the scale the model was trained on (a simple model output statistics
    step).
    """
    end = issued - timedelta(days=BIAS_GAP_DAYS + 1)  # the last BIAS_GAP_DAYS days are skipped
    diffs = [
        forecasts[d] - observed[d]
        for d in (end - timedelta(days=k) for k in range(BIAS_WINDOW_DAYS))
        if d in forecasts and d in observed
    ]
    return sum(diffs) / len(diffs) if len(diffs) >= MIN_BIAS_DAYS else None


def corrected_forecast(
    by_lead: Mapping[int, Mapping[date, float]],
    observed: Mapping[date, float],
    issued: date,
    day: date,
) -> float | None:
    """Bias-corrected forecast of `day` as known on `issued` (lead = day - issued, at least 1)."""
    lead = max((day - issued).days, min(LEADS))
    forecasts = by_lead.get(lead, {})
    value = forecasts.get(day)
    bias = lead_bias(forecasts, observed, issued)
    if value is None or bias is None:
        return None
    return value - bias


def as_of(
    by_lead: Mapping[int, Mapping[date, float]], observed: Mapping[date, float]
) -> TemperatureAsOf:
    """Temperature of a day as forecast on an issue date, bias-corrected (for backtests)."""

    def temperature(issued: date, day: date) -> float | None:
        return corrected_forecast(by_lead, observed, issued, day)

    return temperature
