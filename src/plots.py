"""All figures. Saved to outputs/figures as PNG (150 dpi)."""
from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy import stats

from . import config
from .distributions import lognormal_params, pert_normal_params

plt.rcParams.update({"figure.dpi": 110, "savefig.dpi": 150, "axes.grid": True, "grid.alpha": .3,
                     "axes.spines.top": False, "axes.spines.right": False, "font.size": 10})
C = {"S1": "#1f77b4", "S2": "#2ca02c", "S3": "#d62728", "theory": "#ff7f0e", "grey": "#555555"}


def _save(fig, name):
    fig.tight_layout()
    fig.savefig(config.FIGURES / name, bbox_inches="tight")
    plt.close(fig)


def input_distributions(result, tasks):
    fig, axes = plt.subplots(3, 4, figsize=(14, 9))
    for ax, r in zip(axes.flat, tasks.itertuples()):
        x = result.task_samples[r.task_id]
        ax.hist(x, bins=60, density=True, alpha=.55, color=C["S1"], label="simulated")
        g = np.linspace(x.min(), x.max(), 300)
        if r.distribution == "triangular":
            c = (r.most_likely - r.optimistic) / (r.pessimistic - r.optimistic)
            pdf = stats.triang.pdf(g, c, loc=r.optimistic, scale=r.pessimistic - r.optimistic)
        elif r.distribution == "lognormal":
            mu, s = lognormal_params(r.most_likely, r.pessimistic)
            pdf = stats.lognorm.pdf(g, s, scale=np.exp(mu))
        else:
            m, s = pert_normal_params(r.optimistic, r.most_likely, r.pessimistic)
            pdf = stats.norm.pdf(g, m, s)
        ax.plot(g, pdf, color=C["theory"], lw=2, label="theoretical pdf")
        ax.set_title(f"{r.task_id} {r.task_name[:26]}\n{r.distribution} ({r.optimistic:g}, "
                     f"{r.most_likely:g}, {r.pessimistic:g})", fontsize=9)
        ax.set_xlabel("days")
    axes.flat[0].legend(fontsize=8)
    fig.suptitle("Input distributions: simulated histogram vs theoretical density", fontsize=13)
    _save(fig, "01_input_distributions.png")


def duration_histogram(result, summary):
    x = result.total_duration
    d = result.scenario.deadline_days
    fig, ax = plt.subplots(figsize=(10, 5))
    ax.hist(x, bins=120, color=C["S1"], alpha=.7)
    get = lambda m: summary.query("variable=='total_duration' and metric==@m").value.iat[0]
    for m, ls in (("P50", "--"), ("P80", "-."), ("P95", ":")):
        ax.axvline(get(m), color="k", ls=ls, lw=1.3, label=f"{m} = {get(m):.1f} d")
    ax.axvline(x.mean(), color=C["theory"], lw=2, label=f"Mean = {x.mean():.1f} d")
    ax.axvline(d, color=C["S3"], lw=2.5, label=f"Deadline = {d:g} d")
    ax.fill_betweenx([0, ax.get_ylim()[1]], d, x.max(), color=C["S3"], alpha=.08)
    p = (x > d).mean()
    ax.text(d + 1, ax.get_ylim()[1] * .85, f"P(late) = {p:.1%}", color=C["S3"], fontsize=12)
    ax.set(xlabel="Project completion time (working days)", ylabel="Number of simulations",
           title=f"Baseline: distribution of completion time ({result.n:,} simulations)")
    ax.legend()
    _save(fig, "02_duration_histogram.png")


def cost_histogram(result):
    x = result.total_cost / 1e5
    b = result.scenario.budget_inr / 1e5
    fig, ax = plt.subplots(figsize=(10, 5))
    ax.hist(x, bins=120, color="#9467bd", alpha=.7)
    ax.axvline(x.mean(), color=C["theory"], lw=2, label=f"Mean = {x.mean():.2f} lakh")
    ax.axvline(np.quantile(x, .95), color="k", ls=":", label=f"P95 = {np.quantile(x, .95):.2f} lakh")
    ax.axvline(b, color=C["S3"], lw=2.5, label=f"Budget = {b:.1f} lakh")
    ax.text(b + .1, ax.get_ylim()[1] * .85, f"P(over budget) = {(x > b).mean():.1%}", color=C["S3"])
    ax.set(xlabel="Total project cost (lakh INR)", ylabel="Number of simulations",
           title="Baseline: distribution of total cost")
    ax.legend()
    _save(fig, "03_cost_histogram.png")


