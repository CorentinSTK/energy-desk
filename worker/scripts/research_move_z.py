"""Research (docs/model-audit.md): is the "latest move" z-score calibrated?

For every non-hourly series of the snapshot, each change is divided by three scales estimated on the
year before it: the sample standard deviation (the site's move_z), 1.4826 x the median absolute
deviation (robust), and an exponentially weighted standard deviation (RiskMetrics, lambda 0.94).
Prints, per frequency, the median share of changes beyond 2 and 3 of each scale (normal: 4.6 % and
0.27 %) and the median excess kurtosis of the changes. Reads DATABASE_URL; takes about 10 minutes.

    uv run python -m scripts.research_move_z
"""

from collections import defaultdict

import numpy as np
import psycopg

from worker.config import get_settings, require

LAMBDA = 0.94
MIN_PRIOR_CHANGES = 20


def tail_shares(t: np.ndarray, v: np.ndarray) -> tuple[float, ...] | None:
    """(excess kurtosis, sd>2, sd>3, mad>2, mad>3, ewma>2, ewma>3) of one series' changes."""
    d, td = np.diff(v), t[1:]
    zs, zm, ze = [], [], []
    var: float | None = None
    for i in range(len(d)):
        prev = d[(td >= td[i] - 366) & (td < td[i])]
        if len(prev) < MIN_PRIOR_CHANGES:
            continue
        sd = prev.std(ddof=1)
        mad = 1.4826 * np.median(np.abs(prev - np.median(prev)))
        if sd > 0:
            zs.append(d[i] / sd)
        if mad > 0:
            zm.append(d[i] / mad)
        if var is None:
            var = float(prev.var(ddof=1))
        if var > 0:
            ze.append(d[i] / var**0.5)
        var = LAMBDA * var + (1 - LAMBDA) * d[i] ** 2
    if len(zs) < 50:
        return None
    x = d - d.mean()
    kurt = float((x**4).mean() / (x**2).mean() ** 2 - 3)

    def share(z: list[float], k: float) -> float:
        return float((np.abs(z) > k).mean()) if z else float("nan")

    return (
        kurt,
        share(zs, 2),
        share(zs, 3),
        share(zm, 2),
        share(zm, 3),
        share(ze, 2),
        share(ze, 3),
    )


def main() -> None:
    url = require(get_settings().database_url, "DATABASE_URL")
    with psycopg.connect(url) as conn:
        series = conn.execute(
            "select code, frequency from market.series_snapshots"
            " where move_z is not null and frequency <> 'hourly'"
        ).fetchall()
    out: dict[str, list[tuple[float, ...]]] = defaultdict(list)
    for code, freq in series:
        with psycopg.connect(url) as conn:  # one connection per series: long reads time out
            rows = conn.execute(
                "select extract(epoch from ts), value from web.observations"
                " where code = %s and ts > now() - interval '6 years' order by ts",
                (code,),
            ).fetchall()
        if len(rows) < 200:
            continue
        t = np.array([float(a) for a, _ in rows]) / 86400
        v = np.array([float(b) for _, b in rows])
        if (r := tail_shares(t, v)) is not None:
            out[freq].append(r)
    print("normal: beyond 2 = 0.046, beyond 3 = 0.0027")
    print("frequency, series | medians: excess kurtosis, sd>2, sd>3, mad>2, mad>3, ewma>2, ewma>3")
    every = [r for rs in out.values() for r in rs]
    for name, rs in [*out.items(), ("all", every)]:
        med = np.nanmedian(np.array(rs), axis=0)
        print(name, len(rs), " ".join(f"{x:.3f}" for x in med))


if __name__ == "__main__":
    main()
