"""Day-ahead base power price, two days ahead, Germany-Luxembourg and France, version 3 (ADR 0021).

Method, in three sentences: gradient-boosted trees (scikit-learn's histogram gradient boosting, the
LightGBM algorithm) forecast the change from tomorrow's known price to the price of the day after,
because trees cannot extrapolate price levels they have not seen (2022) but changes are bounded.
Inputs describe what moves a price from one day to the next: German wind and sunshine on both days,
the gas price (TTF front month) and the carbon proxy, the other coupled zone's price for tomorrow,
the shape of tomorrow's hourly prices (peak, trough, negative hours), the weekday, holidays, the
season and, for France, the cold. Each fit gives recent days more weight (half-life 90 days) over
the last two years, and is refitted every Monday. Holidays are French public holidays for both
zones: the national German ones mostly fall on the same days (Christmas, Easter, 1 May, Ascension).

Same issue time, target and horizon as version 2 (ADR 0016): the evening after the noon auction has
priced tomorrow, for the day after (horizon 2). Same baselines; version 2 stays as a benchmark.
Weather of tomorrow and the target day is the one input from after the issue date. Live, the
Open-Meteo forecast; in backtests, the archived forecast as it was on the issue date (from March
2024), or the observed weather (a perfect forecast). Both forecasts are corrected per lead for their
recent bias against the observed index (`worker.forecast.price_weather`).
"""

from collections.abc import Mapping
from datetime import date, timedelta

import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor  # type: ignore[import-untyped]

from worker.forecast.core import Forecast, Model
from worker.forecast.data import History, Series
from worker.forecast.models.da_price import (
    HORIZON,
    SOLAR_SITES,
    WEATHER_LAG_DAYS,
    WIND_SITES,
    TargetWeather,
    WeatherForTargets,
    Zone,
    observed,
)
from worker.forecast.models.fr_power import HEATING_BASE, TEMPERATURES

TTF = "yahoo.ttf.front_month"
CARBON = "yahoo.carbon.co2_etc"
PRICE_CODES = {"de_lu": "smard.de_lu.price_da_base", "fr": "smard.fr.price_da_base"}
HOURLY_CODES = {"de_lu": "smard.de_lu.price_da", "fr": "smard.fr.price_da"}
TRAINING_DAYS = 730
MIN_TRAINING_ROWS = 300
HALF_LIFE_DAYS = 90
WEEK_DAYS = 7
#: Fixed once in the prototype (ADR 0021); not tuned on the evaluation period.
TREES: Mapping[str, float | int | str] = {
    "max_iter": 400,
    "learning_rate": 0.03,
    "max_leaf_nodes": 15,
    "min_samples_leaf": 20,
    "l2_regularization": 1.0,
    "loss": "absolute_error",
    "random_state": 0,
}
FEATURE_NAMES = (
    "price_tomorrow",
    "price_today",
    "price_week_mean",
    "wind",
    "wind_squared",
    "solar",
    "wind_tomorrow",
    "ttf",
    "carbon_proxy",
    "ttf_fuel_cost",
    "weekday",
    "holiday",
    "season_sin",
    "season_cos",
    "heating_degrees",
    "price_change_today_tomorrow",
    "other_zone_price_tomorrow",
    "spread_to_other_zone",
    "hourly_max_tomorrow",
    "hourly_min_tomorrow",
    "negative_hours_tomorrow",
    "wind_change",
    "solar_change",
)


def other_zone(zone: Zone) -> str:
    return "fr" if zone.id == "de_lu" else "de_lu"


def inputs_v3(zone: Zone) -> tuple[str, ...]:
    hourly = HOURLY_CODES[zone.id]
    return (
        PRICE_CODES[zone.id],
        PRICE_CODES[other_zone(zone)],
        f"{hourly}#max",
        f"{hourly}#min",
        f"{hourly}#negative_hours",
        TTF,
        CARBON,
        *WIND_SITES,
        *SOLAR_SITES,
        *(TEMPERATURES if zone.french else ()),
    )


def latest_on_or_before(series: Series, day: date) -> float | None:
    """Latest value published on or before `day` (TTF and carbon trade on weekdays only)."""
    upto = series.upto(day).last()
    return None if upto is None else upto[1]


def anchor(issued: date) -> date:
    return issued - timedelta(days=issued.weekday())


