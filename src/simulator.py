"""Vectorised Monte Carlo project-schedule simulator.

DSA used
* Directed acyclic graph of task dependencies (adjacency list, dict of lists)
* Kahn's algorithm (queue) for topological ordering + cycle detection
* NumPy vectorised arrays: all N simulations are processed at once for every task
  (no Python loop over simulations), giving roughly 100x speed-up over a naive loop
* Vectorised back-tracking of the critical path for each simulation
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .distributions import sample_compound_poisson, sample_task


def topological_order(tasks: pd.DataFrame) -> list[str]:
    preds = {r.task_id: [p for p in r.predecessors.split(";") if p] for r in tasks.itertuples()}
    succs: dict[str, list[str]] = {t: [] for t in preds}
    indeg = {t: len(p) for t, p in preds.items()}
    for t, ps in preds.items():
        for p in ps:
            succs[p].append(t)
    queue = deque(sorted(t for t, d in indeg.items() if d == 0))
    order: list[str] = []
    while queue:
        t = queue.popleft()
        order.append(t)
        for s in sorted(succs[t]):
            indeg[s] -= 1
            if indeg[s] == 0:
                queue.append(s)
    if len(order) != len(preds):
        raise ValueError("Task graph contains a cycle")
    return order


@dataclass
class Scenario:
    scenario_id: str
    name: str
    tasks: pd.DataFrame
    risks: pd.DataFrame
    deadline_days: float
    budget_inr: float
    overhead_cost_per_day_inr: float
    fixed_cost_inr: float
    duration_mult: dict = field(default_factory=dict)
    cost_mult: dict = field(default_factory=dict)
    rate_mult: dict = field(default_factory=dict)


def build_scenarios(tasks, risks, scenarios_df, adjustments_df) -> dict[str, Scenario]:
    out = {}
    for s in scenarios_df.itertuples():
        dm = {t: 1.0 for t in tasks.task_id}
        cm = {t: 1.0 for t in tasks.task_id}
        rm = {r: 1.0 for r in risks.event_id}
        for a in adjustments_df[adjustments_df.scenario_id == s.scenario_id].itertuples():
            if a.target_type == "task":
                targets = list(tasks.task_id) if a.target_id == "ALL" else [a.target_id]
                tgt = dm if a.parameter == "duration" else cm
            else:
                targets = list(risks.event_id) if a.target_id == "ALL" else [a.target_id]
                tgt = rm
            for t in targets:
                tgt[t] *= a.multiplier
        out[s.scenario_id] = Scenario(s.scenario_id, s.scenario_name, tasks, risks, s.deadline_days,
                                      s.budget_inr, s.overhead_cost_per_day_inr, s.fixed_cost_inr,
                                      dm, cm, rm)
    return out


@dataclass
class SimulationResult:
    scenario: Scenario
    n: int
    seed: int
    order: list[str]
    task_samples: dict[str, np.ndarray]      # sampled duration of each task
    risk_counts: dict[str, np.ndarray]       # Poisson count of each risk event
    risk_delays: dict[str, np.ndarray]       # total delay of each risk event
    finish: dict[str, np.ndarray]            # finish time of each task
    critical: dict[str, np.ndarray]          # bool: task on critical path in that run
    total_duration: np.ndarray
    total_cost: np.ndarray

    def frame(self) -> pd.DataFrame:
        df = pd.DataFrame({"iteration": np.arange(1, self.n + 1),
                           "total_duration": self.total_duration,
                           "total_cost": self.total_cost,
                           "n_risk_events": sum(self.risk_counts.values()),
                           "risk_delay": sum(self.risk_delays.values())})
        df["met_deadline"] = (df.total_duration <= self.scenario.deadline_days).astype(int)
        df["within_budget"] = (df.total_cost <= self.scenario.budget_inr).astype(int)
        return df

    def inputs_frame(self) -> pd.DataFrame:
        d = {t: v for t, v in self.task_samples.items()}
        d.update({r: v for r, v in self.risk_delays.items()})
        return pd.DataFrame(d)


def simulate(sc: Scenario, n: int, seed: int, fixed: dict[str, float] | None = None) -> SimulationResult:
    """Run n simulations. `fixed` overrides an input with a constant (used for sensitivity);
    random numbers are still drawn so all runs with the same seed share common random numbers."""
    rng = np.random.default_rng(seed)
    fixed = fixed or {}
    tasks = sc.tasks.set_index("task_id")
    order = topological_order(sc.tasks)
    preds = {t: [p for p in tasks.at[t, "predecessors"].split(";") if p] for t in order}

    samples: dict[str, np.ndarray] = {}
    for t in tasks.index:  # fixed draw order -> reproducible
        r = tasks.loc[t]
        x = sample_task(rng, r.distribution, r.optimistic, r.most_likely, r.pessimistic, n)
        x = x * sc.duration_mult[t]
        samples[t] = np.full(n, fixed[t]) if t in fixed else x

    counts, delays = {}, {}
    for r in sc.risks.itertuples():
        c, d = sample_compound_poisson(rng, r.poisson_rate * sc.rate_mult[r.event_id],
                                       r.delay_median_days, r.delay_sigma, n)
        counts[r.event_id] = c
        delays[r.event_id] = np.full(n, fixed[r.event_id]) if r.event_id in fixed else d

    # Forward pass (earliest finish) - vectorised over all simulations
    idx = {t: i for i, t in enumerate(order)}
    finish: dict[str, np.ndarray] = {}
    chosen_pred = np.full((len(order), n), -1, dtype=np.int16)
    for t in order:
        ps = preds[t]
        if ps:
            stack = np.vstack([finish[p] for p in ps])
            arg = stack.argmax(axis=0)
            start = stack[arg, np.arange(n)]
            chosen_pred[idx[t]] = np.array([idx[p] for p in ps], dtype=np.int16)[arg]
        else:
            start = np.zeros(n)
        finish[t] = start + samples[t]

    sinks = [t for t in order if not any(t in preds[s] for s in order)]
    sink_stack = np.vstack([finish[s] for s in sinks])
    sink_arg = sink_stack.argmax(axis=0)
    schedule_end = sink_stack[sink_arg, np.arange(n)]
    total_risk_delay = sum(delays.values())
    total_duration = schedule_end + total_risk_delay

    # Backtrack the critical path for every simulation at once
    crit = np.zeros((len(order), n), dtype=bool)
    cur = np.array([idx[s] for s in sinks], dtype=np.int16)[sink_arg]
    alive = np.ones(n, dtype=bool)
    cols = np.arange(n)
    for _ in range(len(order)):
        crit[cur[alive], cols[alive]] = True
        nxt = chosen_pred[cur, cols]
        alive &= nxt >= 0
        if not alive.any():
            break
        cur = np.where(alive, nxt, cur)

    task_cost = sum(samples[t] * tasks.at[t, "daily_cost_inr"] * sc.cost_mult[t] for t in tasks.index)
    total_cost = sc.fixed_cost_inr + task_cost + total_risk_delay * sc.overhead_cost_per_day_inr

    return SimulationResult(sc, n, seed, order, samples, counts, delays, finish,
                            {t: crit[idx[t]] for t in order}, total_duration, total_cost)
