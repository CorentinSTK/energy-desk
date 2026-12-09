"""NVE reservoir statistics, Norway (Magasinstatistikk, no key).

API: https://biapi.nve.no/magasinstatistikk/api/Magasinstatistikk/HentOffentligData returns every
week since 1995 for the whole country (`omrType` NO, `omrnr` 0), the five price areas (`EL`, 1-5)
and the river-basin regions (`VASS`), in one JSON list. One row per area and ISO week, dated by
`dato_Id`, the Sunday that ends the week; published on Wednesdays at 13:00 Oslo time.

`source_ref` is `<omrType>|<omrnr>|<field>`, field `twh` (stored energy, `fylling_TWh`) or `share`
(`fyllingsgrad`, a fraction of capacity, stored in % through `worker.units`).

Checked live on 2026-12-08: 14 985 rows, Norway from 1995-01-08 to 2026-11-29 (ISO week 48).
"""

from datetime import UTC, date, datetime
from typing import Any

import httpx

from worker.catalog import SeriesSpec
from worker.http_client import get
from worker.sources.base import Source
from worker.units import convert
from worker.validate import Observation

URL = "https://biapi.nve.no/magasinstatistikk/api/Magasinstatistikk/HentOffentligData"
FIELDS = {"twh": "fylling_TWh", "share": "fyllingsgrad"}


class UnexpectedResponse(Exception):
    pass


def parse_rows(rows: Any, source_ref: str, series_code: str) -> list[Observation]:
    """Observations of one area and field. Rows without a value are skipped."""
    if not isinstance(rows, list):
        raise UnexpectedResponse(f"Expected a JSON list, got {type(rows).__name__}")
    area_type, area, field = source_ref.split("|")
    key = FIELDS[field]
    out = []
    for row in rows:
        if row.get("omrType") != area_type or str(row.get("omrnr")) != area:
            continue
        value = row.get(key)
        if value is None:
            continue
        day = date.fromisoformat(str(row["dato_Id"])[:10])
        if field == "share":
            value = convert(float(value), "fraction", "%")
        out.append(
            Observation(
                series_code, datetime(day.year, day.month, day.day, tzinfo=UTC), float(value)
            )
        )
    return sorted(out, key=lambda o: o.ts)


class NveSource(Source):
    name = "nve"

    def __init__(self) -> None:
        self._rows: Any = None

    def fetch(
        self, client: httpx.Client, spec: SeriesSpec, since: date | None
    ) -> list[Observation]:
        if self._rows is None:  # one request serves every series
            self._rows = get(client, URL, {}).json()
        observations = parse_rows(self._rows, spec.source_ref, spec.code)
        return [o for o in observations if since is None or o.ts.date() >= since]
