"""French daily power consumption 1 to 7 days ahead, version 2: gradient boosting (ADR 0020).

Method, in three sentences: for each horizon, a gradient-boosted tree ensemble (scikit-learn's
histogram gradient boosting, the LightGBM algorithm) learns daily consumption from the
population-weighted temperature of the target day and its recent days (thermal inertia of
buildings), degree-days, the weekday, holidays and bridge days, the season, a slow trend, and the
latest known consumption (yesterday, and the same weekday a week or two before). Trees capture what
the linear version 1 could not: heating demand that saturates in deep cold, weekday effects that
differ by season, holidays that depend on the time of year. The ensembles are refitted every Monday
on the six years before; the features always use the latest data.

Weather: the temperature of days not yet observed at issue time is the weather forecast, corrected
for its recent bias against the reanalysis the model is trained on (archived_weather.lead_bias).
Live forecasts read the Open-Meteo forecast; backtests read what the forecast said at the time
(Open-Meteo Previous Runs), so they are not given a perfect weather forecast, and start when those
archives exist for all eight cities (January 2024).

Benchmarks: "naive" and "seasonal" as in version 1, and "rte" at horizon 1: RTE's own day-ahead
forecast, published the morning before the target day (hours before this model is issued).
"""

from collections.abc import Callable, Mapping
from datetime import date, timedelta

import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor  # type: ignore[import-untyped]

from worker.forecast.core import Forecast, Model
from worker.forecast.data import History, same_day_in_prior_years
from worker.forecast.models.fr_power import (
    COOLING_BASE,
    HEATING_BASE,
    HORIZONS,
    TARGET,
    TEMPERATURES,
    same_weekday_known,
    seasonal_mean,
    weighted_temperature,
)

RTE_FORECAST = "odre.fr.load_forecast_j1"
TRAINING_YEARS = 6
MIN_TRAINING_ROWS = 2 * 365
#: Weights of the target day's temperature and the three days before it (thermal inertia).
INERTIA_WEIGHTS = (0.5, 0.3, 0.15, 0.05)
#: Hyperparameters, chosen once on data before 2024 (the evaluation period starts in 2024).
TREES: Mapping[str, float | int] = {
    "max_iter": 600,
    "learning_rate": 0.03,
    "max_leaf_nodes": 31,
    "min_samples_leaf": 20,
    "l2_regularization": 1.0,
    "random_state": 0,
}
FEATURE_NAMES = (
    "temperature",
    "temperature_inertia",
    "heating_degrees",
    "heating_degrees_inertia",
    "cooling_degrees",
    "weekday",
    "holiday",
    "bridge_day",
    "season_sin",
    "season_cos",
    "load_yesterday",
    "load_same_weekday",
    "temperature_yesterday",
    "trend_years",
)

#: Temperature of `day` as known when issuing on `issued` (a day not yet observed): (issued, day).
TemperatureAsOf = Callable[[date, date], float | None]


def features(
    target: date,
    horizon: int,
    temperatures: list[float],
    load_yesterday: float,
    load_same_weekday: float,
    temperature_yesterday: float,
    holidays: set[date],
) -> list[float]:
    """Features of one (target, horizon); `temperatures`: the target day and the 3 days before."""
    inertia = float(np.dot(INERTIA_WEIGHTS, temperatures))
    day_of_year = target.timetuple().tm_yday
    neighbours = {target - timedelta(days=1), target + timedelta(days=1)}
    return [
        temperatures[0],
        inertia,
        max(0.0, HEATING_BASE - temperatures[0]),
        max(0.0, HEATING_BASE - inertia),
        max(0.0, temperatures[0] - COOLING_BASE),
        float(target.weekday()),
        1.0 if target in holidays else 0.0,
        1.0 if holidays & neighbours else 0.0,
        float(np.sin(2 * np.pi * day_of_year / 365.25)),
        float(np.cos(2 * np.pi * day_of_year / 365.25)),
        load_yesterday,
        load_same_weekday,
        temperature_yesterday,
        (target.year - 2015) + day_of_year / 365.25,
    ]


def normal_temperature(history: History, day: date) -> float | None:
    """Mean weighted temperature of the same calendar day over the five previous years."""
    values = [
        t
        for d in same_day_in_prior_years(day, 5)
        if (t := weighted_temperature(history, d)) is not None
    ]
    return sum(values) / len(values) if len(values) >= 3 else None


def anchor(issued: date) -> date:
    """The Monday on or before the issue date: ensembles are refitted once a week."""
    return issued - timedelta(days=issued.weekday())


