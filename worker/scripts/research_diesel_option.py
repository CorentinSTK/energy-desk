"""Research note "The diesel option TotalEnergies already gives away": every number, reproducible.

    uv run python -m scripts.research_diesel_option

Underlying: the French pump price of diesel, taxes included, from the European Commission's Weekly
Oil Bulletin (`ec_wob.fr.diesel.with_tax`, €/1000 L, Mondays), the same weekly reference the DGEC
reports. Read-only on the database; nothing is written.

Method:
- Weekly log returns. A "jump" is a weekly return larger than 3 times the standard deviation of the
  previous 52 weeks (a simple version of the Lee-Mykland idea at weekly frequency). Jump intensity
  (per year), mean and standard deviation of jump sizes come from those weeks; the diffusive
  volatility from the others.
- A one-year at-the-money call on the pump price, cash-settled on the price of the last week of the
  year: Black-76 with the total volatility, and Merton (1976) jump-diffusion with the calibrated
  jumps. Forward = spot (no carry: the pump price is not a traded asset), discount rate 2.5 %.
- The seller's P&L per litre: premium (fair value x 1.25, the note's loading) minus the payout,
  simulated under the calibrated Merton process (fixed seed).
- Backtest 2022-2025: strike = price of the first week of January, settlement = last week of
  December, premium priced with data up to the end of the previous year only.
"""

import math
import os
from datetime import date

import numpy as np
import psycopg
from dotenv import load_dotenv
from scipy import stats

CODE = "ec_wob.fr.diesel.with_tax"
RATE = 0.025
LOADING = 1.25  # 15 % costs + 10 % margin on the fair value (the note's assumption)
MARGIN_SHARE = 0.10  # of the fair value
JUMP_THRESHOLD = 3.0
WINDOW = 52
CLIENTS = 39_600
LITRES_PER_CLIENT = 18_200  # the note's weighted average across segments
SEED = 42
PATHS = 200_000


def load() -> tuple[list[date], np.ndarray]:
    load_dotenv(".env")
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        rows = conn.execute(
            "select ts::date, value from web.observations where code = %s order by ts", (CODE,)
        ).fetchall()
    return [r[0] for r in rows], np.asarray([float(r[1]) / 1000 for r in rows])  # €/L


def calibrate(prices: np.ndarray) -> dict[str, float]:
    r = np.diff(np.log(prices))
    jumps, normal = [], []
    for i in range(WINDOW, r.size):
        sd = r[i - WINDOW : i].std(ddof=1)
        (jumps if abs(r[i]) > JUMP_THRESHOLD * sd else normal).append(r[i])
    years = (r.size - WINDOW) / 52
    j = np.asarray(jumps)
    return {
        "sigma_total": float(r[WINDOW:].std(ddof=1) * math.sqrt(52)),
        "sigma_diff": float(np.std(normal, ddof=1) * math.sqrt(52)),
        "lam": len(jumps) / years,
        "mu_j": float(j.mean()) if j.size else 0.0,
        "sigma_j": float(j.std(ddof=1)) if j.size > 1 else 0.0,
        "n_jumps": len(jumps),
        "years": years,
    }


def black(f: float, k: float, t: float, sigma: float, r: float = RATE) -> float:
    d1 = (math.log(f / k) + 0.5 * sigma**2 * t) / (sigma * math.sqrt(t))
    d2 = d1 - sigma * math.sqrt(t)
    return math.exp(-r * t) * (f * stats.norm.cdf(d1) - k * stats.norm.cdf(d2))


def merton(f: float, k: float, t: float, p: dict[str, float], terms: int = 50) -> float:
    """Merton call on a forward: Poisson mixture of Black prices, with the forward compensated so
    that its expectation stays f."""
    kbar = math.exp(p["mu_j"] + 0.5 * p["sigma_j"] ** 2) - 1
    lam_t = p["lam"] * t
    total = 0.0
    for n in range(terms):
        weight = (
            math.exp(-lam_t + n * math.log(lam_t) - math.lgamma(n + 1))
            if lam_t > 0
            else (1.0 if n == 0 else 0.0)
        )
        sigma_n = math.sqrt(p["sigma_diff"] ** 2 + n * p["sigma_j"] ** 2 / t)
        f_n = f * math.exp(n * (p["mu_j"] + 0.5 * p["sigma_j"] ** 2) - p["lam"] * kbar * t)
        total += weight * black(f_n, k, t, sigma_n)
    return total


