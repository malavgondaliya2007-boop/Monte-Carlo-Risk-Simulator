# Project proposal: Monte Carlo Risk Simulator

Probability & Statistics project (Project 5), School of Engineering, JG University, BTech CSE.

## 1. Problem
A single-point forecast ("the project will take 62 days") hides risk. Project managers need to know
how likely a deadline or budget is to be missed and which inputs cause the miss.
Domain chosen: **project completion time and cost** for a 12-task software project with a task
dependency graph, an 85-day deadline and a 15 lakh INR budget.

## 2. Data
No external dataset is needed. The brief allows "task-duration estimates you define and justify".
Each task has optimistic / most-likely / pessimistic estimates, a distribution, predecessors and a daily
cost. Three risk events (scope change request, key team member unavailable, third-party API outage) are modelled as Poisson
arrivals with lognormal delays. Every value and its justification is in `docs/data_and_assumptions.md`.
The raw file contains deliberate quality problems, which are cleaned and logged
(`docs/data_quality_log.md`).

## 3. Questions and hypotheses (stated before the analysis)
* **Q1.** What are the mean, P50, P80, P95 of completion time and cost, and what is P(miss 85 days)?
* **Q2.** Is the planning figure (sum of most-likely values on the critical path) a safe estimate?
  *Hypothesis H1:* no, because the distribution is right-skewed and parallel paths merge, so the mean is
  above the plan and the probability of finishing by the plan is well below 50%.
* **Q3.** Does the simulation agree with a known analytical answer?
  *Hypothesis H2:* for a sum of independent normals the simulated mean, SD, percentiles and tail
  probability match the exact values, and the error shrinks like 1/sqrt(n).
* **Q4.** Do nominal 95% confidence intervals for the simulated mean cover the truth about 95% of the time?
* **Q5.** Which input drives the most risk? *Hypothesis H3:* the longest, most uncertain task (backend API)
  and the scope-change risk event dominate.

## 4. Planned methods
* Distributions: triangular, lognormal, normal for task durations; Poisson for risk-event counts.
* At least 10,000 runs (plan: 50,000 per scenario) with fixed seeds, fully vectorised in NumPy.
* Task DAG with Kahn's topological sort; critical path found per run.
* Statistics: t-interval for the mean, Wilson interval for probabilities, order-statistic interval for
  percentiles, VaR95 and CVaR95, law of large numbers plot.
* Theory vs experiment: sum of independent normals, log-log error slope against n, CI coverage, PERT vs
  Monte Carlo.
* Sensitivity (stretch goal): Spearman rank correlation, variance share, what-if with common random
  numbers, criticality index.
* Database: SQLite, 12 tables, ER diagram, 9 analytical SQL queries (joins, aggregation, window functions).
* Scenarios: Baseline, Mitigated (extra developer and scope freeze), Stress (estimates 10% optimistic,
  risk events twice as frequent).

## 5. Expected results
* Right-skewed completion time with mean above the median and well above the planning figure.
* A non-trivial probability of missing the deadline in the baseline (order of 10 to 20%).
* Error slope close to -0.5 and CI coverage close to 95%.
* The mitigation plan lowers P(late) but may raise cost; the stress scenario shows a high P(late).
* Backend API task and scope-change event ranked highest in the sensitivity analysis.

Actual outcomes are in `outputs/tables/key_results.json` and the notebook.
