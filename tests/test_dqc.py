"""Correctness tests for every primitive.  Run: PYTHONPATH=src pytest -q tests"""
import numpy as np
import pytest
from qiskit import QuantumCircuit

from dqc.compiler import Compiler, InfeasiblePlan, Plan
from dqc.controller import run_fragments, run_shots, verify_statevector
from dqc.cost import evaluate, validate
from dqc.cutting import _channel_check, gamma, sampling_overhead
from dqc.ir import normalize
from dqc.network import make_network
from dqc.optimizer import optimise
from dqc.scheduler import schedule
from dqc import benchmarks as B


def _run(circ, net, plan, packing=True):
    prog = Compiler(circ, net, packing=packing).compile(plan)
    sch = schedule(prog, net)
    assert validate(prog, sch, net) == []
    return prog, sch


@pytest.mark.parametrize("theta", [np.pi, np.pi / 2, np.pi / 8, -0.7, 2.9])
def test_cut_decomposition_is_exact(theta):
    assert _channel_check(theta, seed=3) < 1e-12
    assert gamma(theta) == pytest.approx(1 + 2 * abs(np.sin(theta / 2)))


def test_sampling_overhead():
    assert sampling_overhead([]) == 0
    assert sampling_overhead([np.pi]) == pytest.approx(8.0)


def test_normalisation_preserves_state():
    from qiskit.quantum_info import Statevector
    qc = QuantumCircuit(3)
    qc.h(0); qc.cx(0, 1); qc.rzz(0.3, 1, 2); qc.swap(0, 2); qc.cz(0, 1); qc.ry(0.4, 2)
    c = normalize(qc)
    assert all(o.name == "cp" for o in c.two_qubit_ops)
    f = abs(Statevector(qc).inner(Statevector(c.circuit))) ** 2
    assert f == pytest.approx(1.0)


def _fanout(n=5):
    qc = QuantumCircuit(n)
    for q in range(n):
        qc.ry(0.3 + 0.2 * q, q)
    qc.h(0)
    for q in range(1, n):
        qc.cp(np.pi / (q + 1), 0, q)      # q0 is diagonal throughout: one packable run
    qc.h(0)
    return normalize(qc, "fanout")


def test_gate_packing_shares_one_ebit():
    c = _fanout(5)
    net = make_network("t", 2, 4)
    plan = Plan([0, c.n_layers], np.array([[0, 0, 1, 1, 1]]))
    p_packed, s1 = _run(c, net, plan, packing=True)
    p_plain, s2 = _run(c, net, plan, packing=False)
    assert p_packed.stats["ebits"] == 1 and p_plain.stats["ebits"] == 3
    for prog, sch in ((p_packed, s1), (p_plain, s2)):
        v = verify_statevector(prog, sch, net, c, branches=4)
        assert v["min_fidelity"] > 1 - 1e-9 and v["ancilla_norm"] > 1 - 1e-9


def test_state_teleportation_migration():
    c = B.qft(5, seed=1)
    net = make_network("t", 2, 3)
    a = np.array([[0, 0, 0, 1, 1], [1, 1, 0, 0, 0]])  # full swap of two qubits: forces a held landing
    plan = Plan([0, c.n_layers // 2, c.n_layers], a)
    prog, sch = _run(c, net, plan)
    assert prog.stats["n_state_teleports"] == 4
    v = verify_statevector(prog, sch, net, c, branches=4)
    assert v["min_fidelity"] > 1 - 1e-9


def test_entanglement_swapping_on_line():
    c = B.qaoa(6, seed=2)
    net = make_network("line", 3, 2, topology="line")
    plan = Plan([0, c.n_layers], np.array([[0, 0, 1, 1, 2, 2]]))
    prog, sch = _run(c, net, plan)
    # at least one remote gate between QPU 0 and 2 must use a 2-hop e-bit
    assert any(len(e["path"]) == 3 for e in prog.comm_plan if e["type"] == "gate_teleport")
    v = verify_statevector(prog, sch, net, c, branches=3)
    assert v["min_fidelity"] > 1 - 1e-9


def test_capacity_violation_is_rejected():
    c = B.qft(6)
    net = make_network("t", 2, 3)
    plan = Plan([0, c.n_layers], np.array([[0, 0, 0, 0, 1, 1]]))
    r = evaluate(c, net, plan)
    assert not r["feasible"] and "capacity" in r["reason"]


def test_scheduler_respects_resources():
    c = B.random_cp_fraction(8, seed=4)
    net = make_network("ring", 4, 2, topology="ring")
    best, res, _ = optimise(c, net, budget=120, seed=1)
    assert res["feasible"] and res["violations"] == []
    for p, k in res["peak_comm"].items():
        assert k <= net.qpus[p].comm_capacity


def test_cut_reconstruction_mixed_and_fragments():
    c = B.clustered(2, 3, bridges=1, depth=2, seed=1)
    net = make_network("t", 2, 3)
    a = np.array([[0, 0, 0, 1, 1, 1]])
    nl = [o.idx for o in c.two_qubit_ops if a[0][o.qubits[0]] != a[0][o.qubits[1]]]
    plan = Plan([0, c.n_layers], a, frozenset(nl))
    prog, sch = _run(c, net, plan)
    r = run_fragments(prog, sch, net, c, shots_per_fragment=20000)
    assert abs(r["parity"] - r["parity_ref"]) < 0.05
    r2 = run_shots(prog, sch, net, c, shots=20000)
    assert abs(r2["parity"] - r2["parity_ref"]) < 4 * r2["parity_std"] + 0.01
