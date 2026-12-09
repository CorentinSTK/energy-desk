# Energy Desk

A public research site for European energy markets (gas, LNG, power) and global oil, built only on
free, official data. Every number shows its source, unit, licence and date, and can be traced back to
a stored observation. Missing data is shown as missing, never estimated.

**Live:** https://energy-desk-two.vercel.app

![Home: Europe map of gas storage against the five-year average, with headline prices](docs/screenshots/home-dark.png)

## What it does

- **Market pages** for European gas, LNG and power (eight zones, from Germany and France to Italy
  and Great Britain), crude oil, refined products, LPG and freight. Each page answers a few desk questions, such as whether storage is tight for the
  season, where power is flowing, or whether a crack spread is unusually low. Each chart comes with a
  one-line takeaway, its source and its freshness.
- **Freight & shipping:** daily tanker transits through eight chokepoints (Hormuz, Bab el-Mandeb,
  Suez, Cape of Good Hope, Malacca, Panama, Bosporus, Gibraltar) from IMF PortWatch, with the
  disruption events PortWatch publishes, and computed distances and days at sea via Suez, Panama or
  the Cape.
- **Home:** a map of Europe (gas storage, power prices, diesel at the pump) and a world oil view, with
  a short "Today in energy" generated from fixed rules.
- **Forecasts:** French daily power demand, day-ahead base prices for Germany-Luxembourg and France,
  and EU gas storage in 30 days. Every live forecast is stored before its outcome is known and never
  edited, then tested against naive and seasonal baselines and, where one is free, a professional
  benchmark, with Diebold-Mariano tests and calibrated 90 % intervals. Highlights:
  - French demand (gradient boosting, backtested on the weather forecasts available at the time):
    24 % more accurate than RTE's own day-ahead forecast on the daily mean, 2024–2026 (p < 0.001;
    live record from December 2026).
  - Day-ahead prices version 4 (gradient boosting on wind, sun, gas, carbon and the coupled zone,
    settings chosen inside the walk-forward), backtested on the weather forecasts available at the
    time: more than 40 % better than tomorrow's price in Germany; each version's gain is tested (a
    French gain that did not hold is stated on the page).
  - Hourly German day-ahead prices: the daily level plus a learned hourly shape, about a third
    more accurate than tomorrow's prices hour by hour (backtest 2024–2026, tested on daily losses).
  - A US crude stocks model that never beat "no change" is kept on the site as a retired, documented
    failure.
- **Today and Weather** (`/today`, `/outlook`): the morning sheet (next releases with the last value
  against its norm, a screener of unusual series, the latest forecasts against outcomes) and the next
  ten days of French temperature, German wind and German sunshine against their five-year normal,
  with the ECMWF ensemble's range (51 runs) and what the cold means for French demand.
- **Research** (`/research`): dated trade ideas and notes, with what happened since. For example, a
  diesel crack trade idea (wait for a washout before buying the 2027 crack), a priced diesel cap
  for TotalEnergies (Merton jump-diffusion on the French pump price, Monte Carlo P&L), and a study of
  whether machine learning forecasts Brent volatility better than HAR, GARCH and EWMA (it does not,
  walk-forward 2010–2026).
- **Lab:** a rule backtester (the rule lives in the URL, trades execute the day after the signal, and
  the history is split into tuning and control periods), with a data-mining warning.
- **Data catalogue** (`/data`): every series with its source, unit, licence, coverage, gaps and
  freshness, plus the ingestion runs of the last 30 days.
