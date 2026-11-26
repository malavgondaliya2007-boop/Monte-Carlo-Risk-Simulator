"""End-to-end pipeline:  python -m src.main

clean data -> build scenarios -> simulate (>=10,000 runs each) -> statistics -> theory checks
-> sensitivity -> SQLite -> SQL queries -> figures and tables.
"""
from __future__ import annotations

import json
import time

import pandas as pd

from . import config, data_cleaning, database, plots, run_queries, sensitivity, theory_validation
from .simulator import build_scenarios, simulate
from .statistics_utils import summarise


def main(n: int = config.N_SIMULATIONS, make_plots: bool = True) -> dict:
    t_start = time.time()
    print("[1/7] Cleaning data ...")
    tasks, risks, scen_df, adj_df = data_cleaning.run()

    print("[2/7] Creating database ...")
    if config.DB_PATH.exists():
        config.DB_PATH.unlink()
    con = database.connect()
    database.create_schema(con)
    database.load_parameters(con, tasks, risks, scen_df, adj_df)

    print(f"[3/7] Running {n:,} simulations per scenario ...")
    scenarios = build_scenarios(tasks, risks, scen_df, adj_df)
    results, summaries, run_ids = {}, {}, {}
    for sid, sc in scenarios.items():
        t0 = time.time()
        res = simulate(sc, n, config.SCENARIO_SEEDS[sid])
        rt = time.time() - t0
        summ = summarise(res.frame(), sc.deadline_days, sc.budget_inr, config.CONFIDENCE, config.VAR_LEVEL)
        crit = sensitivity.criticality_table(res)
        run_ids[sid] = database.save_run(con, res, rt, summ, crit)
        results[sid], summaries[sid] = res, summ
        summ.to_csv(config.TABLES / f"summary_{sid}.csv", index=False)
        crit.to_csv(config.TABLES / f"criticality_{sid}.csv", index=False)
        print(f"      {sid} {sc.name:<10} {rt:.2f}s  mean={res.total_duration.mean():.2f} d  "
              f"P95={pd.Series(res.total_duration).quantile(.95):.2f} d  "
              f"P(late)={(res.total_duration > sc.deadline_days).mean():.3f}")

    print("[4/7] Theory vs experiment ...")
    ns_table, ns_x, ns_info = theory_validation.normal_sum_check(tasks)
    conv, slopes = theory_validation.convergence_study(tasks)
    cov_df, cov_info = theory_validation.coverage_study(tasks)
    inp = theory_validation.input_distribution_check(tasks, risks)
    pert = theory_validation.pert_vs_montecarlo(tasks, risks, results["S1"].total_duration,
                                                scenarios["S1"].deadline_days)
    ns_table.to_csv(config.TABLES / "theory_normal_sum.csv", index=False)
    conv.to_csv(config.TABLES / "theory_convergence.csv", index=False)
    inp.to_csv(config.TABLES / "theory_input_moments.csv", index=False)
    pert.to_csv(config.TABLES / "theory_pert_vs_montecarlo.csv", index=False)
    database.save_convergence(con, conv)

    print("[5/7] Sensitivity analysis ...")
    spear = sensitivity.spearman_table(results["S1"])
    wi = sensitivity.whatif_table(scenarios["S1"], n, config.SENSITIVITY_SEED)
    spear.to_csv(config.TABLES / "sensitivity_spearman.csv", index=False)
    wi.to_csv(config.TABLES / "sensitivity_whatif.csv", index=False)
    database.save_sensitivity(con, run_ids["S1"], spear, wi)
    con.close()

    print("[6/7] SQL analytical queries ...")
    run_queries.run_all(verbose=False)

    if make_plots:
        print("[7/7] Figures ...")
        r1 = results["S1"]
        plots.input_distributions(r1, tasks)
        plots.duration_histogram(r1, summaries["S1"])
        plots.cost_histogram(r1)
        plots.s_curves(results)
        plots.scatter_time_cost(r1)
        plots.law_of_large_numbers(r1)
        plots.normal_sum_validation(ns_x, ns_info)
        plots.convergence(conv, slopes)
        plots.coverage(cov_df, cov_info)
        plots.tornado(spear)
        plots.criticality(sensitivity.criticality_table(r1), tasks)
        plots.whatif(wi)
        plots.risk_events_box(r1)
        plots.scenario_box(results)

    key = {
        sid: {m: float(summaries[sid].query("metric == @m").value.iat[0]) if m.startswith("P(") or "VaR" in m
              else float(summaries[sid].query("variable=='total_duration' and metric == @m").value.iat[0])
              for m in ("mean", "P50", "P80", "P95", "P(late)", "P(over_budget)",
                        "VaR95_schedule_overrun", "CVaR95_schedule_overrun")}
        for sid in results}
    key["theory"] = {"normal_sum": ns_info | {"ks_stat": float(ns_info["ks_stat"])},
                     "convergence_slopes": slopes, "coverage": cov_info}
    (config.TABLES / "key_results.json").write_text(json.dumps(key, indent=2, default=float))
    print(f"Done in {time.time() - t_start:.1f}s. Outputs in {config.OUTPUTS}")
    return dict(results=results, summaries=summaries, normal_sum=ns_table, convergence=conv,
                slopes=slopes, coverage=cov_info, inputs=inp, pert=pert, spearman=spear, whatif=wi)


if __name__ == "__main__":
    main()
