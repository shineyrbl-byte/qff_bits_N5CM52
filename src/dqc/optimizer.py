"""Deterministic (seeded) optimisers over plans.  Every candidate is scored by the real
compiler + scheduler (evaluate), never by a proxy."""
from __future__ import annotations

import math
import time

import numpy as np

from .compiler import Plan
from .cost import evaluate, public
from .cutting import gamma
from .partition import slice_bounds, static_plan, windowed_plan


class Tracker:
    """Counts evaluations and records the best-so-far trajectory (for ablation plots)."""

    def __init__(self, circ, net, packing=True):
        self.circ, self.net, self.packing = circ, net, packing
        self.evals, self.best, self.best_plan, self.trace = 0, math.inf, None, []
        self.t0 = time.perf_counter()

    def __call__(self, plan):
        r = evaluate(self.circ, self.net, plan, packing=self.packing)
        self.evals += 1
        if self.best_plan is None:
            self.best_plan = plan          # start point even if every seed is infeasible
        if r["cost"] < self.best:
            self.best, self.best_plan = r["cost"], plan
        self.trace.append((self.evals, self.best, time.perf_counter() - self.t0))
        return r


def nonlocal_ops(circ, plan):
    out = []
    for o in circ.two_qubit_ops:
        s = plan.slice_of_layer(o.layer)
        a, b = o.qubits
        if plan.assign[s][a] != plan.assign[s][b]:
            out.append(o)
    return out


def random_move(plan, circ, net, rng):
    S, n, k = plan.n_slices, circ.n, net.k
    caps = [q.data_capacity for q in net.qpus]
    p = plan.copy()
    r = rng.random()
    if r < 0.15 and net.max_cuts > 0:
        # toggle a cut, favouring small-angle (cheap) non-local gates
        cuts = set(p.cuts)
        nl = nonlocal_ops(circ, p)
        if cuts and (rng.random() < 0.4 or not nl):
            cuts.discard(int(rng.choice(sorted(cuts))))
        elif nl and len(cuts) < net.max_cuts:
            w = np.array([1.0 / gamma(o.theta) ** 4 for o in nl])
            o = nl[int(rng.choice(len(nl), p=w / w.sum()))]
            cuts.add(o.idx)
        p.cuts = frozenset(cuts)
        return p
    if 0.15 <= r < 0.20 and S > 1 and net.max_cuts > 0 and net.wire_cuts_enabled:
        # toggle a wire cut on an existing migration
        migs = [(s_, q_) for s_ in range(1, S) for q_ in range(n) if p.assign[s_ - 1][q_] != p.assign[s_][q_]]
        wc = set(p.wire_cuts)
        if wc and (rng.random() < 0.5 or not migs):
            wc.discard(sorted(wc)[int(rng.integers(len(wc)))])
        elif migs and len(wc) + len(p.cuts) < net.max_cuts:
            wc.add(migs[int(rng.integers(len(migs)))])
        p.wire_cuts = frozenset(wc)
        return p
    if r < 0.25 and S > 1:
        s = int(rng.integers(0, S - 1))
        if rng.random() < 0.5:
            p.assign[s + 1] = p.assign[s]
        else:
            p.assign[s] = p.assign[s + 1]
        return p
    s1 = int(rng.integers(0, S))
    s2 = s1 if rng.random() < 0.5 else int(rng.integers(s1, S))
    q = int(rng.integers(0, n))
    if r < 0.65:
        dest = int(rng.integers(0, k))
        for s in range(s1, s2 + 1):
            cur = p.assign[s][q]
            if dest == cur:
                continue
            if np.sum(p.assign[s] == dest) >= caps[dest]:
                others = np.where(p.assign[s] == dest)[0]
                r2 = int(rng.choice(others))
                p.assign[s][r2] = cur
            p.assign[s][q] = dest
    else:
        q2 = int(rng.integers(0, n))
        for s in range(s1, s2 + 1):
            p.assign[s][q], p.assign[s][q2] = p.assign[s][q2], p.assign[s][q]
    return p


def anneal(track: Tracker, plan0: Plan, iters=400, seed=0, T0=None, Tend=0.02):
    rng = np.random.default_rng(seed)
    cur = plan0
    cur_r = track(cur)
    cur_c = cur_r["cost"]
    if T0 is None:
        T0 = max(0.05 * cur_c, 0.5) if math.isfinite(cur_c) else 1.0
    for it in range(iters):
        T = T0 * (Tend / T0) ** (it / max(iters - 1, 1))
        cand = random_move(cur, track.circ, track.net, rng)
        r = track(cand)
        c = r["cost"]
        if c <= cur_c or (math.isfinite(c) and rng.random() < math.exp(-(c - cur_c) / T)):
            cur, cur_c = cand, c
    return track.best_plan


def greedy_cuts(track: Tracker, plan: Plan):
    """Repeatedly cut the single non-local gate whose cutting lowers the cost the most."""
    best_r = track(plan)
    while len(plan.cuts) < track.net.max_cuts:
        cands = sorted(nonlocal_ops(track.circ, plan), key=lambda o: abs(o.theta))
        if not cands:
            break
        improved = None
        for o in cands[:12]:
            p = plan.copy(cuts=plan.cuts | {o.idx})
            r = track(p)
            if r["cost"] < best_r["cost"] - 1e-9:
                best_r, improved = r, p
        if improved is None:
            break
        plan = improved
    return plan


def baseline(circ, net):
    """Static Kernighan-Lin partition, one e-bit per non-local gate (no packing, no cuts,
    no migration)."""
    plan = static_plan(circ, net)
    r = evaluate(circ, net, plan, packing=False, choice="first", check=True)
    return plan, r


def seed_plans(circ, net, slice_options=(1, 2, 3, 4)):
    plans = [static_plan(circ, net)]
    for S in slice_options:
        if S > 1:
            for pen in (1.0, 2.0):
                plans.append(windowed_plan(circ, net, S, move_penalty=pen))
    if net.wire_cuts_enabled:
        # one boundary at every layer: lets a single (wire-cut) move happen exactly where needed
        for L in range(1, circ.n_layers):
            plans.append(windowed_plan(circ, net, 2, move_penalty=3.0, bounds=[0, L, circ.n_layers], lookahead=0.0))
    return plans


def optimise(circ, net, budget=600, seed=0, extra_seeds=(), slice_options=(1, 2, 3, 4), use_heuristics=True):
    """Full deterministic pipeline: heuristic seeds -> greedy cuts -> simulated annealing.

    extra_seeds: plans proposed from elsewhere (e.g. the GenAI loop) added to the seed pool."""
    track = Tracker(circ, net)
    pool = (seed_plans(circ, net, slice_options) if use_heuristics else []) + list(extra_seeds)
    scored = sorted(((track(p)["cost"], i, p) for i, p in enumerate(pool)), key=lambda x: x[:2])
    start = scored[0][2]
    start = greedy_cuts(track, start)
    remaining = max(budget - track.evals, 0)
    # anneal on the best seed's slice structure and on a finer 4-slice structure if different
    anneal(track, track.best_plan, iters=remaining, seed=seed)
    best = track.best_plan
    final = evaluate(circ, net, best, check=True)
    return best, final, track


def finer(plan: Plan, circ, S):
    """Re-express a plan on S equal slices (copying the assignment of the covering slice)."""
    b = slice_bounds(circ, S)
    rows = [plan.assign[plan.slice_of_layer(b[s])] for s in range(len(b) - 1)]
    return Plan(b, np.array(rows), plan.cuts, plan.source)