- **[Methodology](https://energy-desk-two.vercel.app/methodology):** how each number is computed, and
  the licence of each source.

| Gas (light theme)                                                                                       | Forecast registry                                                                                     |
| ------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------- |
| ![Gas page: EU storage against the 2021–2025 range](docs/screenshots/gas-light.png)                     | ![Forecast page: German day-ahead price with its hourly profile](docs/screenshots/forecasts-dark.png) |
| **Power**                                                                                               | **Research: a trade idea**                                                                            |
| ![Power page](docs/screenshots/power-dark.png)                                                          | ![Research note: diesel cracks trade idea](docs/screenshots/research-dark.png)                        |
| **Freight & shipping**                                                                                  | **Home (light theme)**                                                                                |
| ![Freight page: tanker transits through the oil and LNG chokepoints](docs/screenshots/freight-dark.png) | ![Home in the light theme](docs/screenshots/home-light.png)                                           |

## Data principles

- **Official, free sources only:** GIE AGSI+ and ALSI, ENTSOG, SMARD, RTE éCO2mix (ODRÉ), Elexon, EIA,
  the European Commission Weekly Oil Bulletin, CFTC, FRED, the ECB, Open-Meteo and IMF PortWatch. Yahoo Finance
  futures appear only as derived indicators, always labelled "unofficial, delayed, research only".
- **Nothing is fabricated or filled in.** Gaps stay visible. Licensed data (ICE, CME, EEX, EPEX,
  Platts, Argus) is not used, and the corresponding views are shown as declared gaps.
- **Values are stored in their source units** and converted only through one units module. Spot and
  futures prices, or physical and paper prices, are never mixed in one spread.

## Architecture

```
 official APIs ──▶ worker (Python 3.12, GitHub Actions cron)
                     fetch · validate · store · ingest_runs · forecasts
                          │  service role (writes)
                          ▼
                  Postgres (Supabase, Frankfurt)
                     market.* tables ── web.* views
                          │  web_reader role (read-only)
                          ▼
                  Next.js 16 on Vercel (fra1)
                     server components · cached queries · ECharts
```

- **Web** (`apps/web`): Next.js with Cache Components, TypeScript strict, Tailwind and shadcn/ui, and
  ECharts loaded only when a chart scrolls into view. The map is an SVG rendered on the server
  (d3-geo).
- **Worker** (`worker/`): one module per source, a shared HTTP client with retries, pydantic configs,
  pure tested transforms, and a walk-forward forecast engine.
- **Database** (`db/migrations/`): numbered SQL migrations. The site can only read the `web` views.
- **Monitoring:** server errors are logged as JSON lines, and a `health` workflow checks the pages,
  data freshness, ingestion runs and the forecast registry every 12 hours.

Design decisions are recorded as [ADRs](docs/adr/). The full specification is in
[`BUILD_SPEC.md`](BUILD_SPEC.md), and progress is logged in [`docs/SESSION_LOG.md`](docs/SESSION_LOG.md).

## Run it locally

```bash
npm install
npm run dev                      # http://localhost:3000
npm run lint && npm run typecheck && npm run test
npm run test:e2e                 # Playwright

cd worker && uv sync && uv run pytest
uv run python -m worker.ingest --source gie_agsi --dry-run
```

The site needs `DATABASE_URL_READONLY` in `apps/web/.env.local`, and the worker needs the variables
listed in `worker/.env.example`. See [`docs/DEVELOPMENT.md`](docs/DEVELOPMENT.md) for every command, including the local
database. To refresh the screenshots, run `npm run screenshots`.

## Quality

CI runs lint, typecheck, unit tests (Vitest and pytest), the build and Playwright smoke tests on
desktop and phone widths, including a "no horizontal scroll" check on every page.

Lighthouse (mobile): accessibility is 100 on every page, and performance is 90 to 100 (live site,
31 Oct 2026). `/data` reached 100 once the catalogue was paginated (50 series per page, 20 Nov 2026).

Since 20 Nov 2026 (migrations 009 and 010, [ADR 0012](docs/adr/0012-precomputed-catalogue-coverage.md)),
the catalogue's coverage and the home page's indicators are precomputed after each ingestion run.
Pages used to wait about 3 s for their data. Market pages now load in 0.4–0.9 s and the home page in
about 1 s.

## Known limits

- European positioning (ICE COT) and exchange settlements are not shown, for licensing reasons.
- Live forecast scores need weeks (daily models) to months (weekly) before a verdict.
- Futures curves (ICE, EEX) are licensed: forward-market analysis is limited to the few free or
  unofficial series the site labels as such.
- Pages are rebuilt at most hourly from cached data ([ADR 0030](docs/adr/0030-no-billed-cache-static-pages.md)),
  so a new observation can take up to an hour to appear.

## Credits

Builds on ideas and code from the author's earlier project,
[oil-tracker](https://github.com/CorentinSTK/oil-tracker): EIA series IDs, the weekly seasonal norm
(ISO weeks, week 53 folded into 52) and the futures expiry rules used to rebuild generic months.

## Licence

Code: [MIT](LICENSE). Data shown on the site belongs to its sources and is used under each source's own
licence, listed on the [`/data`](https://energy-desk-two.vercel.app/data) and
[`/methodology`](https://energy-desk-two.vercel.app/methodology#licensing) pages. No exchange or
licensed data is redistributed.
