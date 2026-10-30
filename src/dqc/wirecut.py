"""Wire cutting (implemented from scratch): move a logical qubit from QPU A to QPU B at a given
layer WITHOUT an e-bit, by the identity

    rho = 1/2 [ Tr(rho) (|0><0| + |1><1|) + sum_{P in X,Y,Z} Tr(P rho) (|P+><P+| - |P-><P-|) ]

i.e. 8 terms (coef, measurement basis on A, state prepared on B):
    (+1/2, -, |0>)  (+1/2, -, |1>)
    (+1/2, X, |+>)  (-1/2, X, |->)  (+1/2, Y, |+i>) (-1/2, Y, |-i>)  (+1/2, Z, |0>) (-1/2, Z, |1>)
A measured term multiplies the estimator by (-1)^m.  gamma = 4, so sampling overhead gamma^2 = 16.
QPU A runs 4 fragment variants (no / X / Y / Z measurement), QPU B runs 6 (one per prepared
state); fragments share runs across terms, so 10 independent circuits replace the quantum link.
"""
from __future__ import annotations

import itertools

import numpy as np
from qiskit import ClassicalRegister, QuantumCircuit, QuantumRegister
from qiskit.circuit.library import CPhaseGate
from qiskit.quantum_info import Statevector

TERMS = [(0.5, None, "0"), (0.5, None, "1"),
         (0.5, "X", "+"), (-0.5, "X", "-"), (0.5, "Y", "+i"), (-0.5, "Y", "-i"),
         (0.5, "Z", "0"), (-0.5, "Z", "1")]
GAMMA = sum(abs(c) for c, _, _ in TERMS)


def _prep(qc, q, s):
    if s == "1":
        qc.x(q)
    elif s == "+":
        qc.h(q)
    elif s == "-":
        qc.x(q); qc.h(q)
    elif s == "+i":
        qc.h(q); qc.s(q)
    elif s == "-i":
        qc.x(q); qc.h(q); qc.s(q)


def _rotate_to_z(qc, q, basis):
    if basis == "X":
        qc.h(q)
    elif basis == "Y":
        qc.sdg(q); qc.h(q)


def split(circ, q, layer, group_a, group_b):
    """Check the cut is valid and return the op lists of the two fragments."""
    A, B = set(group_a) | {q}, set(group_b)
    frag_a, frag_b = [], []
    for o in sorted(circ.ops, key=lambda o: (o.layer, o.idx)):
        qs = set(o.qubits)
        if q in qs:
            (frag_a if o.layer < layer else frag_b).append(o)
            other = qs - {q}
            side = A if o.layer < layer else (B | {q})
            if not other <= side:
                raise ValueError(f"op {o.idx} on q{q} crosses the cut")
        elif qs <= A - {q}:
            frag_a.append(o)
        elif qs <= B:
            frag_b.append(o)
        else:
            raise ValueError(f"op {o.idx} spans both QPUs: only the wire of q{q} may cross")
    return frag_a, frag_b


def _fragment_a(circ, frag_a, q, group_a, basis):
    qubits = sorted(set(group_a))
    idx = {x: i for i, x in enumerate(qubits + [q])}
    qc = QuantumCircuit(len(idx))
    for o in frag_a:
        g = CPhaseGate(o.theta) if o.is_2q else o.gate
        qc.append(g, [idx[x] for x in o.qubits])
    if basis:
        _rotate_to_z(qc, idx[q], basis)
    return qc, qubits, idx[q]


def _fragment_b(circ, frag_b, q, group_b, state):
    qubits = sorted(set(group_b)) + [q]
    idx = {x: i for i, x in enumerate(qubits)}
    qc = QuantumCircuit(len(idx))
    _prep(qc, idx[q], state)
    for o in frag_b:
        g = CPhaseGate(o.theta) if o.is_2q else o.gate
        qc.append(g, [idx[x] for x in o.qubits])
    return qc, qubits


