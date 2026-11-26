"""Turn three-point estimates (optimistic a, most likely m, pessimistic b) into samplers.

* triangular : Triangular(a, m, b)                         -> bounded, simple, the default
* lognormal  : median = m, 95th percentile = b              -> right-skewed (overruns are larger than underruns)
               sigma = ln(b/m)/z_0.95, mu = ln(m)
* normal     : PERT mean (a+4m+b)/6, sd (b-a)/6, clipped >0 -> symmetric uncertainty
* Poisson    : number of risk events; each event adds a lognormal delay (compound Poisson)
"""
from __future__ import annotations

import numpy as np
from scipy import stats

Z95 = stats.norm.ppf(0.95)


def lognormal_params(m: float, b: float) -> tuple[float, float]:
    return float(np.log(m)), float(np.log(b / m) / Z95)


def pert_normal_params(a: float, m: float, b: float) -> tuple[float, float]:
    return (a + 4 * m + b) / 6.0, (b - a) / 6.0


def theoretical_moments(dist: str, a: float, m: float, b: float) -> tuple[float, float]:
    """Exact mean and variance of each input distribution (used for validation)."""
    if dist == "triangular":
        mean = (a + m + b) / 3.0
        var = (a * a + m * m + b * b - a * m - a * b - m * b) / 18.0
    elif dist == "lognormal":
        mu, s = lognormal_params(m, b)
        mean = np.exp(mu + s * s / 2)
        var = (np.exp(s * s) - 1) * np.exp(2 * mu + s * s)
    elif dist == "normal":
        mean, sd = pert_normal_params(a, m, b)
        var = sd * sd  # clipping at 0 is negligible (mean is > 4 sd away from 0)
    else:
        raise ValueError(dist)
    return float(mean), float(var)


def sample_task(rng: np.random.Generator, dist: str, a: float, m: float, b: float, n: int) -> np.ndarray:
    if a == b:  # no uncertainty -> constant duration
        return np.full(n, float(a))
    if dist == "triangular":
        return rng.triangular(a, m, b, size=n)
    if dist == "lognormal":
        mu, s = lognormal_params(m, b)
        return rng.lognormal(mu, s, size=n)
    if dist == "normal":
        mean, sd = pert_normal_params(a, m, b)
        return np.clip(rng.normal(mean, sd, size=n), 0.0, None)
    raise ValueError(dist)


def sample_compound_poisson(rng: np.random.Generator, rate: float, median: float, sigma: float,
                            n: int) -> tuple[np.ndarray, np.ndarray]:
    """Return (event counts, total delay) for n simulated projects - fully vectorised."""
    counts = rng.poisson(rate, size=n)
    total = counts.sum()
    delays = rng.lognormal(np.log(median), sigma, size=total)
    owner = np.repeat(np.arange(n), counts)          # which simulation each event belongs to
    total_delay = np.bincount(owner, weights=delays, minlength=n)
    return counts, total_delay


def compound_poisson_moments(rate: float, median: float, sigma: float) -> tuple[float, float]:
    """E[S] = lambda E[X];  Var[S] = lambda E[X^2]  (Wald / compound Poisson)."""
    mu = np.log(median)
    ex = np.exp(mu + sigma ** 2 / 2)
    ex2 = np.exp(2 * mu + 2 * sigma ** 2)
    return float(rate * ex), float(rate * ex2)
