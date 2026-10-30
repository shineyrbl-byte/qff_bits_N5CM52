"""Logical circuit IR.

Every input circuit is normalised to single-qubit gates plus controlled-phase
gates CP(theta).  CP is symmetric and diagonal on *both* qubits, so either
operand can act as the "control" of a cat-entangler gate teleportation, and a
single gate-cutting decomposition (for exp(i phi Z Z)) covers every two-qubit
gate.  Conversions used:

    CX(c, t)   = H(t) . CP(pi)(c, t) . H(t)
    CZ         = CP(pi)
    RZZ(theta) = RZ(theta) x RZ(theta) . CP(-2 theta)        (global phase)
    SWAP       = 3 x CX
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from qiskit import QuantumCircuit, transpile
from qiskit.circuit.library import CPhaseGate, HGate, RZGate
from qiskit.quantum_info import Operator

ONE_Q_BASIS = ["u", "p", "rz", "rx", "ry", "h", "x", "y", "z", "sx", "sxdg", "s", "sdg", "t", "tdg"]
TWO_Q_BASIS = ["cx", "cz", "cp", "rzz", "swap"]
ANGLE_EPS = 1e-9


@dataclass
class Op:
    idx: int                 # position in the normalised program
    name: str                # qiskit gate name, or "cp" for two-qubit gates
    qubits: tuple            # logical qubit indices
    params: tuple
    gate: object = None      # qiskit Gate instance for 1q ops
    diagonal: bool = False   # diagonal in the computational basis
    layer: int = 0           # ASAP layer index

    @property
    def is_2q(self) -> bool:
        return len(self.qubits) == 2

    @property
    def theta(self) -> float:
        return float(self.params[0])


@dataclass
class LogicalCircuit:
    name: str
    n: int
    ops: list
    n_layers: int
    circuit: QuantumCircuit          # normalised circuit (no measurements)
    meta: dict = field(default_factory=dict)

    @property
    def two_qubit_ops(self):
        return [o for o in self.ops if o.is_2q]

    def interaction_counts(self):
        """Edge weight w_ij = number of CP gates between logical qubits i and j."""
        w = {}
        for o in self.two_qubit_ops:
            key = tuple(sorted(o.qubits))
            w[key] = w.get(key, 0) + 1
        return w


def _is_diagonal(gate) -> bool:
    m = Operator(gate).data
    return bool(np.allclose(m - np.diag(np.diag(m)), 0, atol=1e-10))


def _wrap(theta: float) -> float:
    t = (theta + np.pi) % (2 * np.pi) - np.pi
    return np.pi if np.isclose(t, -np.pi) else t


def normalize(qc: QuantumCircuit, name: str = "circuit") -> LogicalCircuit:
    """Normalise a QuantumCircuit (or one loaded from QASM) into the CP IR."""
    qc = qc.remove_final_measurements(inplace=False)
    if any(ci.operation.name in ("measure", "reset") for ci in qc.data):
        raise ValueError("input circuits must not contain mid-circuit measurements or resets")
    if all(ci.operation.name in ONE_Q_BASIS + ["cp", "barrier"] for ci in qc.data):
        tqc = qc   # already in IR form (e.g. a frozen benchmark): keep it bit-for-bit
    else:
        tqc = transpile(qc, basis_gates=ONE_Q_BASIS + TWO_Q_BASIS, optimization_level=1, seed_transpiler=1234)

    raw = []  # (name, qubits, params, gate)

    def add1(gate, q):
        raw.append((gate.name, (q,), tuple(float(p) for p in gate.params), gate))

    def add_cp(theta, a, b):
        theta = _wrap(theta)
        if abs(theta) > ANGLE_EPS:
            raw.append(("cp", (a, b), (theta,), None))

    def add_cx(c, t):
        add1(HGate(), t)
        add_cp(np.pi, c, t)
        add1(HGate(), t)

    for ci in tqc.data:
        op = ci.operation
        qs = tuple(tqc.find_bit(q).index for q in ci.qubits)
        if op.name == "barrier":
            continue
        if len(qs) == 1:
            add1(op, qs[0])
        elif op.name == "cx":
            add_cx(*qs)
        elif op.name == "cz":
            add_cp(np.pi, *qs)
        elif op.name == "cp":
            add_cp(float(op.params[0]), *qs)
        elif op.name == "rzz":
            th = float(op.params[0])
            add1(RZGate(th), qs[0])
            add1(RZGate(th), qs[1])
            add_cp(-2 * th, *qs)
        elif op.name == "swap":
            a, b = qs
            add_cx(a, b); add_cx(b, a); add_cx(a, b)
        else:
            raise ValueError(f"unsupported gate after transpilation: {op.name}")

    n = qc.num_qubits
    ops, frontier = [], [0] * n
    out = QuantumCircuit(n, name=name)
    diag_cache = {}
    for i, (gname, qs, params, gate) in enumerate(raw):
        layer = max(frontier[q] for q in qs)
        for q in qs:
            frontier[q] = layer + 1
        if gname == "cp":
            diag = True
            out.append(CPhaseGate(params[0]), list(qs))
        else:
            key = (gname, params)
            if key not in diag_cache:
                diag_cache[key] = _is_diagonal(gate)
            diag = diag_cache[key]
            out.append(gate, list(qs))
        ops.append(Op(i, gname, qs, params, gate, diag, layer))
    return LogicalCircuit(name, n, ops, max(frontier) if n else 0, out)


def from_qasm(path: str) -> LogicalCircuit:
    from qiskit import qasm2, qasm3
    text = open(path).read()
    qc = qasm3.loads(text) if "OPENQASM 3" in text else qasm2.loads(text, custom_instructions=qasm2.LEGACY_CUSTOM_INSTRUCTIONS)
    return normalize(qc, name=path.rsplit("/", 1)[-1].rsplit(".", 1)[0])
