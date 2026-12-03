"""Weather of the day-ahead price models' target days, as it was known at issue time (ADR 0021).

The price models are trained on the observed German wind and solar indices (reanalysis, the
`open_meteo_de` archive series). At issue time only a forecast exists. Backtests therefore read the
archived forecasts (Open-Meteo Previous Runs, as the French demand model does, ADR 0020) and live
forecasts read the current forecast; both are corrected the same way, per lead, for their recent
mean difference with the observed index (`archived_weather.lead_bias`), so backtest and live see the
same kind of input.

- Wind: hourly `wind_speed_100m`, daily mean per site, km/h (the archive series' unit).
- Sunshine: hourly `shortwave_radiation` (mean over the preceding hour, W/m²), summed over the local
  day into Wh/m² and converted to MJ/m² through `worker.units` (the archive series' unit).
- Archived 100 m wind forecasts start in early March 2024 (checked live on 2026-12-03: none on
  15 February, complete on 15 March); radiation from January 2024 at least.
"""

from collections.abc import Mapping
from datetime import date, timedelta

import httpx

from worker.catalog import load_catalog
from worker.forecast.archived_weather import (
    BIAS_GAP_DAYS,
    BIAS_WINDOW_DAYS,
    TemperatureAsOf,
    fetch_by_lead,
    lead_bias,
)
from worker.forecast.data import History
from worker.forecast.models.da_price import (
    SOLAR_SITES,
    WIND_SITES,
    TargetWeather,
    WeatherForTargets,
    site_mean,
)
from worker.units import convert

#: The price models read tomorrow's weather (lead 1) and the target day's (lead 2).
PRICE_LEADS = (1, 2)
#: First day with archived 100 m wind forecasts at every site, plus room for the bias window.
ARCHIVED_PRICE_WEATHER_START = date(2024, 3, 1)
TIMEZONE = "Europe/Berlin"
#: Days by lead: {lead: {day: value}}.
ByLead = Mapping[int, Mapping[date, float]]


def site_locations(kind: str) -> dict[str, tuple[str, str]]:
    """Catalog code → (latitude, longitude) of the `open_meteo_de` sites of one kind."""
    out = {}
    for spec in load_catalog("open_meteo_de").series:
        location, variable = spec.source_ref.split("|")
        if variable == kind:
            lat, lon = location.split(",")
            out[spec.code] = (lat, lon)
    return out


def observed_index(history: History, codes: tuple[str, ...]) -> dict[date, float]:
    """The observed site mean of every day all sites have."""
    days = set.intersection(*(set(history[c].dates) for c in codes))
    return {d: v for d in sorted(days) if (v := site_mean(history, codes, d)) is not None}


def fetch_price_weather_by_lead(
    client: httpx.Client, start: date, end: date
) -> tuple[dict[int, dict[date, float]], dict[int, dict[date, float]]]:
    """Archived wind (km/h) and sunshine (MJ/m²) site means, per lead 1-2, from start to end."""
    wind_sites = site_locations("wind100")
    solar_sites = site_locations("radiation")
    wind = fetch_by_lead(
        client,
        wind_sites,
        dict.fromkeys(wind_sites, 1.0),
        start,
        end,
        "wind_speed_100m",
        TIMEZONE,
        PRICE_LEADS,
    )
    solar_wh = fetch_by_lead(
        client,
        solar_sites,
        dict.fromkeys(solar_sites, 1.0),
        start,
        end,
        "shortwave_radiation",
        TIMEZONE,
        PRICE_LEADS,
        total=True,
    )
    solar = {
        lead: {d: convert(v, "Wh/m²", "MJ/m²") for d, v in days.items()}
        for lead, days in solar_wh.items()
    }
    return wind, solar


def corrected(
    by_lead: ByLead,
    observed: Mapping[date, float],
    issued: date,
    day: date,
    value: float | None,
) -> float | None:
    """`value` (the forecast of `day` issued on `issued`) minus its lead's recent mean bias."""
    lead = max((day - issued).days, min(PRICE_LEADS))
    bias = lead_bias(by_lead.get(lead, {}), observed, issued)
    return None if value is None or bias is None else value - bias


def price_weather(
    wind_by_lead: ByLead,
    solar_by_lead: ByLead,
    history: History,
    temperature: TemperatureAsOf | None,
    label: str,
    live: tuple[Mapping[date, float], Mapping[date, float]] | None = None,
) -> WeatherForTargets:
    """Target-day weather as known on the issue date, bias-corrected per lead.

    Backtests (`live` None) read the archived forecast of each day at its lead; live forecasts
    read the current forecast (`live` = wind, solar by day) and take only the bias from the archive.
    `temperature` (French zone) is already bias-corrected (archived_weather.as_of).
    """
    observed_wind = observed_index(history, WIND_SITES)
    observed_solar = observed_index(history, SOLAR_SITES)

    def value(
        by_lead: ByLead, current: Mapping[date, float] | None, issued: date, day: date
    ) -> float | None:
        if current is not None:
            return current.get(day)
        lead = max((day - issued).days, min(PRICE_LEADS))
        return by_lead.get(lead, {}).get(day)

    def target_weather(issued: date, targets: list[date]) -> tuple[dict[date, TargetWeather], str]:
        out = {}
        for t in targets:
            raw_wind = value(wind_by_lead, live[0] if live else None, issued, t)
            raw_solar = value(solar_by_lead, live[1] if live else None, issued, t)
            wind = corrected(wind_by_lead, observed_wind, issued, t, raw_wind)
            solar = corrected(solar_by_lead, observed_solar, issued, t, raw_solar)
            temp = temperature(issued, t) if temperature else None
            if wind is None or solar is None or (temperature is not None and temp is None):
                continue
            out[t] = TargetWeather(max(0.0, wind), max(0.0, solar), temp)
        return out, label

    return target_weather


def live_bias_window(issued: date) -> tuple[date, date]:
    """Archive days needed to estimate the bias of a forecast issued on `issued`."""
    return issued - timedelta(days=BIAS_WINDOW_DAYS + BIAS_GAP_DAYS + 5), issued - timedelta(days=1)
