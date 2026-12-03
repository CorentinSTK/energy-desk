"""Inputs read at issue time from outside the database: French public holidays and the weather
forecasts (French temperatures; German wind and sunshine for the day-ahead price models).

- Holidays: calendrier.api.gouv.fr (Etalab, Licence Ouverte), metropolitan France, checked live on
  2026-10-30 ({"YYYY-MM-DD": "name"}, about twenty years back and a few years ahead).
- Weather forecast: Open-Meteo forecast API, daily mean temperature for the same eight cities as the
  archive series, weighted the same way. Forecasts are not stored as observations; the weighted
  temperature used for each target is kept in the forecast's inputs.
"""

from collections.abc import Callable
from datetime import date, timedelta
from typing import Any

import httpx

from worker.catalog import SeriesSpec, load_catalog
from worker.forecast.archived_weather import (
    BIAS_GAP_DAYS,
    BIAS_WINDOW_DAYS,
    fetch_temperature_by_lead,
    lead_bias,
)
from worker.forecast.data import History
from worker.forecast.models.da_price import TargetWeather
from worker.forecast.models.da_price import WeatherForTargets as PriceWeatherForTargets
from worker.forecast.models.fr_power import CITY_WEIGHTS, WeatherForTargets
from worker.forecast.models.fr_power_v2 import observed_temperatures
from worker.forecast.price_weather import (
    fetch_price_weather_by_lead,
    live_bias_window,
    price_weather,
)
from worker.http_client import get_json
from worker.sources.open_meteo_de import parse_location

HOLIDAYS_URL = "https://calendrier.api.gouv.fr/jours-feries/metropole.json"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
FORECAST_DAYS = 10
PAST_DAYS = 3


def parse_holidays(body: dict[str, str]) -> set[date]:
    return {date.fromisoformat(day) for day in body}


def fetch_holidays(client: httpx.Client) -> set[date]:
    return parse_holidays(get_json(client, HOLIDAYS_URL))


def weighted_forecast(bodies: list[dict[str, Any]], cities: list[str]) -> dict[date, float]:
    """Population-weighted daily mean temperature, for days every city has a forecast for."""
    by_city = {
        city: dict(zip(b["daily"]["time"], b["daily"]["temperature_2m_mean"], strict=True))
        for city, b in zip(cities, bodies, strict=True)
    }
    out = {}
    total_weight = sum(CITY_WEIGHTS[c] for c in cities)
    for day in by_city[cities[0]]:
        values = [by_city[c].get(day) for c in cities]
        if all(v is not None for v in values):
            out[date.fromisoformat(day)] = (
                sum(
                    CITY_WEIGHTS[c] * float(v)
                    for c, v in zip(cities, values, strict=True)
                    if v is not None
                )
                / total_weight
            )
    return out


def forecast_weather(client: httpx.Client) -> WeatherForTargets:
    """Live forecasts: the Open-Meteo forecast for the target days, fetched once."""
    specs = load_catalog("open_meteo").series
    cities = [s.code.split(".")[2] for s in specs]
    coords = [s.source_ref.split(",") for s in specs]
    body = get_json(
        client,
        FORECAST_URL,
        {
            "latitude": ",".join(c[0] for c in coords),
            "longitude": ",".join(c[1] for c in coords),
            "daily": "temperature_2m_mean",
            "timezone": "Europe/Paris",
            "forecast_days": FORECAST_DAYS,
            # The days just before the targets may not be in the observed archive yet (version 2
            # uses the three days before each target: thermal inertia).
            "past_days": PAST_DAYS,
        },
    )
    weighted = weighted_forecast(body if isinstance(body, list) else [body], cities)

    def target_weather(targets: list[date]) -> tuple[dict[date, float], str]:
        return {t: weighted[t] for t in targets if t in weighted}, "Open-Meteo weather forecast"

    return target_weather


def city_locations() -> dict[str, tuple[str, str]]:
    """The eight French cities of the temperature archive, as (latitude, longitude) strings."""
    out = {}
    for spec in load_catalog("open_meteo").series:
        lat, lon = spec.source_ref.split(",")
        out[spec.code.split(".")[2]] = (lat, lon)
    return out


