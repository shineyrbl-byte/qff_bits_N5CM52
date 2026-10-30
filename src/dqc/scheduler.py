"""Resource-aware event-driven scheduler and communication manager.

Rules enforced:
* an op starts only after its explicit dependencies (messages -> corrections) and the
  previous op on every qubit it touches (program order per physical qubit/token);
* an e-bit occupies a free communication qubit at *both* endpoints from the start of its
  generation until the token is released (reset / swap-out); comm qubits are granted
  first-come-first-served in program order per QPU (this makes the schedule deadlock-free
  given the compiler's comm reservations);
* each link generates one e-bit at a time, taking 1/rate;
* a conditional correction waits for the classical message (latency) carrying its bit.

E-bits have no data dependencies, so they are generated as early as resources allow:
entanglement is pre-distributed while the QPUs compute, hiding generation latency.
"""
from __future__ import annotations

import heapq
from dataclasses import dataclass

from .compiler import InfeasiblePlan, Program
from .network import Network


@dataclass
class Schedule:
    start: list
    end: list
    comm_index: dict          # token -> comm qubit index on its QPU
    makespan: float
    peak_comm: dict           # qpu -> peak occupied comm qubits
    peak_data: dict           # qpu -> peak logical qubits held in data slots
    order: list               # op ids sorted by start time

    def timeline(self, prog: Program, limit=None):
        rows = []
        for i in self.order[:limit]:
            o = prog.ops[i]
            rows.append({"op": i, "kind": o.kind, "gate": o.gate, "qpus": list(o.qpus), "start": round(self.start[i], 4),
                         "end": round(self.end[i], 4), "tag": o.tag})
        return rows


def schedule(prog: Program, net: Network) -> Schedule:
    ops = prog.ops
    n = len(ops)
    preds = [set(o.deps) for o in ops]
    last = {}
    for o in ops:
        keys = list(o.refs)
        for t in o.tokens:
            keys.append(("t", t))
        for k in keys:
            if k in last:
                preds[o.id].add(last[k])
            last[k] = o.id
    succs = [[] for _ in range(n)]
    indeg = [0] * n
    for i, ps in enumerate(preds):
        for p in ps:
            succs[p].append(i)
        indeg[i] = len(ps)

    ebit_ops = [o.id for o in ops if o.kind == "ebit"]
    queue = {p: [] for p in range(net.k)}          # FIFO comm requests per QPU
    for i in ebit_ops:
        for p in ops[i].link:
            queue[p].append(i)
    qhead = {p: 0 for p in range(net.k)}
    free_comm = {p: list(range(net.qpus[p].comm_capacity)) for p in range(net.k)}
    link_free = {}
    comm_index = {}
    start, end = [None] * n, [None] * n
    ready_time = [0.0] * n
    ready = [i for i in range(n) if indeg[i] == 0 and ops[i].kind != "ebit"]
    pending_ebits = set(i for i in ebit_ops if indeg[i] == 0)
    events = []   # (time, op)
    t = 0.0
    done = 0
    occ = {p: 0 for p in range(net.k)}
    peak_comm = {p: 0 for p in range(net.k)}

    def start_op(i, now):
        start[i] = now
        end[i] = now + ops[i].duration
        heapq.heappush(events, (end[i], i))

    while done < n:
        # start every ready non-ebit op
        for i in ready:
            start_op(i, max(t, ready_time[i]))
        ready = []
        # grant e-bit generation in FIFO order per QPU
        progress = True
        while progress:
            progress = False
            for i in sorted(pending_ebits):
                a, b = ops[i].link
                if queue[a][qhead[a]] != i or queue[b][qhead[b]] != i:
                    continue
                if not free_comm[a] or not free_comm[b]:
                    continue
                lk = (min(a, b), max(a, b))
                begin = max(t, link_free.get(lk, 0.0), ready_time[i])
                if begin > t:
                    # link busy: wake up when it frees
                    heapq.heappush(events, (begin, -1))
                    continue
                ta, tb = ops[i].tokens
                comm_index[ta] = free_comm[a].pop(0)
                comm_index[tb] = free_comm[b].pop(0)
                for p in (a, b):
                    occ[p] += 1
                    peak_comm[p] = max(peak_comm[p], occ[p])
                    qhead[p] += 1
                link_free[lk] = t + ops[i].duration
                pending_ebits.discard(i)
                start_op(i, t)
                progress = True
        if not events:
            raise InfeasiblePlan("scheduler deadlock (communication capacity)")
        t, i = heapq.heappop(events)
        batch = [i]
        while events and events[0][0] <= t + 1e-12:
            batch.append(heapq.heappop(events)[1])
        for i in batch:
            if i < 0:
                continue
            done += 1
            for tok in ops[i].releases:
                p = prog.token_qpu[tok]
                free_comm[p].append(comm_index[tok])
                free_comm[p].sort()
                occ[p] -= 1
            for s in succs[i]:
                indeg[s] -= 1
                ready_time[s] = max(ready_time[s], end[i])
                if indeg[s] == 0:
                    if ops[s].kind == "ebit":
                        pending_ebits.add(s)
                    else:
                        ready.append(s)
    makespan = max(end) if n else 0.0
    order = sorted(range(n), key=lambda i: (start[i], i))
    peak_data = _peak_data(prog, net)
    return Schedule(start, end, comm_index, makespan, peak_comm, peak_data, order)


def _peak_data(prog: Program, net: Network):
    """Peak number of occupied data slots per QPU (slots are only re-used after reset)."""
    used = {p: set() for p in range(net.k)}
    occupied = {p: set() for p in range(net.k)}
    peak = {p: 0 for p in range(net.k)}
    for q, (p, s) in prog.initial_slot.items():
        occupied[p].add(s)
    for p in range(net.k):
        peak[p] = len(occupied[p])
    for o in prog.ops:
        if o.kind == "swap":
            _, p, s = o.refs[1]
            occupied[p].add(s)
            peak[p] = max(peak[p], len(occupied[p]))
        elif o.kind == "reset" and o.refs and o.refs[0][0] == "d":
            _, p, s = o.refs[0]
            occupied[p].discard(s)
    return peak