def s_curves(results):
    fig, ax = plt.subplots(figsize=(10, 5))
    for k, r in results.items():
        x = np.sort(r.total_duration)
        ax.plot(x, np.arange(1, len(x) + 1) / len(x), color=C[k], lw=2,
                label=f"{k} {r.scenario.name}: P(on time) = {(x <= r.scenario.deadline_days).mean():.1%}")
    d = next(iter(results.values())).scenario.deadline_days
    ax.axvline(d, color="k", ls="--", label=f"Deadline {d:g} d")
    ax.axhline(.8, color=C["grey"], ls=":", lw=1)
    ax.axhline(.95, color=C["grey"], ls=":", lw=1)
    ax.set(xlabel="Completion time (days)", ylabel="P(finish by this day)",
           title="S-curves (cumulative distribution) by scenario")
    ax.legend(loc="lower right")
    _save(fig, "04_s_curves_by_scenario.png")


def scatter_time_cost(result):
    x, y = result.total_duration, result.total_cost / 1e5
    d, b = result.scenario.deadline_days, result.scenario.budget_inr / 1e5
    fig, ax = plt.subplots(figsize=(8, 6))
    idx = np.random.default_rng(0).choice(len(x), 8000, replace=False)
    bad = (x[idx] > d) | (y[idx] > b)
    ax.scatter(x[idx][~bad], y[idx][~bad], s=4, alpha=.35, color=C["S2"], label="on time and on budget")
    ax.scatter(x[idx][bad], y[idx][bad], s=4, alpha=.35, color=C["S3"], label="late or over budget")
    ax.axvline(d, color="k", ls="--")
    ax.axhline(b, color="k", ls="--")
    r = stats.pearsonr(x, y).statistic
    ax.set(xlabel="Completion time (days)", ylabel="Total cost (lakh INR)",
           title=f"Time vs cost (8,000-point sample), Pearson r = {r:.2f}")
    ax.legend(markerscale=4)
    _save(fig, "05_time_vs_cost.png")


def law_of_large_numbers(result):
    x = result.total_duration
    n = np.arange(1, len(x) + 1)
    run_mean = np.cumsum(x) / n
    run_sd = np.sqrt(np.maximum(np.cumsum(x ** 2) / n - run_mean ** 2, 0))
    half = 1.96 * run_sd / np.sqrt(n)
    fig, ax = plt.subplots(figsize=(10, 5))
    ax.plot(n, run_mean, color=C["S1"], lw=1.2, label="running mean")
    ax.fill_between(n[9:], (run_mean - half)[9:], (run_mean + half)[9:], color=C["S1"], alpha=.2,
                    label="95% CI")
    ax.axhline(x.mean(), color=C["theory"], ls="--", label=f"final mean {x.mean():.2f} d")
    ax.axvline(10_000, color=C["grey"], ls=":", label="n = 10,000")
    ax.set_xscale("log")
    ax.set(xlabel="Number of simulations (log scale)", ylabel="Mean completion time (days)",
           title="Law of large numbers: the running mean settles down as n grows")
    ax.legend()
    _save(fig, "06_law_of_large_numbers.png")


def normal_sum_validation(x, info):
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    ax = axes[0]
    ax.hist(x, bins=100, density=True, alpha=.55, color=C["S1"], label="simulation")
    g = np.linspace(x.min(), x.max(), 400)
    ax.plot(g, stats.norm.pdf(g, info["mu"], info["sd"]), color=C["theory"], lw=2.5,
            label=f"theory N({info['mu']:.2f}, {info['sd']:.2f}²)")
    ax.axvline(info["d"], color=C["S3"], ls="--", label=f"threshold {info['d']} d")
    ax.set(xlabel="Sum of 9 independent normal task durations (days)", ylabel="density",
           title="Sum of independent normals: theory vs simulation")
    ax.legend()
    stats.probplot(x[:5000], dist="norm", sparams=(info["mu"], info["sd"]), plot=axes[1])
    axes[1].set_title(f"Q-Q plot vs theoretical normal (KS p = {info['ks_p']:.2f})")
    _save(fig, "07_normal_sum_theory_vs_sim.png")


def convergence(conv, slopes):
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    for ax, col, th, title, sl in (
            (axes[0], "rmse_mean", "theory_se_mean", "Error of the simulated mean", slopes["slope_mean"]),
            (axes[1], "rmse_prob", "theory_se_prob", "Error of the simulated P(T > d)", slopes["slope_prob"])):
        ax.loglog(conv.n, conv[col], "o-", color=C["S1"], lw=2, label=f"observed RMSE (slope {sl:.3f})")
        ax.loglog(conv.n, conv[th], "--", color=C["theory"], lw=2, label="theory  ∝ 1/√n (slope -0.5)")
        ax.set(xlabel="number of simulations n", ylabel="RMSE over 200 replications", title=title)
        ax.legend()
    fig.suptitle("Monte Carlo error shrinks in proportion to 1/√n", fontsize=13)
    _save(fig, "08_convergence_1_over_sqrt_n.png")


