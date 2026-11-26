"""Unit tests:  python -m pytest -q"""
import numpy as np
import pandas as pd
import pytest

from src import data_cleaning, distributions as d, statistics_utils as su
from src.simulator import Scenario, build_scenarios, simulate, topological_order


@pytest.fixture(scope="module")
def data():
    return data_cleaning.run()


def test_cleaning_fixes_all_issues(data):
    tasks = data[0]
    assert len(tasks) == 12 and tasks.task_id.is_unique
    assert (tasks.optimistic <= tasks.most_likely).all() and (tasks.most_likely <= tasks.pessimistic).all()
    assert tasks.pessimistic.notna().all()
    assert set(tasks.distribution) <= {"triangular", "lognormal", "normal"}
    assert (tasks.pessimistic / tasks.most_likely).max() <= data_cleaning.OUTLIER_RATIO


def test_topological_order_respects_dependencies(data):
    tasks = data[0]
    order = topological_order(tasks)
    pos = {t: i for i, t in enumerate(order)}
    for r in tasks.itertuples():
        for p in filter(None, r.predecessors.split(";")):
            assert pos[p] < pos[r.task_id]


def test_cycle_is_detected():
    t = pd.DataFrame({"task_id": ["A", "B"], "predecessors": ["B", "A"]})
    with pytest.raises(ValueError):
        topological_order(t)


def test_reproducible_with_seed(data):
    sc = build_scenarios(*data)["S1"]
    a, b = simulate(sc, 10_000, 1), simulate(sc, 10_000, 1)
    assert np.array_equal(a.total_duration, b.total_duration)


def test_simple_series_matches_theory():
    """Two tasks in series with known triangular means; no risks."""
    tasks = pd.DataFrame({"task_id": ["A", "B"], "task_name": ["a", "b"], "optimistic": [1.0, 2.0],
                          "most_likely": [2.0, 4.0], "pessimistic": [3.0, 9.0],
                          "distribution": ["triangular"] * 2, "predecessors": ["", "A"],
                          "daily_cost_inr": [100, 100]})
    risks = pd.DataFrame(columns=["event_id", "poisson_rate", "delay_median_days", "delay_sigma"])
    sc = Scenario("X", "x", tasks, risks, 10, 1e6, 0, 0, {"A": 1, "B": 1}, {"A": 1, "B": 1}, {})
    r = simulate(sc, 200_000, 3)
    expected = (1 + 2 + 3) / 3 + (2 + 4 + 9) / 3
    assert abs(r.total_duration.mean() - expected) < 0.02
    assert r.critical["A"].all() and r.critical["B"].all()


def test_parallel_merge_takes_maximum():
    tasks = pd.DataFrame({"task_id": ["A", "B", "C"], "task_name": list("abc"),
                          "optimistic": [1.0, 1.0, 1.0], "most_likely": [2.0, 2.0, 1.0],
                          "pessimistic": [3.0, 3.0, 1.0], "distribution": ["triangular"] * 3,
                          "predecessors": ["", "", "A;B"], "daily_cost_inr": [1, 1, 1]})
    risks = pd.DataFrame(columns=["event_id", "poisson_rate", "delay_median_days", "delay_sigma"])
    one = {k: 1 for k in "ABC"}
    r = simulate(Scenario("X", "x", tasks, risks, 10, 1e6, 0, 0, one, one, {}), 50_000, 5)
    expected = np.maximum(r.task_samples["A"], r.task_samples["B"]) + 1
    assert np.allclose(r.total_duration, expected)
    assert r.total_duration.mean() > 3.0  # merge bias: E[max] > max of means


def test_compound_poisson_moments():
    rng = np.random.default_rng(0)
    c, s = d.sample_compound_poisson(rng, 1.5, 3, 0.5, 300_000)
    m, v = d.compound_poisson_moments(1.5, 3, 0.5)
    assert abs(c.mean() - 1.5) < 0.01 and abs(s.mean() - m) / m < 0.01 and abs(s.var() - v) / v < 0.03


def test_intervals():
    p, lo, hi = su.proportion_ci(50, 100)
    assert lo < 0.5 < hi
    x = np.random.default_rng(1).normal(10, 2, 10_000)
    m, lo, hi = su.mean_ci(x)
    assert lo < m < hi and hi - lo < 0.1
    v, cv = su.var_cvar(x, 0.95)
    assert cv > v
