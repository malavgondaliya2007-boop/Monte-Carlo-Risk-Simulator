-- Monte Carlo Risk Simulator - relational schema (SQLite)
PRAGMA foreign_keys = ON;

DROP TABLE IF EXISTS theory_convergence;
DROP TABLE IF EXISTS sensitivity_results;
DROP TABLE IF EXISTS scenario_summary;
DROP TABLE IF EXISTS task_run_stats;
DROP TABLE IF EXISTS task_samples;
DROP TABLE IF EXISTS simulation_results;
DROP TABLE IF EXISTS simulation_runs;
DROP TABLE IF EXISTS scenario_adjustments;
DROP TABLE IF EXISTS task_dependencies;
DROP TABLE IF EXISTS risk_events;
DROP TABLE IF EXISTS tasks;
DROP TABLE IF EXISTS scenarios;

CREATE TABLE scenarios (
    scenario_id               TEXT PRIMARY KEY,
    scenario_name             TEXT NOT NULL,
    description               TEXT,
    deadline_days             REAL NOT NULL CHECK (deadline_days > 0),
    budget_inr                REAL NOT NULL CHECK (budget_inr > 0),
    overhead_cost_per_day_inr REAL NOT NULL,
    fixed_cost_inr            REAL NOT NULL
);

CREATE TABLE tasks (
    task_id         TEXT PRIMARY KEY,
    task_name       TEXT NOT NULL,
    optimistic      REAL NOT NULL,
    most_likely     REAL NOT NULL,
    pessimistic     REAL NOT NULL,
    distribution    TEXT NOT NULL CHECK (distribution IN ('triangular','lognormal','normal')),
    daily_cost_inr  INTEGER NOT NULL,
    estimate_source TEXT,
    CHECK (optimistic <= most_likely AND most_likely <= pessimistic)
);

CREATE TABLE task_dependencies (
    task_id        TEXT NOT NULL REFERENCES tasks(task_id),
    predecessor_id TEXT NOT NULL REFERENCES tasks(task_id),
    PRIMARY KEY (task_id, predecessor_id)
);

CREATE TABLE risk_events (
    event_id          TEXT PRIMARY KEY,
    event_name        TEXT NOT NULL,
    poisson_rate      REAL NOT NULL CHECK (poisson_rate >= 0),
    delay_median_days REAL NOT NULL,
    delay_sigma       REAL NOT NULL,
    description       TEXT
);

CREATE TABLE scenario_adjustments (
    scenario_id TEXT NOT NULL REFERENCES scenarios(scenario_id),
    target_type TEXT NOT NULL CHECK (target_type IN ('task','risk')),
    target_id   TEXT NOT NULL,          -- task_id, event_id or 'ALL'
    parameter   TEXT NOT NULL,          -- duration | daily_cost | poisson_rate
    multiplier  REAL NOT NULL
);

CREATE TABLE simulation_runs (
    run_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    scenario_id   TEXT NOT NULL REFERENCES scenarios(scenario_id),
    n_simulations INTEGER NOT NULL CHECK (n_simulations >= 10000),
    seed          INTEGER NOT NULL,
    runtime_sec   REAL,
    created_at    TEXT DEFAULT (datetime('now'))
);

-- one row per simulated project (iteration)
CREATE TABLE simulation_results (
    run_id         INTEGER NOT NULL REFERENCES simulation_runs(run_id),
    iteration      INTEGER NOT NULL,
    total_duration REAL NOT NULL,
    total_cost     REAL NOT NULL,
    n_risk_events  INTEGER NOT NULL,
    risk_delay     REAL NOT NULL,
    met_deadline   INTEGER NOT NULL CHECK (met_deadline IN (0,1)),
    within_budget  INTEGER NOT NULL CHECK (within_budget IN (0,1)),
    PRIMARY KEY (run_id, iteration)
);
CREATE INDEX idx_results_duration ON simulation_results(run_id, total_duration);

-- sampled task durations for the first iterations of each run (for task-level SQL analysis)
CREATE TABLE task_samples (
    run_id      INTEGER NOT NULL REFERENCES simulation_runs(run_id),
    iteration   INTEGER NOT NULL,
    task_id     TEXT NOT NULL REFERENCES tasks(task_id),
    duration    REAL NOT NULL,
    is_critical INTEGER NOT NULL CHECK (is_critical IN (0,1)),
    PRIMARY KEY (run_id, iteration, task_id)
);

CREATE TABLE task_run_stats (
    run_id                INTEGER NOT NULL REFERENCES simulation_runs(run_id),
    task_id               TEXT NOT NULL REFERENCES tasks(task_id),
    mean_duration         REAL,
    criticality_index_pct REAL,
    PRIMARY KEY (run_id, task_id)
);

CREATE TABLE scenario_summary (
    run_id   INTEGER NOT NULL REFERENCES simulation_runs(run_id),
    variable TEXT NOT NULL,
    metric   TEXT NOT NULL,
    value    REAL,
    ci_low   REAL,
    ci_high  REAL,
    unit     TEXT,
    PRIMARY KEY (run_id, variable, metric)
);

CREATE TABLE sensitivity_results (
    run_id                      INTEGER NOT NULL REFERENCES simulation_runs(run_id),
    input                       TEXT NOT NULL,
    spearman_duration           REAL,
    spearman_cost               REAL,
    variance_share_duration_pct REAL,
    p95_reduction_days          REAL,
    p_late_reduction            REAL,
    PRIMARY KEY (run_id, input)
);

CREATE TABLE theory_convergence (
    n              INTEGER PRIMARY KEY,
    rmse_mean      REAL,
    theory_se_mean REAL,
    rmse_prob      REAL,
    theory_se_prob REAL
);
