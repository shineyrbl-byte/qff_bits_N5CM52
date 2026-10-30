"""Qubit-reuse extension: physical qubits needed with measure+reset reuse, verified on Aer.

    PYTHONPATH=src python scripts/run_reuse.py
"""
import json, os
import numpy as np
from qiskit import QuantumCircuit
from qiskit_aer import AerSimulator
from dqc.controller import reference, tvd
from dqc.ir import from_qasm, normalize
from dqc.reuse import exact_distribution, reuse_circuit

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def bernstein_vazirani(n, secret_seed=3):
    rng = np.random.default_rng(secret_seed)
    s = rng.integers(0, 2, n - 1)
    qc = QuantumCircuit(n)
    qc.x(n - 1); qc.h(range(n))
    for i, b in enumerate(s):
        if b:
            qc.cx(i, n - 1)
    qc.h(range(n - 1))
    return normalize(qc, f"bv_{n}")


def ghz_chain(n):
    qc = QuantumCircuit(n)
    qc.h(0)
    for i in range(n - 1):
        qc.cx(i, i + 1)
    for i in range(n):
        qc.ry(0.3 + 0.1 * i, i)
    return normalize(qc, f"ghz_chain_{n}")


def staircase(n, seed=1):
    """A brick that slides down the register (MPS-preparation-like)."""
    rng = np.random.default_rng(seed)
    qc = QuantumCircuit(n)
    for i in range(n - 1):
        qc.ry(rng.uniform(0, np.pi), i)
        qc.cx(i, i + 1)
        qc.cp(rng.uniform(0, np.pi), i, i + 1)
        qc.ry(rng.uniform(0, np.pi), i + 1)
    return normalize(qc, f"staircase_{n}")


cases = [bernstein_vazirani(12), ghz_chain(12), staircase(12)]
for nm in ["qft_8", "qft_12", "qv_10", "qaoa_12", "rcp_14", "clustered_10"]:
    cases.append(from_qasm(f"{ROOT}/benchmarks/circuits/{nm}.qasm"))
sim = AerSimulator(seed_simulator=3)
rows = []
for c in cases:
    qc, info = reuse_circuit(c)
    _, p = reference(c)
    shots = 8000
    row = {"circuit": c.name, **{k: v for k, v in info.items() if k != "wire_of"}}
    if info["physical_qubits"] < c.n:
        counts = sim.run(qc, shots=shots).result().get_counts()
        q = np.zeros(2 ** c.n)
        for k, v in counts.items():
            q[int(k.replace(" ", ""), 2)] += v / shots
        rng = np.random.default_rng(0)
        null = [tvd(rng.multinomial(shots, p) / shots, p) for _ in range(300)]
        t = tvd(q, p)
        row.update(tvd=t, tvd_floor_mean=float(np.mean(null)), tvd_floor_p99=float(np.percentile(null, 99)),
                   outside_support=float(q[p < 1e-12].sum()), shots=shots,
                   exact_tvd=float(tvd(exact_distribution(qc, c.n), p)))
        row["passed"] = row["exact_tvd"] < 1e-9
    rows.append(row)
    print(row, flush=True)
json.dump(rows, open(f"{ROOT}/results/reuse.json", "w"), indent=1, default=float)
