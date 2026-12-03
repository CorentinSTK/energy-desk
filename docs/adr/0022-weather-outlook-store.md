# ADR 0022 — Weather outlook: a separate store for displayed weather forecasts

- Status: accepted
- Date: 2026-12-03

## Context

A desk starts the day with the weather of the next ten days against normal. The site already fetched
Open-Meteo forecasts at issue time for the demand and price models, but never stored them: BUILD_SPEC
keeps `market.observations` for outcomes only, and every displayed number must be traceable.

## Decision

- Migration 014: `market.weather_outlook` (issue day, variable, target day, forecast, normal,
  five-year low and high, unit, source) and `web.weather_outlook`, the latest issue only, readable by
  `web_reader`. Forecasts never go into `observations`.
- The forecast job (`--model all --issue`) writes it once a day (`worker/forecast/outlook.py`), for
  French population-weighted temperature, German wind at 100 m and German solar radiation, over ten
  days from today. A failure there is isolated like a model failure.
- Normals: the mean, lowest and highest of the same calendar day over the five previous years of the
  observed archive series (at least three years).
- Values are the raw forecast, labelled as such; the bias correction of ADR 0020 stays internal to
  the demand model, whose weather effect the page shows next to the charts.
- A re-run on the same day replaces that day's rows: this is a display table, not the forecast
  registry (whose live rows are immutable).

## Consequences

- `/outlook` (menu: Weather) reads only `web.weather_outlook` and the forecast registry.
- History of past outlooks accumulates (one issue per day) and could later score the weather
  forecasts themselves.
