"""Research (ADR 0024): can a richer model beat the EU storage forecast version 1 at 30 days?

Walk-forward, refitted monthly on outcomes already known, same targets as version 1. Prints the
mean absolute errors and the Diebold-Mariano test against version 1. Reads DATABASE_URL.

    uv run python -m scripts.research_storage_v2 trees    # gradient-boosted trees
    uv run python -m scripts.research_storage_v2 linear   # linear regression, same inputs
"""

import sys
from datetime import date, timedelta

import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import LinearRegression

from worker.forecast import registry
from worker.forecast.__main__ import connect
from worker.forecast.data import same_day_in_prior_years
from worker.forecast.evaluation import diebold_mariano
from worker.forecast.models.eu_storage import EuStorage30d, pace_gap, seasonal_change
from worker.forecast.models.fr_power import TEMPERATURES, weighted_temperature

CODES = {
    "agsi.eu.full",
    "alsi.eu.send_out",
    "agsi.eu.injection",
    "agsi.eu.withdrawal",
    *TEMPERATURES,
}
with connect() as conn:
    H = registry.load_history(conn, CODES)
full, lng, inj, wd = (
    H[c] for c in ("agsi.eu.full", "alsi.eu.send_out", "agsi.eu.injection", "agsi.eu.withdrawal")
)


def mean(series, a, b):
    v = [series.get(a + timedelta(days=k)) for k in range((b - a).days + 1)]
    v = [x for x in v if x is not None]
    return float(np.mean(v)) if len(v) >= (b - a).days * 0.8 else None


def norm(series, a, b):
    vals = [mean(series, p, p + (b - a)) for p in same_day_in_prior_years(a, 5)]
    vals = [x for x in vals if x is not None]
    return float(np.mean(vals)) if len(vals) >= 3 else None


def temp_anom(last):
    a = last - timedelta(days=12)  # the week ending 6 days ago: the archive lags ~5 days
    t = [weighted_temperature(H, a + timedelta(days=k)) for k in range(7)]
    t = [x for x in t if x is not None]
    nn = []
    for p in same_day_in_prior_years(a, 5):
        v = [weighted_temperature(H, p + timedelta(days=k)) for k in range(7)]
        v = [x for x in v if x is not None]
        if v:
            nn.append(np.mean(v))
    return (np.mean(t) - np.mean(nn)) if t and len(nn) >= 3 else None


def feats(last):
    lvl, normal, gap = full.get(last), seasonal_change(full, last, 30), pace_gap(full, last)
    lvl_norm = np.mean(
        [v for p in same_day_in_prior_years(last, 5) if (v := full.get(p)) is not None] or [np.nan]
    )
    l14, ln = mean(lng, last - timedelta(days=13), last), norm(lng, last - timedelta(days=13), last)
    net = mean(wd, last - timedelta(days=6), last)
    ni = mean(inj, last - timedelta(days=6), last)
    ta = temp_anom(last)
    if None in (lvl, normal, gap, l14, ln, net, ni, ta) or np.isnan(lvl_norm):
        return None
    doy = last.timetuple().tm_yday
    return [
        lvl,
        lvl - lvl_norm,
        normal,
        gap,
        l14 / ln,
        net - ni,
        ta,
        np.sin(2 * np.pi * doy / 365.25),
        np.cos(2 * np.pi * doy / 365.25),
    ]


#: Linear inputs: level gap to norm, pace gap, LNG ratio, net withdrawal, temperature anomaly.
LINEAR_COLUMNS = [1, 3, 4, 5, 6]
LINEAR = sys.argv[1:] == ["linear"]


def select(x):
    return x[:, LINEAR_COLUMNS] if LINEAR else x


def fit(x, y):
    if LINEAR:
        return LinearRegression().fit(select(x), y)
    return HistGradientBoostingRegressor(
        max_iter=300,
        learning_rate=0.03,
        max_leaf_nodes=15,
        min_samples_leaf=40,
        l2_regularization=1.0,
        loss="absolute_error",
        random_state=0,
    ).fit(x, y)


dates = [d for d in full.dates if d >= date(2016, 6, 1)]
F = {d: f for d in dates if (f := feats(d)) is not None}
print("feature days", len(F), min(F), max(F), flush=True)
start, end = date(2019, 1, 1), max(full.dates) - timedelta(days=30)
v1 = EuStorage30d()
rows = []
model, fitted_month = None, None
d = start
while d <= end:
    issued = d + timedelta(days=1)
    if d in F and full.get(d + timedelta(days=30)) is not None:
        month = (d.year, d.month)
        if month != fitted_month:
            tr = [
                k
                for k in F
                if k + timedelta(days=30) <= d and full.get(k + timedelta(days=30)) is not None
            ]
            X = np.array([F[k] for k in tr])
            y = np.array([full.get(k + timedelta(days=30)) - full.get(k) - F[k][2] for k in tr])
            model = fit(X, y)
            fitted_month = month
        [f1] = v1.forecast(H.as_of(v1.cutoffs(issued)), issued)
        p2 = full.get(d) + F[d][2] + float(model.predict(select(np.array([F[d]])))[0])
        rows.append((d, full.get(d + timedelta(days=30)), f1.point, p2, f1.baselines["seasonal"]))
    d += timedelta(days=1)
a = np.array([r[1:] for r in rows])
e1, e2, es = a[:, 1] - a[:, 0], a[:, 2] - a[:, 0], a[:, 3] - a[:, 0]
print(
    f"n={len(rows)} {rows[0][0]}..{rows[-1][0]} MAE v1 {np.abs(e1).mean():.3f}"
    f" v2 {np.abs(e2).mean():.3f} seasonal {np.abs(es).mean():.3f}"
)
print("v2 vs v1", diebold_mariano(e2, e1, 30))
for y in range(2019, 2027):
    m = np.array([r[0].year == y for r in rows])
    if m.any():
        print(y, m.sum(), round(np.abs(e1[m]).mean(), 2), round(np.abs(e2[m]).mean(), 2))