class DayAheadPriceV3(Model):
    horizon_unit = "day"
    version = "3"
    interval_scale_window = 30  # as version 2 (ADR 0018)

    def __init__(
        self,
        zone: Zone,
        target_weather: WeatherForTargets,
        holidays: set[date],
        trees: Mapping[str, float | int | str] = TREES,
    ) -> None:
        self.zone = zone
        self.id = f"{zone.id}_da_price"
        self.name = f"{zone.name} day-ahead base price"
        self.target_code = zone.price_code
        self.description = (
            f"{zone.name} day-ahead base price two days ahead from gradient-boosted trees on the "
            "price change, with wind, sunshine, gas and carbon prices, the coupled zone's price "
            "and tomorrow's hourly price shape."
        )
        self.inputs = inputs_v3(zone)
        self._target_weather = target_weather
        self._holidays = holidays
        self._trees = dict(trees)
        self._fits: dict[date, HistGradientBoostingRegressor] = {}

    def cutoffs(self, issued: date) -> dict[str, date]:
        # 22:30 UTC: the noon auction has priced tomorrow in both zones; gas and carbon have closed
        # today; the weather archive lags about five days.
        tomorrow = issued + timedelta(days=1)
        out = {code: issued - timedelta(days=WEATHER_LAG_DAYS) for code in self.inputs}
        for code in self.inputs[:5]:
            out[code] = tomorrow
        out[TTF] = issued
        out[CARBON] = issued
        return out

    def _row(
        self,
        history: History,
        target: date,
        weather: TargetWeather | None,
        weather_before: TargetWeather | None,
    ) -> list[float] | None:
        """Features of a target day; the issue day is two days before it."""
        if weather is None or weather_before is None:
            return None
        issued = target - timedelta(days=HORIZON)
        tomorrow = issued + timedelta(days=1)
        price = history[PRICE_CODES[self.zone.id]]
        known = price.get(tomorrow)
        today = price.get(issued)
        week = [price.get(issued - timedelta(days=k)) for k in range(WEEK_DAYS)]
        other = history[PRICE_CODES[other_zone(self.zone)]].get(tomorrow)
        hourly = HOURLY_CODES[self.zone.id]
        h_max = history[f"{hourly}#max"].get(tomorrow)
        h_min = history[f"{hourly}#min"].get(tomorrow)
        h_neg = history[f"{hourly}#negative_hours"].get(tomorrow)
        ttf = latest_on_or_before(history[TTF], issued)
        carbon = latest_on_or_before(history[CARBON], issued)
        temperature = weather.temperature if self.zone.french else HEATING_BASE
        values = (known, today, other, h_max, h_min, h_neg, ttf, carbon, temperature)
        if any(v is None for v in values) or any(v is None for v in week):
            return None
        assert known is not None and today is not None and other is not None
        assert h_max is not None and h_min is not None and h_neg is not None
        assert ttf is not None and carbon is not None and temperature is not None
        day_of_year = target.timetuple().tm_yday
        return [
            known,
            today,
            float(np.mean([v for v in week if v is not None])),
            weather.wind,
            weather.wind**2 / 100,
            weather.solar,
            weather_before.wind,
            ttf,
            carbon,
            ttf / 0.5,  # gas cost of a 50 %-efficient plant, €/MWh of power (no carbon)
            float(target.weekday()),
            1.0 if target in self._holidays else 0.0,
            float(np.sin(2 * np.pi * day_of_year / 365.25)),
            float(np.cos(2 * np.pi * day_of_year / 365.25)),
            max(0.0, HEATING_BASE - temperature),
            known - today,
            other,
            known - other,
            h_max,
            h_min,
            h_neg,
            weather.wind - weather_before.wind,
            weather.solar - weather_before.solar,
        ]

    def _fit(self, history: History, issued: date) -> HistGradientBoostingRegressor | None:
        key = anchor(issued)
        if key not in self._fits:
            # Training days need their observed weather: published WEATHER_LAG_DAYS late.
            end = key - timedelta(days=WEATHER_LAG_DAYS)
            start = end - timedelta(days=TRAINING_DAYS)
            price = history[PRICE_CODES[self.zone.id]]
            rows, ys, weights = [], [], []
            for day, y in zip(price.dates, price.values, strict=True):
                if not start <= day <= end:
                    continue
                w = observed(history, day, self.zone.french)
                w1 = observed(history, day - timedelta(days=1), False)
                row = self._row(history, day, w, w1)
                if row is None:
                    continue
                rows.append(row)
                ys.append(y - row[0])
                weights.append(0.5 ** ((end - day).days / HALF_LIFE_DAYS))
            if len(ys) < MIN_TRAINING_ROWS:
                return None
            model = HistGradientBoostingRegressor(**self._trees)
            model.fit(np.asarray(rows), np.asarray(ys), sample_weight=np.asarray(weights))
            self._fits = {key: model}
        return self._fits[key]

    def forecast(self, history: History, issued: date) -> list[Forecast]:
        price = history[self.zone.price_code]
        known = price.get(issued + timedelta(days=1))
        if known is None:
            return []
        target = issued + timedelta(days=HORIZON)
        tomorrow = issued + timedelta(days=1)
        weather, label = self._target_weather(issued, [tomorrow, target])
        row = self._row(history, target, weather.get(target), weather.get(tomorrow))
        if row is None:
            return []
        model = self._fit(history, issued)
        if model is None:
            return []
        point = known + float(model.predict(np.asarray([row]))[0])
        inputs: dict[str, object] = {
            name: round(value, 2)
            for name, value in zip(FEATURE_NAMES, row, strict=True)
            if name
            in (
                "price_tomorrow",
                "wind",
                "solar",
                "ttf",
                "carbon_proxy",
                "other_zone_price_tomorrow",
                "negative_hours_tomorrow",
            )
        }
        inputs["weather"] = label
        inputs["refitted_on"] = anchor(issued).isoformat()
        return [
            Forecast(
                issued=issued,
                target=target,
                horizon=HORIZON,
                point=point,
                baselines={"naive": known, "seasonal": price.get(target - timedelta(days=7))},
                inputs=inputs,
            )
        ]