class FrPowerDemandV2(Model):
    id = "fr_power_demand"
    name = "France daily power demand"
    target_code = TARGET
    horizon_unit = "day"
    version = "2"
    description = (
        "French daily consumption 1 to 7 days ahead from gradient-boosted trees on temperature "
        "(with thermal inertia), calendar and recent consumption; benchmarked against RTE's own "
        "day-ahead forecast."
    )
    inputs = (TARGET, RTE_FORECAST, *TEMPERATURES)

    def __init__(
        self,
        holidays: set[date],
        weather: TemperatureAsOf,
        label: str,
        trees: Mapping[str, float | int] = TREES,
    ) -> None:
        self._trees = dict(trees)
        self._holidays = holidays
        self._weather = weather
        self._label = label
        self._fits: dict[tuple[date, int], HistGradientBoostingRegressor] = {}

    def cutoffs(self, issued: date) -> dict[str, date]:
        # Issued in the evening: yesterday's consumption and temperature are published, and RTE's
        # forecast for tomorrow was published this morning.
        out = {code: issued - timedelta(days=1) for code in self.inputs}
        out[RTE_FORECAST] = issued + timedelta(days=1)
        return out

    def _observed_row(self, history: History, target: date, horizon: int) -> list[float] | None:
        """Training row: observed temperatures (what the model learns from)."""
        issued = target - timedelta(days=horizon)
        temps = [weighted_temperature(history, target - timedelta(days=k)) for k in range(4)]
        return self._row(history, target, horizon, issued, temps)

    def _row(
        self,
        history: History,
        target: date,
        horizon: int,
        issued: date,
        temps: list[float | None],
    ) -> list[float] | None:
        load = history[TARGET]
        last = issued - timedelta(days=1)
        yesterday = load.get(last)
        same_weekday = same_weekday_known(load, target, last)
        t_yesterday = weighted_temperature(history, last)
        if yesterday is None or same_weekday is None or t_yesterday is None:
            return None
        if any(t is None for t in temps):
            return None
        return features(
            target,
            horizon,
            [float(t) for t in temps if t is not None],
            yesterday,
            same_weekday,
            t_yesterday,
            self._holidays,
        )

    def _fit(self, history: History, issued: date, horizon: int) -> HistGradientBoostingRegressor:
        key = (anchor(issued), horizon)
        if key not in self._fits:
            load = history[TARGET]
            end = key[0] - timedelta(days=1)
            start = end - timedelta(days=365 * TRAINING_YEARS)
            rows, ys = [], []
            for day, y in zip(load.dates, load.values, strict=True):
                if start <= day <= end and (row := self._observed_row(history, day, horizon)):
                    rows.append(row)
                    ys.append(y)
            if len(ys) < MIN_TRAINING_ROWS:
                raise ValueError(f"only {len(ys)} training rows before {end}")
            model = HistGradientBoostingRegressor(**self._trees)
            model.fit(np.asarray(rows), np.asarray(ys))
            self._fits = {k: v for k, v in self._fits.items() if k[0] == key[0]}
            self._fits[key] = model
        return self._fits[key]

    def forecast(self, history: History, issued: date) -> list[Forecast]:
        load = history[TARGET]
        last_point = load.last()
        if last_point is None or last_point[0] < issued - timedelta(days=1):
            return []
        last = last_point[0]

        def seen(day: date) -> float | None:
            if day <= last:
                return weighted_temperature(history, day)
            return self._weather(issued, day)

        out = []
        for h in HORIZONS:
            target = issued + timedelta(days=h)
            temps = [seen(target - timedelta(days=k)) for k in range(4)]
            row = self._row(history, target, h, issued, temps)
            if row is None:
                continue
            try:
                model = self._fit(history, issued, h)
            except ValueError:
                return []
            point = float(model.predict(np.asarray([row]))[0])
            # Weather effect: the same forecast with seasonally normal temperatures for the target
            # day and the three days before it; the difference is what the weather adds (MW).
            normals = [normal_temperature(history, target - timedelta(days=k)) for k in range(4)]
            normal_row = self._row(history, target, h, issued, normals)
            weather_effect = (
                None
                if normal_row is None
                else point - float(model.predict(np.asarray([normal_row]))[0])
            )
            baselines = {
                "naive": same_weekday_known(load, target, last),
                "seasonal": seasonal_mean(load, target),
            }
            if h == 1:
                baselines["rte"] = history[RTE_FORECAST].get(target)
            out.append(
                Forecast(
                    issued=issued,
                    target=target,
                    horizon=h,
                    point=point,
                    baselines=baselines,
                    inputs={
                        "last_date": last.isoformat(),
                        "temperature": round(row[0], 2),
                        "weather": self._label,
                        "refitted_on": anchor(issued).isoformat(),
                        "weather_effect": None
                        if weather_effect is None
                        else round(weather_effect, 0),
                    },
                )
            )
        return out


def observed_temperatures(history: History) -> dict[date, float]:
    """Population-weighted observed temperature of every day all eight cities have."""
    days = history[TEMPERATURES[0]].dates
    return {d: t for d in days if (t := weighted_temperature(history, d)) is not None}
