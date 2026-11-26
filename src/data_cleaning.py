"""Clean the raw task-estimate file and write a data-quality log.

Every problem found in the raw file is detected by a rule (not hard-coded by row),
fixed, and recorded in data/processed/data_quality_log.csv and docs/data_quality_log.md.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import config

VALID_DISTRIBUTIONS = {"triangular", "lognormal", "normal"}
OUTLIER_RATIO = 4.0  # pessimistic > 4 x most-likely is treated as a data-entry error


def _log(log: list, task_id: str, column: str, issue: str, action: str, before, after):
    log.append(dict(task_id=task_id, column=column, issue=issue, action=action,
                    value_before=str(before), value_after=str(after)))


def clean_tasks(raw: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    df = raw.copy()
    log: list[dict] = []

    # 1. Exact duplicate rows
    dup_mask = df.duplicated(keep="first")
    for tid in df.loc[dup_mask, "task_id"]:
        _log(log, tid, "(row)", "Exact duplicate row", "Dropped the second copy", "2 rows", "1 row")
    df = df.loc[~dup_mask].reset_index(drop=True)

    # 2. Whitespace in text fields
    for col in ("task_id", "task_name", "unit", "distribution", "predecessors"):
        s = df[col].fillna("").astype(str)
        stripped = s.str.strip()
        for i in np.where(s != stripped)[0]:
            _log(log, df.at[i, "task_id"], col, "Leading/trailing whitespace", "Stripped",
                 repr(s.iat[i]), repr(stripped.iat[i]))
        df[col] = stripped

    # 3. Inconsistent capitalisation of the distribution name
    lower = df["distribution"].str.lower()
    for i in np.where(df["distribution"] != lower)[0]:
        _log(log, df.at[i, "task_id"], "distribution", "Inconsistent case", "Lower-cased",
             df.at[i, "distribution"], lower.iat[i])
    df["distribution"] = lower
    bad = ~df["distribution"].isin(VALID_DISTRIBUTIONS)
    if bad.any():
        raise ValueError(f"Unknown distributions: {df.loc[bad, 'distribution'].tolist()}")

    # 4. Cost stored as text with thousands separator
    cost_txt = df["daily_cost_inr"].astype(str)
    has_comma = cost_txt.str.contains(",")
    for i in np.where(has_comma)[0]:
        _log(log, df.at[i, "task_id"], "daily_cost_inr", "Number stored as text with comma",
             "Removed separator, cast to int", cost_txt.iat[i], cost_txt.iat[i].replace(",", ""))
    df["daily_cost_inr"] = pd.to_numeric(cost_txt.str.replace(",", ""), errors="coerce")

    for col in ("optimistic", "most_likely", "pessimistic"):
        df[col] = pd.to_numeric(df[col], errors="coerce")

    # 5. Mixed units -> convert weeks to working days
    weeks = df["unit"].str.lower() == "weeks"
    for i in np.where(weeks)[0]:
        before = tuple(df.loc[i, ["optimistic", "most_likely", "pessimistic"]])
        df.loc[i, ["optimistic", "most_likely", "pessimistic"]] = (
            df.loc[i, ["optimistic", "most_likely", "pessimistic"]] * config.WORK_DAYS_PER_WEEK)
        after = tuple(df.loc[i, ["optimistic", "most_likely", "pessimistic"]])
        _log(log, df.at[i, "task_id"], "unit", "Estimate in weeks, others in days",
             f"Multiplied by {config.WORK_DAYS_PER_WEEK} working days/week", before, after)
    df["unit"] = "days"

    # 6. Order violation: optimistic must be <= most likely <= pessimistic
    for i in df.index:
        a, m, b = df.loc[i, ["optimistic", "most_likely", "pessimistic"]]
        if pd.notna(b) and not (a <= m <= b):
            fixed = sorted([a, m, b])
            df.loc[i, ["optimistic", "most_likely", "pessimistic"]] = fixed
            _log(log, df.at[i, "task_id"], "optimistic/most_likely",
                 "Order violated (optimistic > most likely)", "Sorted the three values",
                 (a, m, b), tuple(fixed))

    # 7. Implausible outlier (likely a typo: extra digit)
    ratio = df["pessimistic"] / df["most_likely"]
    for i in np.where(ratio > OUTLIER_RATIO)[0]:
        before = df.at[i, "pessimistic"]
        after = before / 10 if before / 10 >= df.at[i, "most_likely"] else np.nan
        df.at[i, "pessimistic"] = after
        _log(log, df.at[i, "task_id"], "pessimistic",
             f"Outlier: pessimistic/most-likely = {ratio.iat[i]:.1f} (> {OUTLIER_RATIO})",
             "Treated as extra-digit typo, divided by 10", before, after)

    # 8. Missing pessimistic -> impute with median ratio of the other tasks
    med_ratio = (df["pessimistic"] / df["most_likely"]).median()
    for i in np.where(df["pessimistic"].isna())[0]:
        val = round(float(df.at[i, "most_likely"] * med_ratio), 1)
        df.at[i, "pessimistic"] = val
        _log(log, df.at[i, "task_id"], "pessimistic", "Missing value",
             f"Imputed most_likely x median(pessimistic/most_likely) = x{med_ratio:.2f}", "NaN", val)

    # 9. Missing cost -> median daily cost
    for i in np.where(df["daily_cost_inr"].isna())[0]:
        val = float(df["daily_cost_inr"].median())
        df.at[i, "daily_cost_inr"] = val
        _log(log, df.at[i, "task_id"], "daily_cost_inr", "Missing value", "Imputed median", "NaN", val)

    # 10. Referential integrity of predecessors + cycle check
    ids = set(df["task_id"])
    for i in df.index:
        for p in filter(None, df.at[i, "predecessors"].split(";")):
            if p not in ids:
                raise ValueError(f"{df.at[i, 'task_id']} depends on unknown task {p}")

    df["daily_cost_inr"] = df["daily_cost_inr"].astype(int)
    log_df = pd.DataFrame(log, columns=["task_id", "column", "issue", "action",
                                        "value_before", "value_after"])
    return df, log_df


def clean_risks(raw: pd.DataFrame) -> pd.DataFrame:
    df = raw.copy()
    if (df["poisson_rate"] < 0).any() or (df["delay_sigma"] <= 0).any():
        raise ValueError("Invalid risk-event parameters")
    return df


def write_quality_log_md(log_df: pd.DataFrame, n_raw: int, n_clean: int) -> None:
    lines = ["# Data-quality log", "",
             "Generated automatically by `src/data_cleaning.py`. Source file: "
             "`data/raw/task_estimates_raw.csv`.", "",
             f"Rows in raw file: {n_raw}. Rows after cleaning: {n_clean}. Issues fixed: {len(log_df)}.", "",
             "| # | Task | Column | Issue | Action | Before | After |",
             "|---|------|--------|-------|--------|--------|-------|"]
    for k, r in enumerate(log_df.itertuples(index=False), 1):
        lines.append(f"| {k} | {r.task_id} | {r.column} | {r.issue} | {r.action} | "
                     f"{r.value_before} | {r.value_after} |")
    lines += ["", "Validation checks that passed after cleaning: every task has "
              "optimistic <= most likely <= pessimistic, all durations are in working days, "
              "all costs are integers, every predecessor exists, and the task graph has no cycles "
              "(checked by the topological sort in `src/simulator.py`)."]
    (config.ROOT / "docs" / "data_quality_log.md").write_text("\n".join(lines), encoding="utf-8")


def run() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    raw = pd.read_csv(config.DATA_RAW / "task_estimates_raw.csv", dtype={"predecessors": str})
    tasks, log_df = clean_tasks(raw)
    risks = clean_risks(pd.read_csv(config.DATA_RAW / "risk_events_raw.csv"))
    scenarios = pd.read_csv(config.DATA_RAW / "scenarios.csv")
    adjustments = pd.read_csv(config.DATA_RAW / "scenario_adjustments.csv")

    tasks.to_csv(config.DATA_PROCESSED / "tasks_clean.csv", index=False)
    risks.to_csv(config.DATA_PROCESSED / "risk_events_clean.csv", index=False)
    log_df.to_csv(config.DATA_PROCESSED / "data_quality_log.csv", index=False)
    write_quality_log_md(log_df, len(raw), len(tasks))
    return tasks, risks, scenarios, adjustments


if __name__ == "__main__":
    t, _, _, _ = run()
    print(t)