def _signed_marginal_a(qc, qubits, qpos, basis, shots=None, sim=None, rng=None):
    """dict x_A -> E[(-1)^m 1[x_A]] (or plain marginal when basis is None)."""
    n = len(qubits)
    if shots is None:
        p = Statevector(qc).probabilities()
        out = {}
        for i, pi in enumerate(p):
            if pi < 1e-15:
                continue
            m = (i >> qpos) & 1
            xa = tuple((i >> k) & 1 for k in range(n))
            out[xa] = out.get(xa, 0.0) + (pi * (-1) ** m if basis else pi)
        return out
    qcm = qc.copy()
    cr = ClassicalRegister(qc.num_qubits)
    qcm.add_register(cr)
    qcm.measure(range(qc.num_qubits), cr)
    counts = sim.run(qcm, shots=shots, seed_simulator=int(rng.integers(1 << 30))).result().get_counts()
    out = {}
    for k, c in counts.items():
        i = int(k, 2)
        m = (i >> qpos) & 1
        xa = tuple((i >> j) & 1 for j in range(n))
        out[xa] = out.get(xa, 0.0) + (c / shots) * ((-1) ** m if basis else 1)
    return out


def _marginal_b(qc, shots=None, sim=None, rng=None):
    n = qc.num_qubits
    if shots is None:
        p = Statevector(qc).probabilities()
        return {tuple((i >> k) & 1 for k in range(n)): pi for i, pi in enumerate(p) if pi > 1e-15}
    qcm = qc.copy()
    cr = ClassicalRegister(n)
    qcm.add_register(cr)
    qcm.measure(range(n), cr)
    counts = sim.run(qcm, shots=shots, seed_simulator=int(rng.integers(1 << 30))).result().get_counts()
    return {tuple((int(k, 2) >> j) & 1 for j in range(n)): c / shots for k, c in counts.items()}


def reconstruct(circ, q, layer, group_a, group_b, shots=None, seed=0):
    """Joint output distribution of the cut circuit (exact if shots is None)."""
    from qiskit_aer import AerSimulator
    sim = AerSimulator() if shots else None
    rng = np.random.default_rng(seed)
    frag_a, frag_b = split(circ, q, layer, group_a, group_b)
    a_runs, b_runs = {}, {}
    for _, basis, state in TERMS:
        if basis not in a_runs:
            qc, qa, qpos = _fragment_a(circ, frag_a, q, group_a, basis)
            a_runs[basis] = (qa, _signed_marginal_a(qc, qa, qpos, basis, shots, sim, rng))
        if state not in b_runs:
            qc, qb = _fragment_b(circ, frag_b, q, group_b, state)
            b_runs[state] = (qb, _marginal_b(qc, shots, sim, rng))
    P = np.zeros(2 ** circ.n)
    for coef, basis, state in TERMS:
        qa, da = a_runs[basis]
        qb, db = b_runs[state]
        for (xa, va), (xb, vb) in itertools.product(da.items(), db.items()):
            x = 0
            for bit, qq in zip(xa, qa):
                x |= bit << qq
            for bit, qq in zip(xb, qb):
                x |= bit << qq
            P[x] += coef * va * vb
    return P, {"fragment_runs": len(a_runs) + len(b_runs), "joint_terms": len(TERMS), "gamma": GAMMA,
               "shots_total": (len(a_runs) + len(b_runs)) * shots if shots else None}


def handoff_circuit(size=4, depth=3, seed=0):
    """Qubits 0..size-1 work on QPU A; the last of them then hands its state to QPU B,
    where it interacts with qubits size..2size-1.  The only link needed is one wire."""
    from qiskit import QuantumCircuit as QC

    from .ir import normalize
    rng = np.random.default_rng(seed)
    n = 2 * size
    qc = QC(n)
    for q in range(n):
        qc.ry(rng.uniform(0, np.pi), q)
    for _ in range(depth):
        for a in range(size - 1):
            qc.cx(a, a + 1)
        for a in range(size):
            qc.ry(rng.uniform(0, np.pi), a)
    qc.barrier()
    h = size - 1
    for _ in range(depth):
        for b in range(size, n):
            qc.cp(rng.uniform(0.3, 2.5), h, b)
        for b in range(size, n):
            qc.rx(rng.uniform(0, np.pi), b)
        qc.ry(rng.uniform(0, np.pi), h)
    c = normalize(qc, f"handoff_{n}")
    c.meta["handoff_qubit"] = h
    first_b = min(o.layer for o in c.two_qubit_ops if h in o.qubits and any(x >= size for x in o.qubits))
    c.meta["cut_layer"] = first_b
    c.meta["group_a"] = list(range(size - 1))
    c.meta["group_b"] = list(range(size, n))
    return c
