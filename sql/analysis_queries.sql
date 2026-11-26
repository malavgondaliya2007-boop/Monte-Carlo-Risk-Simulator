-- Analytical queries. Each query starts with a "-- name:" line (parsed by src/run_queries.py).

-- name: q1_scenario_risk_overview
-- Mean outcome and probability of a bad outcome for every scenario (aggregation + join)
SELECT s.scenario_id,
       s.scenario_name,
       COUNT(*)                                   AS n_simulations,
       ROUND(AVG(r.total_duration), 2)            AS mean_duration_days,
       ROUND(MIN(r.total_duration), 2)            AS min_days,
       ROUND(MAX(r.total_duration), 2)            AS max_days,
       ROUND(AVG(r.total_cost) / 100000.0, 2)     AS mean_cost_lakh_inr,
       ROUND(1.0 - AVG(r.met_deadline), 4)        AS p_late,
       ROUND(1.0 - AVG(r.within_budget), 4)       AS p_over_budget
FROM simulation_results r
JOIN simulation_runs  sr ON sr.run_id = r.run_id
JOIN scenarios        s  ON s.scenario_id = sr.scenario_id
GROUP BY s.scenario_id, s.scenario_name
ORDER BY s.scenario_id;

-- name: q2_duration_percentiles_window
-- P50 / P80 / P90 / P95 of completion time per scenario using a window function (ROW_NUMBER)
WITH ranked AS (
    SELECT sr.scenario_id, r.total_duration,
           ROW_NUMBER() OVER (PARTITION BY r.run_id ORDER BY r.total_duration) AS rn,
           COUNT(*)     OVER (PARTITION BY r.run_id)                           AS n
    FROM simulation_results r JOIN simulation_runs sr ON sr.run_id = r.run_id
)
SELECT scenario_id,
       ROUND(MAX(CASE WHEN rn = CAST(0.50 * n AS INT) THEN total_duration END), 2) AS p50,
       ROUND(MAX(CASE WHEN rn = CAST(0.80 * n AS INT) THEN total_duration END), 2) AS p80,
       ROUND(MAX(CASE WHEN rn = CAST(0.90 * n AS INT) THEN total_duration END), 2) AS p90,
       ROUND(MAX(CASE WHEN rn = CAST(0.95 * n AS INT) THEN total_duration END), 2) AS p95_var
FROM ranked
GROUP BY scenario_id
ORDER BY scenario_id;

-- name: q3_cvar_worst_5_percent
-- Conditional VaR (expected shortfall): average duration and cost of the worst 5% of runs (NTILE)
WITH tiles AS (
    SELECT sr.scenario_id, r.total_duration, r.total_cost,
           NTILE(20) OVER (PARTITION BY r.run_id ORDER BY r.total_duration) AS tile
    FROM simulation_results r JOIN simulation_runs sr ON sr.run_id = r.run_id
)
SELECT scenario_id,
       COUNT(*)                                AS n_worst_runs,
       ROUND(MIN(total_duration), 2)           AS var95_days,
       ROUND(AVG(total_duration), 2)           AS cvar95_days,
       ROUND(AVG(total_cost) / 100000.0, 2)    AS avg_cost_lakh_in_worst_5pct
FROM tiles
WHERE tile = 20
GROUP BY scenario_id
ORDER BY scenario_id;

-- name: q4_impact_of_risk_event_count
-- How the number of Poisson risk events changes the outcome (baseline scenario)
SELECT r.n_risk_events,
       COUNT(*)                                                 AS n_runs,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2)       AS pct_of_runs,
       ROUND(AVG(r.total_duration), 2)                          AS mean_duration_days,
       ROUND(1.0 - AVG(r.met_deadline), 4)                      AS p_late
FROM simulation_results r
JOIN simulation_runs sr ON sr.run_id = r.run_id
WHERE sr.scenario_id = 'S1'
GROUP BY r.n_risk_events
ORDER BY r.n_risk_events;

