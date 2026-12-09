"""The ten-day weather outlook the site shows (ADR 0022, migration 014).

Three variables, from the same Open-Meteo forecasts the models read at issue time:

- `fr_temperature`: population-weighted mean temperature of eight French cities, °C;
- `de_wind`: mean wind speed at 100 m over six German wind sites, km/h;
- `de_solar`: mean daily shortwave radiation over six German solar sites, MJ/m².

Each target day is stored with its normal: the mean of the same calendar day over the five previous
years of the observed archive series, and the lowest and highest of those years. The forecasts are
raw (not bias-corrected): the page shows what the forecast says, labelled as a forecast. Each row
also carries the ECMWF ensemble's 10th-90th percentile band when available (ADR 0027,
`worker.forecast.ensemble`).
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import date

import psycopg

from worker.forecast.data import History, same_day_in_prior_years
from worker.forecast.ensemble import Band
from worker.forecast.models.da_price import SOLAR_SITES, WIND_SITES, site_mean
from worker.forecast.models.fr_power import weighted_temperature

NORMAL_YEARS = 5
MIN_NORMAL_YEARS = 3
SOURCE = "Open-Meteo forecast"

#: How each variable's observed value of a day is read from the archive series.
OBSERVED: Mapping[str, Callable[[History, date], float | None]] = {
    "fr_temperature": weighted_temperature,
    "de_wind": lambda h, d: site_mean(h, WIND_SITES, d),
    "de_solar": lambda h, d: site_mean(h, SOLAR_SITES, d),
}
UNITS = {"fr_temperature": "°C", "de_wind": "km/h", "de_solar": "MJ/m²"}


@dataclass(frozen=True)
class OutlookRow:
    issued_on: date
    variable: str
    target_day: date
    forecast: float
    normal: float | None
    normal_min: float | None
    normal_max: float | None
    unit: str
    ensemble: Band | None = None


def normals(
    history: History, variable: str, day: date
) -> tuple[float | None, float | None, float | None]:
    """Mean, lowest and highest of the same calendar day over the previous NORMAL_YEARS years."""
    read = OBSERVED[variable]
    values = [
        v for d in same_day_in_prior_years(day, NORMAL_YEARS) if (v := read(history, d)) is not None
    ]
    if len(values) < MIN_NORMAL_YEARS:
        return None, None, None
    return sum(values) / len(values), min(values), max(values)


def build_outlook(
    history: History,
    issued_on: date,
    forecasts: Mapping[str, Mapping[date, float]],
    ensembles: Mapping[str, Mapping[date, Band]] | None = None,
) -> list[OutlookRow]:
    """Rows for every variable and forecast day on or after the issue day, with the ensemble band
    of that day when there is one."""
    rows = []
    for variable, by_day in forecasts.items():
        for day in sorted(by_day):
            if day < issued_on:
                continue
            mean, low, high = normals(history, variable, day)
            band = (ensembles or {}).get(variable, {}).get(day)
            rows.append(
                OutlookRow(
                    issued_on, variable, day, by_day[day], mean, low, high, UNITS[variable], band
                )
            )
    return rows


def store(conn: psycopg.Connection, rows: list[OutlookRow]) -> int:
    """Replace the rows of the issue day(s) in `rows`."""
    for issued in {r.issued_on for r in rows}:
        conn.execute("delete from market.weather_outlook where issued_on = %s", (issued,))
    with conn.cursor() as cur:
        cur.executemany(
            "insert into market.weather_outlook (issued_on, variable, target_day, forecast, normal,"
            " normal_min, normal_max, unit, source, ensemble_p10, ensemble_p50, ensemble_p90,"
            " ensemble_members) values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            [
                (
                    r.issued_on,
                    r.variable,
                    r.target_day,
                    r.forecast,
                    r.normal,
                    r.normal_min,
                    r.normal_max,
                    r.unit,
                    SOURCE,
                    r.ensemble.low if r.ensemble else None,
                    r.ensemble.median if r.ensemble else None,
                    r.ensemble.high if r.ensemble else None,
                    r.ensemble.members if r.ensemble else None,
                )
                for r in rows
            ],
        )
    return len(rows)
