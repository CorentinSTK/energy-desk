# ADR 0027 — Free fundamental sources a desk reads: ensemble weather and Norwegian hydro

- Status: accepted
- Date: 2026-12-09

## Context

The site lacks fundamentals that power and gas desks read every morning. Paid feeds (vendor wind
and solar forecasts, futures curves) and ENTSO-E items outside its free re-use list (ADR 0017) are
out of reach. Four free candidates were checked live on 8–9 December 2026.

## Decision

| Candidate | Checked | Decision |
|---|---|---|
| TSO wind and solar generation forecasts for Germany (SMARD filters 123, 125, 3791; CC BY 4.0) | At 14:43 UTC on 8 December the series ended at 23:00 that day: tomorrow's forecast is published after the noon auction | Not used for the auction model (a leak in backtests, unavailable live); the model keeps its own weather-based inputs, which is also what desks without vendor forecasts do |
| ECMWF IFS 0.25° ensemble (Open-Meteo ensemble API, 51 runs, 15 days) | All three outlook variables available hourly for every run | **Added** to the weather outlook as a 10th–90th percentile band with the median (migration 015) |
| NVE reservoir statistics, Norway (weekly since 1995, NLOD) | 14 985 rows; country and five price areas | **Added**: 12 series (`nve.*`), filling in TWh and % of capacity; power page card against the five-year range |
| Rhine water level at Kaub (Pegelonline, WSV) | The API keeps about 31 days of history | **Deferred**: no seasonal comparison is possible; the long history sits in another portal whose terms were not checked |

### Ensemble band

Each of the 51 runs is turned into the outlook variable exactly as the single forecast is (daily
mean per site, radiation summed and converted to MJ/m², then the weighted site mean), and the band
is the 10th to 90th percentile across runs (`worker/forecast/ensemble.py`). The single forecast line
is Open-Meteo's best-match model mix, which the forecast models read; it can fall outside the ECMWF
band (seen on 15 December for wind: 51 km/h against 17–39), so the median of the ensemble is drawn
too and the page says the two come from different models. Ensembles are under-dispersed at short
leads, so the band is called the ensemble's range, never an 80 % probability. When the ensemble API
fails, the outlook is stored without the band (the gap shows), never with a made-up one.

### Norwegian reservoirs

A share above 100 % of capacity is genuine (NO1 reached 102 % in August 2023), so the plausible
range is 0–110 %. Weeks end on Sunday; NVE publishes on Wednesday at 13:00 Oslo time, ingested with
the weekday 17:00 UTC slot. The licence is stated on NVE's API documentation, which names
biapi.nve.no as the data source.

## Consequences

- The outlook makes one more request per variable (three per day); ensemble rows before 9 December
  2026 have no band.
- The reservoirs are shown, not used by a model: their weekly rhythm and the absence of a Nordic
  price zone on the site make them context for flows and winter prices.
- Kaub can be added once a long history with checked terms is found.