def simulate_payouts(
    s0: float, k: float, p: dict[str, float], rng: np.random.Generator
) -> np.ndarray:
    """Payout per litre at one year under the calibrated Merton process (martingale forward)."""
    kbar = math.exp(p["mu_j"] + 0.5 * p["sigma_j"] ** 2) - 1
    n = rng.poisson(p["lam"], PATHS)
    jump = rng.normal(p["mu_j"] * n, p["sigma_j"] * np.sqrt(n))
    diff = rng.normal(-0.5 * p["sigma_diff"] ** 2 - p["lam"] * kbar, p["sigma_diff"], PATHS)
    s_t = s0 * np.exp(diff + jump)
    return np.maximum(s_t - k, 0.0)


def main() -> None:
    days, prices = load()
    in_window = [i for i, d in enumerate(days) if date(2015, 1, 1) <= d <= date(2025, 12, 31)]
    p = calibrate(prices[in_window[0] : in_window[-1] + 1])
    jan26 = next(i for i, d in enumerate(days) if d >= date(2026, 1, 1))
    s0 = float(prices[jan26])
    c_black = black(s0, s0, 1.0, p["sigma_total"])
    c_merton = merton(s0, s0, 1.0, p)
    print(f"Calibration 2015-2025: {p}")
    print(f"Spot = strike {s0:.3f} €/L ({days[jan26]})")
    print(f"Black (sigma {p['sigma_total']:.1%}): {c_black * 100:.2f} ct/L")
    print(f"Merton: {c_merton * 100:.2f} ct/L ({c_merton / c_black - 1:+.1%} vs Black)")
    premium = c_merton * LOADING
    volume = CLIENTS * LITRES_PER_CLIENT
    print(f"Commercial premium {premium * 100:.2f} ct/L; portfolio {volume / 1e6:.0f} M L")
    print(f"Premium income {premium * volume / 1e6:.0f} M€/yr")
    rng = np.random.default_rng(SEED)
    pnl = (premium - simulate_payouts(s0, s0, p, rng)) * volume / 1e6
    print(
        f"Seller P&L, M€/yr: mean {pnl.mean():.0f}, P(loss) {np.mean(pnl < 0):.0%}, "
        f"5th pct {np.quantile(pnl, 0.05):.0f}, 0.5th pct {np.quantile(pnl, 0.005):.0f}"
    )
    margin = MARGIN_SHARE * c_merton * volume / 1e6
    print(f"Expected margin (10 % of fair value): {margin:.0f} M€/yr")
    print("Backtest (strike first January week, settle last December week):")
    for year in range(2022, 2026):
        start = next(i for i, d in enumerate(days) if d.year == year)
        end = max(i for i, d in enumerate(days) if d.year == year)
        hist = [i for i, d in enumerate(days) if date(year - 11, 1, 1) <= d < date(year, 1, 1)]
        q = calibrate(prices[hist[0] : hist[-1] + 1])
        k = float(prices[start])
        prem = merton(k, k, 1.0, q) * LOADING
        payout = max(float(prices[end]) - k, 0.0)
        print(
            f"  {year}: K {k:.3f}, S_T {prices[end]:.3f}, premium {prem * 100:.1f} ct/L, "
            f"payout {payout * 100:.1f} ct/L, P&L {(prem - payout) * volume / 1e6:+.0f} M€"
        )
    latest = len(days) - 1
    print(
        f"  2026 to date ({days[latest]}): K {s0:.3f}, latest {prices[latest]:.3f}, "
        f"intrinsic {max(prices[latest] - s0, 0) * 100:.1f} ct/L, "
        f"premium {premium * 100:.1f} ct/L"
    )


if __name__ == "__main__":
    main()
