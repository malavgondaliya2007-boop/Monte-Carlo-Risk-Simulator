"""Statistical summaries of simulation output: CIs, percentiles, VaR, CVaR."""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats


def mean_ci(x: np.ndarray, conf: float = 0.95) -> tuple[float, float, float]:
    """t-based CI for the mean. Valid by the CLT because n is large (>= 10,000)."""
    n = len(x)
    m = float(np.mean(x))
    se = float(np.std(x, ddof=1) / np.sqrt(n))
    t = stats.t.ppf(0.5 + conf / 2, n - 1)
    return m, m - t * se, m + t * se


def proportion_ci(k: int, n: int, conf: float = 0.95) -> tuple[float, float, float]:
    """Wilson score interval for a probability such as P(late)."""
    z = stats.norm.ppf(0.5 + conf / 2)
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return p, centre - half, centre + half


def quantile_ci(x: np.ndarray, q: float, conf: float = 0.95) -> tuple[float, float, float]:
    """Distribution-free CI for a percentile using order statistics (binomial argument)."""
    xs = np.sort(x)
    n = len(xs)
    z = stats.norm.ppf(0.5 + conf / 2)
    lo = int(np.floor(n * q - z * np.sqrt(n * q * (1 - q))))
    hi = int(np.ceil(n * q + z * np.sqrt(n * q * (1 - q))))
    return float(np.quantile(xs, q)), float(xs[max(lo, 0)]), float(xs[min(hi, n - 1)])


def var_cvar(loss: np.ndarray, level: float = 0.95) -> tuple[float, float]:
    """Value at Risk = level-quantile of the loss; CVaR (expected shortfall) = mean loss beyond VaR."""
    v = float(np.quantile(loss, level))
    return v, float(loss[loss >= v].mean())


def summarise(df: pd.DataFrame, deadline: float, budget: float, conf: float = 0.95,
              var_level: float = 0.95) -> pd.DataFrame:
    rows = []
    n = len(df)
    for col, unit in (("total_duration", "days"), ("total_cost", "INR")):
        x = df[col].to_numpy()
        m, lo, hi = mean_ci(x, conf)
        rows.append((col, "mean", m, lo, hi, unit))
        rows.append((col, "std_dev", float(np.std(x, ddof=1)), np.nan, np.nan, unit))
        rows.append((col, "skewness", float(stats.skew(x)), np.nan, np.nan, "-"))
        for q in (0.05, 0.10, 0.50, 0.80, 0.90, 0.95, 0.99):
            v, l, h = quantile_ci(x, q, conf)
            rows.append((col, f"P{int(q*100)}", v, l, h, unit))
    late = int((df.total_duration > deadline).sum())
    over = int((df.total_cost > budget).sum())
    both = int(((df.total_duration > deadline) | (df.total_cost > budget)).sum())
    for name, k in (("P(late)", late), ("P(over_budget)", over), ("P(late_or_over_budget)", both)):
        p, l, h = proportion_ci(k, n, conf)
        rows.append(("risk", name, p, l, h, "prob"))
    # VaR / CVaR on the loss = amount beyond the target
    dl = df.total_duration.to_numpy() - deadline
    cl = df.total_cost.to_numpy() - budget
    v, c = var_cvar(dl, var_level)
    rows += [("risk", f"VaR{int(var_level*100)}_schedule_overrun", v, np.nan, np.nan, "days"),
             ("risk", f"CVaR{int(var_level*100)}_schedule_overrun", c, np.nan, np.nan, "days")]
    v, c = var_cvar(cl, var_level)
    rows += [("risk", f"VaR{int(var_level*100)}_cost_overrun", v, np.nan, np.nan, "INR"),
             ("risk", f"CVaR{int(var_level*100)}_cost_overrun", c, np.nan, np.nan, "INR")]
    return pd.DataFrame(rows, columns=["variable", "metric", "value", "ci_low", "ci_high", "unit"])
