"""Cost model C = w1 N_ebit + w2 O_sampling + w3 T_makespan + w4 N_messages, and an
independent validator of every hard constraint (used for all optimisers *and* every
GenAI proposal)."""
from __future__ import annotations

import time
from collections import defaultdict

import numpy as np

from .compiler import Compiler, InfeasiblePlan, Plan
from .cutting import sampling_overhead
from .network import Network
from .scheduler import schedule

EPS = 1e-9


def validate(prog, sched, net: Network):
    """Return a list of hard-constraint violations found by re-checking the timeline."""
    v = []
    ops, S, E = prog.ops, sched.start, sched.end
    # (1) data capacity
    for p, peak in sched.peak_data.items():
        if peak > net.qpus[p].data_capacity:
            v.append(f"QPU {p}: {peak} data qubits > capacity {net.qpus[p].data_capacity}")
    # (2) comm capacity: token lifetime = [ebit start, release end]
    life = {}
    for o in ops:
        for t in o.tokens:
            life[t] = [S[o.id], None]
        for t in o.releases:
            life[t][1] = E[o.id]
    for t, (a, b) in life.items():
        if b is None:
            v.append(f"token {t} never released")
    per_qpu = defaultdict(list)
    for t, (a, b) in life.items():
        per_qpu[prog.token_qpu[t]].append((a, b, sched.comm_index[t]))
    for p, iv in per_qpu.items():
        ev = sorted([(a, 1) for a, b, _ in iv] + [(b - EPS, -1) for a, b, _ in iv], key=lambda x: (x[0], x[1]))
        cur = peak = 0
        for _, d in ev:
            cur += d
            peak = max(peak, cur)
        if peak > net.qpus[p].comm_capacity:
            v.append(f"QPU {p}: {peak} comm qubits in use > capacity {net.qpus[p].comm_capacity}")
        by_idx = defaultdict(list)
        for a, b, c in iv:
            by_idx[c].append((a, b))
        for c, lst in by_idx.items():
            lst.sort()
            for (a1, b1), (a2, b2) in zip(lst, lst[1:]):
                if a2 < b1 - EPS:
                    v.append(f"QPU {p}: comm qubit {c} double-booked")
    # (3) e-bit exists before use
    born = {}
    for o in ops:
        for t in o.tokens:
            born[t] = E[o.id]
    for o in ops:
        for r in o.refs:
            if r[0] == "t" and S[o.id] < born[r[1]] - EPS:
                v.append(f"op {o.id} uses e-bit {r[1]} before it exists")
    # (4) conditionals after message arrival, messages after measurement
    meas_end = {o.clbit: E[o.id] for o in ops if o.kind == "meas"}
    msg_of = {}
    for o in ops:
        if o.kind == "msg":
            for d in o.deps:
                msg_of[ops[d].clbit] = o.id
            if any(S[o.id] < E[d] - EPS for d in o.deps):
                v.append(f"message {o.id} sent before measurement finished")
    for o in ops:
        if o.kind == "cond":
            m = msg_of.get(o.clbit)
            if m is None or S[o.id] < E[m] - EPS:
                v.append(f"correction {o.id} runs before its message arrives")
    # (5) no qubit runs two ops at once
    busy = defaultdict(list)
    for o in ops:
        for r in o.refs:
            key = r if r[0] == "d" else ("c", prog.token_qpu[r[1]], sched.comm_index[r[1]])
            busy[key].append((S[o.id], E[o.id]))
    for k, lst in busy.items():
        lst.sort()
        for (a1, b1), (a2, b2) in zip(lst, lst[1:]):
            if a2 < b1 - EPS:
                v.append(f"qubit {k} overlapping operations")
                break
    return v


def evaluate(circ, net: Network, plan: Plan, packing=True, choice="lookahead", check=False):
    """Compile + schedule a plan and return its cost breakdown (or infeasibility reason)."""
    t0 = time.perf_counter()
    try:
        if len(plan.cuts) + len(plan.wire_cuts) > net.max_cuts:
            raise InfeasiblePlan(f"{len(plan.cuts) + len(plan.wire_cuts)} cuts > max_cuts {net.max_cuts}")
        prog = Compiler(circ, net, packing=packing, control_choice=choice).compile(plan)
        if prog.stats["n_cuts"] > net.max_cuts:
            raise InfeasiblePlan(f"{prog.stats['n_cuts']} cuts (incl. forced wire cuts) > max_cuts {net.max_cuts}")
        sched = schedule(prog, net)
    except InfeasiblePlan as e:
        return {"feasible": False, "reason": str(e), "cost": float("inf")}
    w = net.weights
    st = prog.stats
    o_s = sampling_overhead(st["cut_thetas"])
    cost = w.ebit * st["ebits"] + w.sampling * o_s + w.makespan * sched.makespan + w.messages * st["messages"]
    nest = None
    if net.noise:
        from .noise import NoiseModel, estimate
        nest = estimate(prog, sched, NoiseModel.from_net(net))
        cost += w.noise * (-np.log(nest["F_est_avg"]))
    res = {"feasible": True, "cost": cost, "ebits": st["ebits"], "sampling_overhead": o_s,
           "makespan": sched.makespan, "messages": st["messages"], "n_cuts": st["n_cuts"],
           "state_teleports": st["n_state_teleports"], "wire_cuts": st["n_wire_cuts"], "gate_teleports": st["n_gate_teleports"],
           "ebits_per_2q_gate": st["ebits_per_2q_gate"], "peak_comm": sched.peak_comm,
           "peak_data": sched.peak_data, "F_est": nest["F_est"] if nest else None, "F_est_avg": nest["F_est_avg"] if nest else None, "eval_ms": 1e3 * (time.perf_counter() - t0),
           "_prog": prog, "_sched": sched}
    if check:
        viol = validate(prog, sched, net)
        res["violations"] = viol
        res["feasible"] = not viol
    return res


def public(res):
    return {k: v for k, v in res.items() if not k.startswith("_")}
