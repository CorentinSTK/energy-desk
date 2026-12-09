"""Brent volatility research note (ADR 0029): walk-forward results for the web page.

    uv run python -m scripts.research_brent_vol

Reads the EIA Brent spot series (`eia.brent_spot`) from DATABASE_URL, runs `worker.volatility`
from 2010, and writes apps/web/src/lib/research/brent-vol.json (never edit it by hand).
"""

import json
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from worker.forecast.__main__ import connect
from worker.forecast.evaluation import diebold_mariano
from worker.volatility import (
    HORIZON,
    MODELS,
    annualised_vol,
    forward_variance,
    log_returns,
    qlike,
    walk_forward,
)

SERIES = "eia.brent_spot"
START_YEAR = 2010
CHART_FROM = "2022-01-01"
OUT = Path(__file__).resolve().parents[2] / "apps/web/src/lib/research/brent-vol.json"


def main() -> None:
    with connect() as conn:
        rows = conn.execute(
            "select ts::date, value from web.observations where code = %s and value > 0"
            " order by ts",
            (SERIES,),
        ).fetchall()
    days = [d for d, _ in rows][1:]
    r = log_returns([float(v) for _, v in rows])
    forecasts = walk_forward([d.year for d in days], r, START_YEAR)
    target = forward_variance(r)
    ok = ~np.isnan(target) & (target > 0)
    for m in MODELS:
        ok &= ~np.isnan(forecasts[m])
    idx = np.where(ok)[0]
    y = target[idx]
    losses = {m: qlike(y, forecasts[m][idx]) for m in MODELS}
    vol_error = {m: np.abs(annualised_vol(forecasts[m][idx]) - annualised_vol(y)) for m in MODELS}
    summary = []
    for m in MODELS:
        dm = diebold_mariano(losses[m], losses["har"], HORIZON) if m != "har" else None
        summary.append(
            {
                "model": m,
                "qlike": float(losses[m].mean()),
                "volMae": float(vol_error[m].mean()),
                "volMax": float(annualised_vol(forecasts[m][idx]).max()),
                "dmVsHar": None if dm is None else float(dm.statistic),
                "pVsHar": None if dm is None else float(dm.p_value),
            }
        )
    years = sorted({days[i].year for i in idx})
    by_year = [
        {
            "year": year,
            "days": int(sum(days[i].year == year for i in idx)),
            **{
                m: float(np.mean([losses[m][k] for k, i in enumerate(idx) if days[i].year == year]))
                for m in MODELS
            },
        }
        for year in years
    ]
    weekly = [i for i in idx if days[i].isoformat() >= CHART_FROM][::HORIZON]
    series = [
        {
            "date": days[i].isoformat(),
            "realised": float(annualised_vol(target[i])),
            **{m: float(annualised_vol(forecasts[m][i])) for m in ("garch", "har", "boosting")},
        }
        for i in weekly
    ]
    OUT.write_text(
        json.dumps(
            {
                "generatedAt": datetime.now(UTC).date().isoformat(),
                "series": SERIES,
                "horizonDays": HORIZON,
                "firstDay": days[idx[0]].isoformat(),
                "lastDay": days[idx[-1]].isoformat(),
                "days": len(idx),
                "lastPrice": days[-1].isoformat(),
                "realisedVolMax": float(annualised_vol(y).max()),
                "summary": summary,
                "byYear": by_year,
                "chart": series,
            },
            indent=1,
        )
        + "\n"
    )
    for s in summary:
        print(s)
    print(f"wrote {OUT} ({len(idx)} days, {len(series)} chart points)")


if __name__ == "__main__":
    main()
