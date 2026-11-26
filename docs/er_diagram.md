# ER diagram

Tables are created by `sql/schema.sql`. PNG version: `docs/er_diagram.png`.

```mermaid
erDiagram
    SCENARIOS ||--o{ SCENARIO_ADJUSTMENTS : "is modified by"
    SCENARIOS ||--o{ SIMULATION_RUNS : "is simulated in"
    TASKS ||--o{ TASK_DEPENDENCIES : "has predecessor"
    TASKS ||--o{ TASK_DEPENDENCIES : "is predecessor of"
    SIMULATION_RUNS ||--|{ SIMULATION_RESULTS : "produces"
    SIMULATION_RUNS ||--o{ TASK_SAMPLES : "records"
    TASKS ||--o{ TASK_SAMPLES : "sampled as"
    SIMULATION_RUNS ||--o{ TASK_RUN_STATS : "summarises"
    TASKS ||--o{ TASK_RUN_STATS : "has"
    SIMULATION_RUNS ||--o{ SCENARIO_SUMMARY : "summarised by"
    SIMULATION_RUNS ||--o{ SENSITIVITY_RESULTS : "analysed by"
    RISK_EVENTS ||--o{ SENSITIVITY_RESULTS : "input"

    SCENARIOS {
        TEXT scenario_id PK
        TEXT scenario_name
        TEXT description
        REAL deadline_days
        REAL budget_inr
        REAL overhead_cost_per_day_inr
        REAL fixed_cost_inr
    }
    SCENARIO_ADJUSTMENTS {
        TEXT scenario_id FK
        TEXT target_type
        TEXT target_id
        TEXT parameter
        REAL multiplier
    }
    TASKS {
        TEXT task_id PK
        TEXT task_name
        REAL optimistic
        REAL most_likely
        REAL pessimistic
        TEXT distribution
        INTEGER daily_cost_inr
        TEXT estimate_source
    }
    TASK_DEPENDENCIES {
        TEXT task_id PK, FK
        TEXT predecessor_id PK, FK
    }
    RISK_EVENTS {
        TEXT event_id PK
        TEXT event_name
        REAL poisson_rate
        REAL delay_median_days
        REAL delay_sigma
        TEXT description
    }
    SIMULATION_RUNS {
        INTEGER run_id PK
        TEXT scenario_id FK
        INTEGER n_simulations
        INTEGER seed
        REAL runtime_sec
        TEXT created_at
    }
    SIMULATION_RESULTS {
        INTEGER run_id PK, FK
        INTEGER iteration PK
        REAL total_duration
        REAL total_cost
        INTEGER n_risk_events
        REAL risk_delay
        INTEGER met_deadline
        INTEGER within_budget
    }
    TASK_SAMPLES {
        INTEGER run_id PK, FK
        INTEGER iteration PK
        TEXT task_id PK, FK
        REAL duration
        INTEGER is_critical
    }
    TASK_RUN_STATS {
        INTEGER run_id PK, FK
        TEXT task_id PK, FK
        REAL mean_duration
        REAL criticality_index_pct
    }
    SCENARIO_SUMMARY {
        INTEGER run_id PK, FK
        TEXT variable PK
        TEXT metric PK
        REAL value
        REAL ci_low
        REAL ci_high
        TEXT unit
    }
    SENSITIVITY_RESULTS {
        INTEGER run_id PK, FK
        TEXT input PK
        REAL spearman_duration
        REAL spearman_cost
        REAL variance_share_duration_pct
        REAL p95_reduction_days
        REAL p_late_reduction
    }
THEORY_CONVERGENCE {
        INTEGER n PK
        REAL rmse_mean
        REAL theory_se_mean
        REAL rmse_prob
        REAL theory_se_prob
    }
```

Notes

- `task_dependencies` is a self-referencing many-to-many relation on `tasks` (a task can have several predecessors and be the predecessor of several tasks). Together these rows form the project DAG.
- `scenario_adjustments.target_id` points to a `tasks.task_id`, a `risk_events.event_id`, or the keyword `ALL`, so it is not a strict foreign key.
- `sensitivity_results.input` holds either a task_id or an event_id.
- `simulation_results` holds one row per simulated project (50,000 per run); `task_samples` keeps task-level draws for the first 5,000 iterations of each run to keep the database small.