def coverage(cov_df, info):
    sub = cov_df.head(100)
    fig, ax = plt.subplots(figsize=(11, 5))
    for r in sub.itertuples():
        col = C["S2"] if r.contains_true else C["S3"]
        ax.plot([r.replication, r.replication], [r.ci_low, r.ci_high], color=col, lw=1.6)
        ax.plot(r.replication, r.mean, "o", color=col, ms=2.5)
    ax.axhline(info["true_mean"], color="k", ls="--", label=f"true mean {info['true_mean']:.2f}")
    ax.set(xlabel="replication (first 100 shown)", ylabel="95% CI for mean (days)",
           title=f"Coverage check: {info['k']}/{info['reps']} = {info['coverage']:.1%} of 95% CIs "
                 f"contain the true mean (red = missed)")
    ax.legend()
    _save(fig, "09_ci_coverage.png")


def tornado(spear):
    s = spear.sort_values("spearman_duration", key=np.abs).tail(10)
    fig, ax = plt.subplots(figsize=(9, 5.5))
    ax.barh(s.input, s.spearman_duration, color=[C["S3"] if v > 0 else C["S2"] for v in s.spearman_duration])
    for y, (v, sh) in enumerate(zip(s.spearman_duration, s.variance_share_duration_pct)):
        ax.text(v + .01, y, f"ρ={v:.2f}  ({sh:.0f}% of variance)", va="center", fontsize=9)
    ax.set_xlim(0, max(s.spearman_duration) * 1.45)
    ax.set(xlabel="Spearman rank correlation with completion time",
           title="Sensitivity (tornado): which inputs drive schedule risk")
    _save(fig, "10_tornado_sensitivity.png")


def criticality(crit, tasks):
    m = crit.merge(tasks[["task_id", "task_name"]], on="task_id")
    fig, ax = plt.subplots(figsize=(10, 5))
    ax.bar(m.task_id, m.criticality_index_pct, color=C["S1"])
    for i, v in enumerate(m.criticality_index_pct):
        ax.text(i, v + 1.5, f"{v:.0f}%", ha="center", fontsize=9)
    ax.set_ylim(0, 112)
    ax.set(ylabel="% of runs on critical path", title="Criticality index of each task (baseline)")
    _save(fig, "11_criticality_index.png")


def whatif(wi):
    s = wi.sort_values("P95_reduction_days").tail(10)
    fig, ax = plt.subplots(figsize=(9, 5.5))
    ax.barh(s.input, s.P95_reduction_days, color="#8c564b")
    for y, (v, p) in enumerate(zip(s.P95_reduction_days, s.P_late_reduction)):
        ax.text(v + .05, y, f"-{v:.2f} d P95,  -{p*100:.1f} pts P(late)", va="center", fontsize=9)
    ax.set_xlim(0, s.P95_reduction_days.max() * 1.6)
    ax.set(xlabel="Reduction in P95 completion time if this input had no uncertainty (days)",
           title="What-if: removing the uncertainty of one input at a time")
    _save(fig, "12_whatif_uncertainty_removal.png")


def risk_events_box(result):
    df = result.frame()
    df["events"] = df.n_risk_events.clip(upper=5)
    groups = [df.loc[df.events == k, "total_duration"] for k in range(6)]
    fig, ax = plt.subplots(figsize=(10, 5))
    ax.boxplot(groups, tick_labels=["0", "1", "2", "3", "4", "5+"], showfliers=False)
    ax.axhline(result.scenario.deadline_days, color=C["S3"], ls="--", label="deadline")
    for k, g in enumerate(groups, 1):
        ax.text(k, ax.get_ylim()[0] + 1, f"{len(g)/len(df):.1%}", ha="center", fontsize=9)
    ax.set(xlabel="Number of risk events in the project (Poisson)", ylabel="Completion time (days)",
           title="Effect of Poisson risk events on completion time (label = share of runs)")
    ax.legend()
    _save(fig, "13_risk_events_effect.png")


def scenario_box(results):
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    keys = list(results)
    labels = [f"{k}\n{results[k].scenario.name}" for k in keys]
    axes[0].boxplot([results[k].total_duration for k in keys], tick_labels=labels, showfliers=False)
    axes[0].axhline(results[keys[0]].scenario.deadline_days, color=C["S3"], ls="--", label="deadline")
    axes[0].set(ylabel="days", title="Completion time by scenario")
    axes[0].legend()
    axes[1].boxplot([results[k].total_cost / 1e5 for k in keys], tick_labels=labels, showfliers=False)
    axes[1].axhline(results[keys[0]].scenario.budget_inr / 1e5, color=C["S3"], ls="--", label="budget")
    axes[1].set(ylabel="lakh INR", title="Total cost by scenario")
    axes[1].legend()
    _save(fig, "14_scenario_comparison.png")