-- name: q5_task_criticality_ranking
-- Which tasks most often sit on the critical path (join + RANK window function)
SELECT sr.scenario_id, t.task_id, t.task_name,
       ROUND(ts.mean_duration, 2)          AS mean_duration_days,
       ROUND(ts.criticality_index_pct, 1)  AS criticality_pct,
       RANK() OVER (PARTITION BY sr.scenario_id ORDER BY ts.criticality_index_pct DESC,
                    ts.mean_duration DESC) AS crit_rank
FROM task_run_stats ts
JOIN tasks t            ON t.task_id = ts.task_id
JOIN simulation_runs sr ON sr.run_id = ts.run_id
WHERE sr.scenario_id = 'S1'
ORDER BY crit_rank;

-- name: q6_histogram_buckets
-- 5-day histogram of completion time with running cumulative probability (S-curve in SQL)
WITH b AS (
    SELECT sr.scenario_id, CAST(r.total_duration / 5 AS INT) * 5 AS bucket_start
    FROM simulation_results r JOIN simulation_runs sr ON sr.run_id = r.run_id
    WHERE sr.scenario_id = 'S1'
)
SELECT bucket_start, bucket_start + 5 AS bucket_end, COUNT(*) AS n_runs,
       ROUND(1.0 * SUM(COUNT(*)) OVER (ORDER BY bucket_start) / SUM(COUNT(*)) OVER (), 4)
           AS cumulative_prob
FROM b
GROUP BY bucket_start
ORDER BY bucket_start;

-- name: q7_scenario_vs_baseline
-- Change in key metrics relative to the baseline (self-join on scenario_summary)
SELECT cur_run.scenario_id,
       cur.metric,
       ROUND(base.value, 4)               AS baseline_value,
       ROUND(cur.value, 4)                AS scenario_value,
       ROUND(cur.value - base.value, 4)   AS difference
FROM scenario_summary cur
JOIN simulation_runs cur_run  ON cur_run.run_id = cur.run_id
JOIN simulation_runs base_run ON base_run.scenario_id = 'S1'
JOIN scenario_summary base    ON base.run_id = base_run.run_id
                             AND base.variable = cur.variable AND base.metric = cur.metric
WHERE cur_run.scenario_id <> 'S1'
  AND cur.metric IN ('mean', 'P95', 'P(late)', 'P(over_budget)')
ORDER BY cur_run.scenario_id, cur.variable, cur.metric;

-- name: q8_top_risk_drivers
-- Sensitivity: inputs that drive most of the schedule risk (join to task names)
SELECT s.input,
       COALESCE(t.task_name, e.event_name)      AS input_name,
       ROUND(s.spearman_duration, 3)            AS spearman_rho,
       ROUND(s.variance_share_duration_pct, 1)  AS variance_share_pct,
       ROUND(s.p95_reduction_days, 2)           AS p95_reduction_if_fixed_days
FROM sensitivity_results s
LEFT JOIN tasks t       ON t.task_id = s.input
LEFT JOIN risk_events e ON e.event_id = s.input
ORDER BY ABS(s.spearman_duration) DESC
LIMIT 8;

-- name: q9_late_runs_task_profile
-- In late runs vs on-time runs, how much longer was each task? (join task_samples with results)
SELECT ts.task_id,
       ROUND(AVG(CASE WHEN r.met_deadline = 0 THEN ts.duration END), 2) AS mean_when_late,
       ROUND(AVG(CASE WHEN r.met_deadline = 1 THEN ts.duration END), 2) AS mean_when_on_time,
       ROUND(AVG(CASE WHEN r.met_deadline = 0 THEN ts.duration END)
           - AVG(CASE WHEN r.met_deadline = 1 THEN ts.duration END), 2) AS difference_days
FROM task_samples ts
JOIN simulation_results r ON r.run_id = ts.run_id AND r.iteration = ts.iteration
JOIN simulation_runs sr   ON sr.run_id = ts.run_id
WHERE sr.scenario_id = 'S1'
GROUP BY ts.task_id
ORDER BY difference_days DESC;
