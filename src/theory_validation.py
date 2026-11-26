"""Theory vs experiment.

1. Sum of independent normals: T = X1 + ... + Xk, Xi ~ N(mu_i, s_i^2)  =>  T ~ N(sum mu_i, sum s_i^2).
   Compare analytical mean, sd, P95 and P(T > d) with simulation.
2. Error shrinks like 1/sqrt(n): RMSE of the simulated mean over many replications, log-log slope ~ -0.5.
3. Coverage: about 95% of 95% confidence intervals should contain the true mean.
4. Input-distribution checks: simulated vs exact mean/variance for every task and risk event.
5. Classical PERT (analytical, one critical path) vs full Monte Carlo -> explains merge bias.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats

from . import config
from .distributions import (compound_poisson_moments, pert_normal_params, sample_compound_poisson,
                            sample_task, theoretical_moments)
from .statistics_utils import mean_ci, proportion_ci

CHAIN = ["T01", "T02", "T03", "T04", "T07", "T08", "T09", "T10", "T12"]  # nominal critical path


def chain_params(tasks: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    t = tasks.set_index("task_id").loc[CHAIN]
    mus, sds = zip(*(pert_normal_params(r.optimistic, r.most_likely, r.pessimistic) for r in t.itertuples()))
    return np.array(mus), np.array(sds)


def simulate_chain(rng, mus, sds, n):
    return rng.normal(mus[:, None], sds[:, None], size=(len(mus), n)).sum(axis=0)


def normal_sum_check(tasks: pd.DataFrame, n: int = 100_000, seed: int = config.THEORY_SEED):
    mus, sds = chain_params(tasks)
    mu, sd = mus.sum(), np.sqrt((sds ** 2).sum())
    d = int(round(mu + sd))  # threshold one sd above the mean -> P = 1 - Phi(1) ~ 0.1587
    rng = np.random.default_rng(seed)
    x = simulate_chain(rng, mus, sds, n)
    m, lo, hi = mean_ci(x)
    p, plo, phi = proportion_ci(int((x > d).sum()), n)
    ks = stats.kstest(x, stats.norm(mu, sd).cdf)
    table = pd.DataFrame([
        ("Mean (days)", mu, m, lo, hi),
        ("Std dev (days)", sd, x.std(ddof=1), np.nan, np.nan),
        ("P50 (days)", mu, np.quantile(x, .5), np.nan, np.nan),
        ("P95 (days)", mu + stats.norm.ppf(.95) * sd, np.quantile(x, .95), np.nan, np.nan),
        (f"P(T > {d} days)", 1 - stats.norm.cdf(d, mu, sd), p, plo, phi),
    ], columns=["quantity", "theory", "simulation", "ci_low", "ci_high"])
    table["abs_error"] = (table.simulation - table.theory).abs()
    table["theory_inside_ci"] = [(lo <= t <= hi) if not np.isnan(lo) else None
                                 for t, lo, hi in zip(table.theory, table.ci_low, table.ci_high)]
    return table, x, dict(mu=mu, sd=sd, d=d, ks_stat=ks.statistic, ks_p=ks.pvalue)


def convergence_study(tasks: pd.DataFrame, sizes=config.CONVERGENCE_SIZES,
                      reps=config.CONVERGENCE_REPLICATIONS, seed=config.THEORY_SEED + 1):
    mus, sds = chain_params(tasks)
    mu, sd = mus.sum(), np.sqrt((sds ** 2).sum())
    d = int(round(mu + sd))
    p_true = 1 - stats.norm.cdf(d, mu, sd)
    rng = np.random.default_rng(seed)
    rows = []
    for n in sizes:
        # sum of k independent normals sampled directly (k x n draws per replication)
        means, probs = np.empty(reps), np.empty(reps)
        for r in range(reps):
            x = simulate_chain(rng, mus, sds, n)
            means[r], probs[r] = x.mean(), (x > d).mean()
        rows.append(dict(n=n,
                         rmse_mean=float(np.sqrt(((means - mu) ** 2).mean())),
                         theory_se_mean=float(sd / np.sqrt(n)),
                         rmse_prob=float(np.sqrt(((probs - p_true) ** 2).mean())),
                         theory_se_prob=float(np.sqrt(p_true * (1 - p_true) / n))))
    df = pd.DataFrame(rows)
    slope_mean = np.polyfit(np.log10(df.n), np.log10(df.rmse_mean), 1)[0]
    slope_prob = np.polyfit(np.log10(df.n), np.log10(df.rmse_prob), 1)[0]
    return df, dict(slope_mean=float(slope_mean), slope_prob=float(slope_prob), p_true=float(p_true))


def coverage_study(tasks: pd.DataFrame, reps=config.COVERAGE_REPLICATIONS,
                   n=config.COVERAGE_SAMPLE_SIZE, seed=config.THEORY_SEED + 2):
    mus, sds = chain_params(tasks)
    mu = mus.sum()
    rng = np.random.default_rng(seed)
    rows = []
    for r in range(reps):
        x = simulate_chain(rng, mus, sds, n)
        m, lo, hi = mean_ci(x)
        rows.append((r + 1, m, lo, hi, lo <= mu <= hi))
    df = pd.DataFrame(rows, columns=["replication", "mean", "ci_low", "ci_high", "contains_true"])
    k = int(df.contains_true.sum())
    cov, clo, chi = proportion_ci(k, reps)
    return df, dict(true_mean=float(mu), coverage=cov, ci_low=clo, ci_high=chi, k=k, reps=reps)


def input_distribution_check(tasks, risks, n=200_000, seed=config.THEORY_SEED + 3):
    rng = np.random.default_rng(seed)
    rows = []
    for r in tasks.itertuples():
        x = sample_task(rng, r.distribution, r.optimistic, r.most_likely, r.pessimistic, n)
        tm, tv = theoretical_moments(r.distribution, r.optimistic, r.most_likely, r.pessimistic)
        rows.append((r.task_id, r.distribution, tm, x.mean(), tv, x.var(ddof=1)))
    for r in risks.itertuples():
        c, s = sample_compound_poisson(rng, r.poisson_rate, r.delay_median_days, r.delay_sigma, n)
        rows.append((f"{r.event_id} count", "poisson", r.poisson_rate, c.mean(), r.poisson_rate, c.var(ddof=1)))
        tm, tv = compound_poisson_moments(r.poisson_rate, r.delay_median_days, r.delay_sigma)
        rows.append((f"{r.event_id} delay", "compound poisson", tm, s.mean(), tv, s.var(ddof=1)))
    df = pd.DataFrame(rows, columns=["input", "distribution", "theory_mean", "sim_mean",
                                     "theory_var", "sim_var"])
    df["mean_rel_error_pct"] = 100 * (df.sim_mean - df.theory_mean).abs() / df.theory_mean
    df["var_rel_error_pct"] = 100 * (df.sim_var - df.theory_var).abs() / df.theory_var
    return df


def pert_vs_montecarlo(tasks, risks, sim_duration: np.ndarray, deadline: float):
    """Classical PERT: mean = sum of PERT means on one critical path, var = sum of PERT variances,
    normal approximation. It ignores (a) other near-critical paths (merge bias) and (b) risk events."""
    mus, sds = chain_params(tasks)
    mu, sd = mus.sum(), np.sqrt((sds ** 2).sum())
    risk_mean = sum(compound_poisson_moments(r.poisson_rate, r.delay_median_days, r.delay_sigma)[0]
                    for r in risks.itertuples())
    risk_var = sum(compound_poisson_moments(r.poisson_rate, r.delay_median_days, r.delay_sigma)[1]
                   for r in risks.itertuples())
    rows = [
        ("Mean (days)", mu, mu + risk_mean, sim_duration.mean()),
        ("Std dev (days)", sd, np.sqrt(sd ** 2 + risk_var), sim_duration.std(ddof=1)),
        ("P95 (days)", mu + 1.645 * sd, mu + risk_mean + 1.645 * np.sqrt(sd ** 2 + risk_var),
         np.quantile(sim_duration, .95)),
        (f"P(T > {deadline:g})", 1 - stats.norm.cdf(deadline, mu, sd),
         1 - stats.norm.cdf(deadline, mu + risk_mean, np.sqrt(sd ** 2 + risk_var)),
         (sim_duration > deadline).mean()),
    ]
    return pd.DataFrame(rows, columns=["quantity", "pert_path_only", "pert_plus_risk_events",
                                       "monte_carlo_full_network"])
