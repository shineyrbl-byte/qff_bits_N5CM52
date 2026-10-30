"""Qubit reuse (brief section 3.3): measure-and-reset logical qubits that have finished so a
later-starting logical qubit can take over the same physical qubit.

Lifetime of logical qubit q: [first two-qubit gate layer, last two-qubit gate layer].
Single-qubit gates before the first two-qubit gate can be delayed, and those after the last
one applied immediately, so they never extend a lifetime.  Two qubits may share a physical
qubit when one's lifetime ends strictly before the other's starts.  Interval colouring is
optimal for this condition (wires = maximum number of overlapping lifetimes).

Correctness argument: the reuse edges (last op of a) -> (first op of b) never close a cycle
with the circuit's own dependencies, because b's delayed prefix has no predecessors other
than b, a's suffix has no successors other than a's measurement, and every path between
two-qubit gates goes to strictly later layers.  The transformed circuit is checked
empirically by comparing output distributions on Aer.
"""
from __future__ import annotations

import heapq

import numpy as np
from qiskit import ClassicalRegister, QuantumCircuit, QuantumRegister


def lifetimes(circ):
    first, last = {}, {}
    for o in circ.two_qubit_ops:
        for q in o.qubits:
            first[q] = min(first.get(q, o.layer), o.layer)
            last[q] = max(last.get(q, o.layer), o.layer)
    out = {}
    for q in range(circ.n):
        if q in first:
            out[q] = (first[q], last[q])
        else:
            ls = [o.layer for o in circ.ops if q in o.qubits] or [0]
            out[q] = (min(ls), min(ls))
    return out


def assign_wires(circ):
    """Greedy interval colouring by start time; returns {logical q: wire} and wire count."""
    life = lifetimes(circ)
    order = sorted(range(circ.n), key=lambda q: (life[q][0], life[q][1], q))
    free, busy, wire_of, n_w = [], [], {}, 0       # busy: heap of (end, wire)
    prev_on_wire = {}
    for q in order:
        s, e = life[q]
        while busy and busy[0][0] < s:
            _, w = heapq.heappop(busy)
            heapq.heappush(free, w)
        if free:
            w = heapq.heappop(free)
        else:
            w, n_w = n_w, n_w + 1
        wire_of[q] = w
        prev_on_wire.setdefault(w, []).append(q)
        heapq.heappush(busy, (e, w))
    return wire_of, n_w, prev_on_wire


def reuse_circuit(circ):
    """Transformed circuit with measure + reset reuse. Classical bit q = logical qubit q."""
    wire_of, n_w, chains = assign_wires(circ)
    ops = circ.ops
    n_ops = len(ops)
    preds = [set() for _ in range(n_ops)]
    last_on_q = {}
    for o in sorted(ops, key=lambda o: o.idx):
        for q in o.qubits:
            if q in last_on_q:
                preds[o.idx].add(last_on_q[q])
            last_on_q[q] = o.idx
    first_on_q = {}
    for o in sorted(ops, key=lambda o: o.idx):
        for q in o.qubits:
            first_on_q.setdefault(q, o.idx)
    # reuse edges: previous occupant fully finished (incl. measurement) before next starts
    for w, qs in chains.items():
        for a, b in zip(qs, qs[1:]):
            if b in first_on_q and a in last_on_q:
                preds[first_on_q[b]].add(("end", a))
    qr = QuantumRegister(n_w, "phys")
    cr = ClassicalRegister(circ.n, "c")
    qc = QuantumCircuit(qr, cr)
    done, ended = set(), set()
    remaining = {q: sum(1 for o in ops if q in o.qubits) for q in range(circ.n)}
    ready = [o.idx for o in ops if not preds[o.idx]]
    heapq.heapify(ready)
    emitted = 0

    def finish(q):
        qc.measure(qr[wire_of[q]], cr[q])
        qc.reset(qr[wire_of[q]])
        ended.add(q)

    waiting = {i for i in range(n_ops) if preds[i]}
    while ready:
        i = heapq.heappop(ready)
        o = ops[i]
        qc.append(o.gate if o.gate is not None else _cp(o.theta), [qr[wire_of[q]] for q in o.qubits])
        done.add(i)
        emitted += 1
        for q in o.qubits:
            remaining[q] -= 1
            if remaining[q] == 0:
                finish(q)
        for j in list(waiting):
            if all((p in done) if not isinstance(p, tuple) else (p[1] in ended) for p in preds[j]):
                waiting.discard(j)
                heapq.heappush(ready, j)
    if emitted != n_ops:
        raise RuntimeError("reuse schedule deadlocked (should be impossible)")
    for q in range(circ.n):
        if q not in ended:
            finish(q)
    return qc, {"logical_qubits": circ.n, "physical_qubits": n_w, "wire_of": wire_of}


def _cp(theta):
    from qiskit.circuit.library import CPhaseGate
    return CPhaseGate(theta)


def exact_distribution(qc_reuse, n_logical):
    """Exact output distribution of a reuse circuit: every 'measure q -> c; reset q' is replaced
    by a SWAP of q into a fresh record qubit (physically equivalent, since q is not used again
    before the reset), then the record qubits' distribution is computed by statevector."""
    from qiskit.quantum_info import Statevector
    nw = qc_reuse.num_qubits
    big = QuantumCircuit(nw + n_logical)
    pending = {}
    for ci in qc_reuse.data:
        name = ci.operation.name
        qs = [qc_reuse.find_bit(q).index for q in ci.qubits]
        if name == "measure":
            pending[qs[0]] = qc_reuse.find_bit(ci.clbits[0]).index
        elif name == "reset":
            q = qs[0]
            big.swap(q, nw + pending.pop(q))
        else:
            big.append(ci.operation, qs)
    for q, c in pending.items():
        big.swap(q, nw + c)
    return Statevector(big).probabilities(list(range(nw, nw + n_logical)))
