"""Sensitivity analysis (stretch goal): which input drives the most risk?

* Spearman rank correlation between each sampled input and the outcome (tornado chart)
* Contribution to variance  = rho^2 / sum(rho^2)
* What-if with common random numbers: freeze one input at its mean, re-run, measure the drop
  in P95 and P(late). Same seed => differences are due to the input, not to simulation noise.
* Criticality index: % of runs in which a task lies on the critical path.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats

from .distributions import compound_poisson_moments, theoretical_moments
from .simulator import Scenario, simulate


def spearman_table(result) -> pd.DataFrame:
    inputs = result.inputs_frame()
    rows = []
    for col in inputs.columns:
        rd = stats.spearmanr(inputs[col], result.total_duration).statistic
        rc = stats.spearmanr(inputs[col], result.total_cost).statistic
        rows.append((col, rd, rc))
    df = pd.DataFrame(rows, columns=["input", "spearman_duration", "spearman_cost"])
    df["variance_share_duration_pct"] = 100 * df.spearman_duration ** 2 / (df.spearman_duration ** 2).sum()
    df["variance_share_cost_pct"] = 100 * df.spearman_cost ** 2 / (df.spearman_cost ** 2).sum()
    return df.sort_values("spearman_duration", key=np.abs, ascending=False).reset_index(drop=True)


def whatif_table(sc: Scenario, n: int, seed: int) -> pd.DataFrame:
    base = simulate(sc, n, seed)
    b95 = np.quantile(base.total_duration, .95)
    blate = (base.total_duration > sc.deadline_days).mean()
    rows = []
    t = sc.tasks.set_index("task_id")
    means = {k: theoretical_moments(r.distribution, r.optimistic, r.most_likely, r.pessimistic)[0]
             * sc.duration_mult[k] for k, r in t.iterrows()}
    for r in sc.risks.itertuples():
        means[r.event_id] = compound_poisson_moments(r.poisson_rate * sc.rate_mult[r.event_id],
                                                     r.delay_median_days, r.delay_sigma)[0]
    for k, v in means.items():
        res = simulate(sc, n, seed, fixed={k: v})
        p95 = np.quantile(res.total_duration, .95)
        late = (res.total_duration > sc.deadline_days).mean()
        rows.append((k, v, b95, p95, b95 - p95, blate, late, blate - late))
    df = pd.DataFrame(rows, columns=["input", "frozen_at_mean", "baseline_P95", "P95_if_frozen",
                                     "P95_reduction_days", "baseline_P_late", "P_late_if_frozen",
                                     "P_late_reduction"])
    return df.sort_values("P95_reduction_days", ascending=False).reset_index(drop=True)


def criticality_table(result) -> pd.DataFrame:
    rows = [(t, result.task_samples[t].mean(), result.critical[t].mean() * 100) for t in result.order]
    return pd.DataFrame(rows, columns=["task_id", "mean_duration", "criticality_index_pct"])
