# Development

How the project is built and run: the rules every change follows, and the commands. Scope, data
sources and architecture are in [`BUILD_SPEC.md`](../BUILD_SPEC.md); decisions in [`docs/adr/`](adr/).

## Data integrity (non-negotiable)

- **Never fabricate, interpolate or "fill in" market data.** If a source is unavailable, show the gap.
- Verify every API endpoint and series ID with a live request before building on it.
- Store values in source units; convert only through the `units` module; label units everywhere.
- Never mix spot and futures, or physical and paper prices, in one spread.
- Every displayed number must be traceable to a row in `observations` (or a documented computation).
- No paid or licensed data in the repo or database.

## Security

- Never commit secrets. Use `.env.local` (web) and `worker/.env` (worker), both gitignored;
  keep `.env.example` files up to date with every variable name and a short description.
- Public pages use only the read-only database role. The service key is used only by the worker.
- Validate and bound all user inputs (Lab parameters, date ranges); no arbitrary code execution.

## Code conventions

- **Web:** TypeScript strict; server components by default, client components only for interactivity;
  data access in `apps/web/src/lib/data/`; reusable UI in `apps/web/src/components/`; no inline magic
  numbers or colours (use design tokens); every chart goes through the shared `ChartCard` + chart theme.
- **Worker:** one module per source in `worker/sources/`; shared HTTP client with retries and timeouts;
  pydantic models for configs; pure functions for transforms with unit tests in `worker/tests/`.
- **SQL:** migrations in `db/migrations/NNN_description.sql`, never edited once applied.
- Prefer clarity over cleverness; small functions; docstrings for any non-obvious logic.

## Commands

```bash
# web (run from the repo root; npm workspace "web" = apps/web)
npm install
npm run dev          # http://localhost:3000 — style guide at /styleguide
npm run lint && npm run typecheck && npm run format:check && npm run test
npm run build
npm run test:e2e     # Playwright smoke tests (dev server locally; CI=1 uses the production build)
PLAYWRIGHT_BASE_URL=https://energy-desk-two.vercel.app npm run test:e2e   # against the live site
npm run format       # apply Prettier
npm run screenshots  # README screenshots from the live site (BASE_URL=… to override)

# worker (Python 3.12, pinned by uv)
cd worker
uv sync
uv run pytest
uv run ruff check . && uv run ruff format --check . && uv run mypy
uv run python -m worker.ingest --source eia --dry-run   # sources: cftc, ec_wob, ecb, eia, elexon, entsog, fred, gie_agsi, gie_alsi, nve, odre, open_meteo, portwatch, smard, yahoo
uv run python -m worker.ingest --source gie_agsi --backfill   # full history (writes to DATABASE_URL)
uv run python -m worker.crosscheck power   # SMARD vs Energy-Charts day-ahead prices, last 7 days
uv run python scripts/gen_ec_wob_catalog.py   # regenerate catalog/ec_wob.yaml (never edit it by hand)
uv run python -m scripts.gen_gie_catalog      # regenerate the GIE blocks (storage countries, LNG terminals)
uv run --group routes python -m scripts.gen_routes   # regenerate apps/web/src/lib/freight/routes.json (ADR 0013)
uv run python -m scripts.research_brent_vol   # regenerate apps/web/src/lib/research/brent-vol.json (ADR 0029)
uv run python -m worker.forecast.hourly --backtest   # hourly DE-LU prices (ADR 0028); --issue, --evaluate
uv run python -m worker.migrate --status   # then without --status to apply
uv run python -m worker.forecast --model all --evaluate   # recompute significance tests (ADR 0018)
uv run python -m worker.forecast --model fr_power_demand --backtest --since 2024-03-01 --version 1 --archived-weather   # older version, same inputs
# database tests need a disposable Postgres: TEST_DATABASE_URL=postgresql://localhost:54329/postgres uv run pytest tests/db
# (local Homebrew cluster: connect with your own role; CI uses its own postgres service)
```

Local database (optional, for /data and DB tests): Homebrew `postgresql@17` on port 54329, started by
hand with `pg_ctl` (not a system service). Apply migrations with the worker, backfill a source, give
`web_reader` a local-only password, and set `DATABASE_URL_READONLY` in `apps/web/.env.local`.

## Git workflow

`main` is protected (required checks: `web`, `worker`). Work on a branch, open a PR, merge when CI
is green. Vercel deploys `main` to production and every PR to a preview URL.

## Definition of done (every feature)

- Works in both themes, on desktop and mobile widths.
- Loading, empty, error and stale states handled.
- Source, unit, last date and methodology shown for every chart.
- Lint, typecheck, tests and build pass.
- Reviewed by the author, who can explain every number on it.
