# Data-quality log

Generated automatically by `src/data_cleaning.py`. Source file: `data/raw/task_estimates_raw.csv`.

Rows in raw file: 13. Rows after cleaning: 12. Issues fixed: 8.

| # | Task | Column | Issue | Action | Before | After |
|---|------|--------|-------|--------|--------|-------|
| 1 | T07 | (row) | Exact duplicate row | Dropped the second copy | 2 rows | 1 row |
| 2 | T01 | task_name | Leading/trailing whitespace | Stripped | '  Requirements Gathering ' | 'Requirements Gathering' |
| 3 | T12 | distribution | Inconsistent case | Lower-cased | TRIANGULAR | triangular |
| 4 | T11 | daily_cost_inr | Number stored as text with comma | Removed separator, cast to int | 7,000 | 7000 |
| 5 | T06 | unit | Estimate in weeks, others in days | Multiplied by 5 working days/week | (np.float64(0.6), np.float64(0.8), np.float64(1.6)) | (np.float64(3.0), np.float64(4.0), np.float64(8.0)) |
| 6 | T09 | optimistic/most_likely | Order violated (optimistic > most likely) | Sorted the three values | (np.float64(8.0), np.float64(5.0), np.float64(15.0)) | (np.float64(5.0), np.float64(8.0), np.float64(15.0)) |
| 7 | T03 | pessimistic | Outlier: pessimistic/most-likely = 18.0 (> 4.0) | Treated as extra-digit typo, divided by 10 | 90.0 | 9.0 |
| 8 | T11 | pessimistic | Missing value | Imputed most_likely x median(pessimistic/most_likely) = x1.75 | NaN | 5.2 |

Validation checks that passed after cleaning: every task has optimistic <= most likely <= pessimistic, all durations are in working days, all costs are integers, every predecessor exists, and the task graph has no cycles (checked by the topological sort in `src/simulator.py`).