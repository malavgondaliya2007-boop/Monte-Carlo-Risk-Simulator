# Monte Carlo Risk Simulator (Project 5)

Probability & Statistics course project, School of Engineering, JG University (BTech CSE).

This project uses Monte Carlo simulation to estimate how long a 12-task software project will take and how
much it will cost. It does not rely on a single forecast. It runs **50,000 simulated projects per
scenario** and reports the mean outcome, percentiles, the probability of a bad outcome, Value at Risk,
and which inputs drive the risk.

## Headline results (baseline, 50,000 runs, seed 1001)
| Metric | Value |
|---|---|
| Mean completion time | 76.44 days (95% CI 76.36 to 76.52) |
| P50 / P80 / P95 | 75.7 / 83.6 / 92.2 days |
| P(miss 85-day deadline) | 16.2% (95% CI 15.9% to 16.6%) |
| Mean cost | 13.78 lakh INR |
| P(over 15 lakh budget) | 18.3% |
| Schedule VaR95 / CVaR95 | 7.2 / 12.4 days beyond deadline |
| Biggest risk driver | Backend API task (32% of variance), then scope changes (22%) |

Theory vs experiment: for a sum of 9 independent normals, the simulated mean differs from the exact value by
0.006 days. The error falls with a log-log slope of **-0.509** (theory: -0.5, i.e. \(1/\sqrt{n}\)). Also,
**94.75%** of 2,000 nominal 95% confidence intervals contain the true mean.

## Statistics applied
* Probability distributions: **normal, triangular, lognormal, Poisson** (compound Poisson risk events)
* **Law of large numbers** (running-mean plot)
* **Confidence intervals**: t-interval for the simulated mean, Wilson interval for probabilities,
  order-statistic interval for percentiles, coverage check
* **Percentiles, Value at Risk (VaR95) and Conditional VaR**
* Theory vs experiment: sum of independent normals, \(1/\sqrt{n}\) convergence, PERT vs Monte Carlo
* Sensitivity (stretch goal): Spearman rank correlation (tornado), variance share, what-if with common
  random numbers, criticality index

## DBMS and DSA
* SQLite database `data/processed/monte_carlo.db`: 12 tables (`sql/schema.sql`, ER diagram in
  `docs/er_diagram.png`). Scenario parameters and all simulation outputs are stored.
* 9 analytical queries in `sql/analysis_queries.sql`, using aggregations, joins, a self-join, and window
  functions (`ROW_NUMBER`, `NTILE`, `RANK`, running `SUM OVER`). Results are in `outputs/sql_results/`.
* Task dependency **DAG** with **Kahn's topological sort** (queue) and cycle detection.
* **Vectorised NumPy arrays**: all 50,000 runs are processed at once (about 0.05 s per scenario).
  Critical paths are back-tracked for every run without a Python loop.

## Repository layout
```
data/raw/            raw inputs (task estimates with deliberate data-quality issues, risks, scenarios)
data/processed/      cleaned CSVs, data-quality log, SQLite database
sql/                 schema.sql (CREATE TABLE), analysis_queries.sql (9 queries)
src/                 Python package
  config.py            paths, fixed random seeds, simulation sizes
  data_cleaning.py     rule-based cleaning + data-quality log
  distributions.py     triangular / lognormal / normal / compound-Poisson samplers and exact moments
  simulator.py         DAG, topological sort, vectorised Monte Carlo engine, critical path
  statistics_utils.py  CIs, percentiles, VaR, CVaR
  theory_validation.py theory-vs-experiment studies
  sensitivity.py       tornado, what-if, criticality
  database.py          SQLite load/save
  run_queries.py       runs sql/analysis_queries.sql
  plots.py             14 figures
  main.py              full pipeline
notebooks/           monte_carlo_analysis.ipynb (executed, with all outputs)
outputs/figures/     PNG figures
outputs/tables/      CSV result tables + key_results.json
outputs/sql_results/ query results (CSV + README.md)
docs/                proposal.md, data_and_assumptions.md, data_quality_log.md, er_diagram.(md|png|mmd),
                     ai_disclosure_and_references.md
tests/               pytest unit tests
reports/             final report and slides go here (see reports/README.md)
```

## How to run
Requires Python 3.10 or newer.
```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

python -m src.main                 # full pipeline (about 30 s): cleaning, simulation, DB, theory, sensitivity, figures
python -m src.run_queries          # print the SQL query results
python -m pytest -q                # unit tests
jupyter notebook notebooks/monte_carlo_analysis.ipynb   # walk-through with explanations
```
All random seeds are fixed in `src/config.py`, so every run gives identical numbers. To change the
number of simulations, edit `N_SIMULATIONS` (the brief requires at least 10,000).

## Data
No external dataset is needed. Following the brief's option of "task-duration estimates you define and
justify", every estimate and its justification is documented in `docs/data_and_assumptions.md`. The
raw file contains realistic problems (a duplicate row, mixed units, swapped values, a typo outlier, a
missing value, and a number stored as text). These are fixed by rules in `src/data_cleaning.py` and listed
in `docs/data_quality_log.md`.

## Handbook checklist (Part B)
| Deliverable | Where |
|---|---|
| Proposal | `docs/proposal.md` |
| Code repository (folders, README, requirements, fixed seeds) | this repository |
| Database: ER diagram, CREATE TABLE, 5+ analytical queries | `docs/er_diagram.png`, `sql/schema.sql`, `sql/analysis_queries.sql` (9 queries) |
| Data-quality log | `docs/data_quality_log.md`, `data/processed/data_quality_log.csv` |
| Statistical analysis (descriptives, plots, CIs, tests) | `notebooks/monte_carlo_analysis.ipynb`, `outputs/` |
| Theory-vs-experiment section | notebook section 6, `outputs/tables/theory_*.csv`, figures 06 to 09 |
| Final report and presentation | `reports/` |
| AI-tool disclosure and references | `docs/ai_disclosure_and_references.md` |
