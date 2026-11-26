"""SQLite storage of scenario parameters and simulation outputs."""
from __future__ import annotations

import sqlite3

import numpy as np
import pandas as pd

from . import config

TASK_SAMPLE_ROWS = 5_000  # task-level samples stored per run (keeps the DB small)


def connect(path=config.DB_PATH) -> sqlite3.Connection:
    con = sqlite3.connect(path)
    con.execute("PRAGMA foreign_keys = ON")
    return con


def create_schema(con):
    con.executescript((config.SQL_DIR / "schema.sql").read_text())


def load_parameters(con, tasks, risks, scenarios, adjustments):
    tasks[["task_id", "task_name", "optimistic", "most_likely", "pessimistic", "distribution",
           "daily_cost_inr", "estimate_source"]].to_sql("tasks", con, if_exists="append", index=False)
    deps = [(r.task_id, p) for r in tasks.itertuples() for p in r.predecessors.split(";") if p]
    con.executemany("INSERT INTO task_dependencies VALUES (?, ?)", deps)
    risks.to_sql("risk_events", con, if_exists="append", index=False)
    scenarios.to_sql("scenarios", con, if_exists="append", index=False)
    adjustments.to_sql("scenario_adjustments", con, if_exists="append", index=False)
    con.commit()


def save_run(con, result, runtime_sec, summary: pd.DataFrame, crit: pd.DataFrame) -> int:
    cur = con.execute("INSERT INTO simulation_runs (scenario_id, n_simulations, seed, runtime_sec) "
                      "VALUES (?, ?, ?, ?)",
                      (result.scenario.scenario_id, result.n, result.seed, runtime_sec))
    run_id = cur.lastrowid
    df = result.frame()
    df.insert(0, "run_id", run_id)
    df.to_sql("simulation_results", con, if_exists="append", index=False, chunksize=10_000)

    k = min(TASK_SAMPLE_ROWS, result.n)
    rows = []
    for t in result.order:
        rows.append(pd.DataFrame({"run_id": run_id, "iteration": np.arange(1, k + 1), "task_id": t,
                                  "duration": result.task_samples[t][:k],
                                  "is_critical": result.critical[t][:k].astype(int)}))
    pd.concat(rows).to_sql("task_samples", con, if_exists="append", index=False, chunksize=10_000)

    c = crit.rename(columns={})[["task_id", "mean_duration", "criticality_index_pct"]].copy()
    c.insert(0, "run_id", run_id)
    c.to_sql("task_run_stats", con, if_exists="append", index=False)
    s = summary.copy()
    s.insert(0, "run_id", run_id)
    s.to_sql("scenario_summary", con, if_exists="append", index=False)
    con.commit()
    return run_id


def save_sensitivity(con, run_id, spear: pd.DataFrame, whatif: pd.DataFrame):
    m = spear.merge(whatif[["input", "P95_reduction_days", "P_late_reduction"]], on="input")
    out = pd.DataFrame({"run_id": run_id, "input": m.input, "spearman_duration": m.spearman_duration,
                        "spearman_cost": m.spearman_cost,
                        "variance_share_duration_pct": m.variance_share_duration_pct,
                        "p95_reduction_days": m.P95_reduction_days,
                        "p_late_reduction": m.P_late_reduction})
    out.to_sql("sensitivity_results", con, if_exists="append", index=False)
    con.commit()


def save_convergence(con, conv: pd.DataFrame):
    conv.to_sql("theory_convergence", con, if_exists="append", index=False)
    con.commit()
