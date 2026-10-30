"""Benchmark circuit generators: QFT, Quantum-Volume-style, QAOA, random CP-fraction."""
from __future__ import annotations

import networkx as nx
import numpy as np
from qiskit import QuantumCircuit
from qiskit.circuit.library import QuantumVolume

from .ir import normalize


def _random_product_state(qc, rng):
    for q in range(qc.num_qubits):
        qc.ry(rng.uniform(0, np.pi), q)
        qc.rz(rng.uniform(0, 2 * np.pi), q)


def qft(n, seed=0):
    """QFT (no final swaps: the bit reversal is a classical relabelling) on a random product
    input state, so the output distribution is non-trivial."""
    rng = np.random.default_rng(seed)
    qc = QuantumCircuit(n, name=f"qft_{n}")
    _random_product_state(qc, rng)
    for j in reversed(range(n)):
        qc.h(j)
        for k in reversed(range(j)):
            qc.cp(np.pi / 2 ** (j - k), k, j)
    return normalize(qc, f"qft_{n}")


def quantum_volume(n, depth=None, seed=0):
    depth = depth or max(3, n // 2)
    qc = QuantumVolume(n, depth, seed=seed).decompose()
    return normalize(qc, f"qv_{n}_d{depth}")


def qaoa(n, p=1, degree=3, seed=0):
    rng = np.random.default_rng(seed)
    g = nx.random_regular_graph(degree, n, seed=seed)
    qc = QuantumCircuit(n, name=f"qaoa_{n}")
    qc.h(range(n))
    for _ in range(p):
        gam, beta = rng.uniform(0.2, 1.2), rng.uniform(0.2, 1.2)
        for a, b in g.edges:
            qc.rzz(2 * gam, a, b)
        qc.rx(2 * beta, range(n))
    c = normalize(qc, f"qaoa_{n}_p{p}")
    c.meta["graph"] = [list(e) for e in g.edges]
    return c


def random_cp_fraction(n, depth=6, density=0.5, seed=0):
    """Layers of random single-qubit rotations + random CP(pi / 2^k) between random pairs."""
    rng = np.random.default_rng(seed)
    qc = QuantumCircuit(n, name=f"rcp_{n}")
    for _ in range(depth):
        for q in range(n):
            qc.h(q) if rng.random() < 0.5 else qc.rx(rng.uniform(0, np.pi), q)
        perm = rng.permutation(n)
        for i in range(0, n - 1, 2):
            if rng.random() < density * 2:
                k = rng.integers(0, 4)
                qc.cp(np.pi / 2 ** k, int(perm[i]), int(perm[i + 1]))
    return normalize(qc, f"rcp_{n}_d{depth}")


def clustered(n_clusters=2, size=5, bridges=2, depth=4, seed=0):
    """Two dense blocks joined by a few small-angle bridge gates (cutting-friendly)."""
    rng = np.random.default_rng(seed)
    n = n_clusters * size
    qc = QuantumCircuit(n, name="clustered")
    _random_product_state(qc, rng)
    for _ in range(depth):
        for c in range(n_clusters):
            qs = list(range(c * size, (c + 1) * size))
            for a, b in zip(qs, qs[1:]):
                qc.cx(a, b)
            for q in qs:
                qc.ry(rng.uniform(0, np.pi), q)
    for _ in range(bridges):
        a = int(rng.integers(0, size))
        b = int(rng.integers(size, 2 * size))
        qc.cp(np.pi / 4, a, b)
    for q in range(n):
        qc.h(q)
    return normalize(qc, f"clustered_{n}")


GENERATORS = {"qft": qft, "qv": quantum_volume, "qaoa": qaoa, "rcp": random_cp_fraction,
              "clustered": clustered}