def forecast_temperature_as_of(
    client: httpx.Client, observed: dict[date, float], issued: date
) -> Callable[[date, date], float | None]:
    """Live demand forecasts (version 2): the Open-Meteo forecast of each day, minus the recent bias
    of the same lead against the observed temperature (archived_weather.lead_bias), estimated from
    the archived forecasts of the last weeks."""
    live, _ = forecast_weather(client)([issued + timedelta(days=k) for k in range(FORECAST_DAYS)])
    window_start = issued - timedelta(days=BIAS_WINDOW_DAYS + BIAS_GAP_DAYS + 5)
    by_lead = fetch_temperature_by_lead(
        client, city_locations(), CITY_WEIGHTS, window_start, issued - timedelta(days=1)
    )

    def temperature(issue: date, day: date) -> float | None:
        lead = max((day - issue).days, 1)
        bias = lead_bias(by_lead.get(lead, {}), observed, issue)
        value = live.get(day)
        return None if value is None or bias is None else value - bias

    return temperature


def forecast_price_indices(client: httpx.Client) -> tuple[dict[date, float], dict[date, float]]:
    """German wind (km/h) and solar (MJ/m²) indices from the Open-Meteo forecast, for the same
    sites as the archive series, by day (past PAST_DAYS days to FORECAST_DAYS ahead)."""
    specs = load_catalog("open_meteo_de").series
    locations = sorted({s.source_ref.split("|")[0] for s in specs})
    body = get_json(
        client,
        FORECAST_URL,
        {
            "latitude": ",".join(loc.split(",")[0] for loc in locations),
            "longitude": ",".join(loc.split(",")[1] for loc in locations),
            "hourly": "wind_speed_100m",
            "daily": "shortwave_radiation_sum",
            "timezone": "Europe/Berlin",
            "forecast_days": FORECAST_DAYS,
            "past_days": PAST_DAYS,  # version 3 also reads tomorrow's weather (wind change)
        },
    )
    bodies = dict(zip(locations, body if isinstance(body, list) else [body], strict=True))
    return price_weather_index(specs, bodies, "wind100"), price_weather_index(
        specs, bodies, "radiation"
    )


def forecast_price_weather(client: httpx.Client, french: bool) -> PriceWeatherForTargets:
    """The raw Open-Meteo forecast of the price models' weather (the weather outlook, ADR 0022)."""
    wind, solar = forecast_price_indices(client)
    temperature = forecast_weather(client) if french else None

    def target_weather(issued: date, targets: list[date]) -> tuple[dict[date, TargetWeather], str]:
        temps = temperature(targets)[0] if temperature else {}
        out = {}
        for t in targets:
            if t in wind and t in solar and (not french or t in temps):
                out[t] = TargetWeather(wind[t], solar[t], temps.get(t) if french else None)
        return out, "Open-Meteo weather forecast"

    return target_weather


def corrected_price_weather(
    client: httpx.Client, history: History, issued: date, french: bool
) -> PriceWeatherForTargets:
    """Live day-ahead price forecasts: the Open-Meteo forecast corrected per lead for its recent
    bias against the observed indices, as in backtests (worker.forecast.price_weather)."""
    wind, solar = forecast_price_indices(client)
    start, end = live_bias_window(issued)
    wind_by_lead, solar_by_lead = fetch_price_weather_by_lead(client, start, end)
    temperature = (
        forecast_temperature_as_of(client, observed_temperatures(history), issued)
        if french
        else None
    )
    return price_weather(
        wind_by_lead,
        solar_by_lead,
        history,
        temperature,
        "Open-Meteo weather forecast, bias-corrected",
        live=(wind, solar),
    )


def price_weather_index(
    specs: list[SeriesSpec], bodies: dict[str, dict[str, Any]], variable: str
) -> dict[date, float]:
    """Unweighted mean over the sites of one variable, for days every site has a value."""
    per_site = []
    for spec in specs:
        location, kind = spec.source_ref.split("|")
        if kind == variable:
            per_site.append({o.ts.date(): o.value for o in parse_location(bodies[location], spec)})
    days = set.intersection(*(set(s) for s in per_site)) if per_site else set()
    return {d: sum(s[d] for s in per_site) / len(per_site) for d in sorted(days)}
