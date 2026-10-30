"""Scripted walkthrough (the demo): one circuit through every layer of the stack.

    PYTHONPATH=src python scripts/demo.py            # ~1 minute, no LLM calls
"""
import json
import os

import numpy as np

from dqc.compiler import Compiler, Plan
from dqc.controller import build_circuit, run_fragments, run_shots, verify_statevector
from dqc.cost import evaluate, public
from dqc.cutting import cp_cut_terms, gamma
from dqc.ir import from_qasm
from dqc.network import Network
from dqc.optimizer import baseline, optimise
from dqc.partition import interaction_matrix
from dqc.scheduler import schedule

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def h(t):
    print("\n" + "=" * 78 + f"\n{t}\n" + "=" * 78)


circ = from_qasm(f"{ROOT}/benchmarks/circuits/qft_8.qasm")
net = Network.from_json(f"{ROOT}/configs/net_2x5_all.json")

h("1. Input: QFT on 8 qubits, normalised to 1q gates + CP(theta)")
print(f"{circ.n} qubits, {len(circ.ops)} ops, {len(circ.two_qubit_ops)} CP gates, {circ.n_layers} layers")
print("network:", json.dumps({k: v for k, v in net.to_dict().items() if k in ('qpus', 'links', 'weights')}))
W = interaction_matrix(circ)
print("interaction graph (w_ij = #CP gates between i and j):\n", W.astype(int))

h("2. Static Kernighan-Lin baseline (one e-bit per remote gate)")
bplan, bres = baseline(circ, net)
print("assignment:", bplan.assign[0].tolist())
print({k: public(bres)[k] for k in ("cost", "ebits", "messages", "makespan")})

h("3. Same partition + gate packing (cat-entangler shared by a qubit's diagonal run)")
pres = evaluate(circ, net, bplan)
print({k: pres[k] for k in ("cost", "ebits", "messages", "makespan")})
g = next(c for c in pres["_prog"].comm_plan if c["type"] == "gate_teleport" and len(c["gates"]) > 1)
print("example packed group:", g)

h("4. Full optimiser: time-sliced partition + migrations + cuts + annealing")
oplan, ores, tr = optimise(circ, net, budget=400)
print("slice bounds:", oplan.bounds)
print("layer-wise mapping:\n", oplan.assign)
print({k: ores[k] for k in ("cost", "ebits", "messages", "makespan", "n_cuts", "sampling_overhead", "state_teleports")})
print("hard-constraint violations:", ores["violations"])
print("communication plan:")
for c in ores["_prog"].comm_plan:
    print("  ", {k: v for k, v in c.items() if k != "path"})

h("5. Scheduler: first operations of the timeline")
for row in ores["_sched"].timeline(ores["_prog"], limit=14):
    print("  ", row)
print("makespan:", round(ores["_sched"].makespan, 2), "us; peak comm per QPU:", ores["_sched"].peak_comm)

h("6. Controller on Qiskit Aer")
v = verify_statevector(ores["_prog"], ores["_sched"], net, circ, branches=3)
print("statevector fidelity over random measurement branches:", [round(f, 12) for f in v["fidelities"]])
r = run_shots(ores["_prog"], ores["_sched"], net, circ, shots=4000)
print(f"shot-based reconstruction: TVD={r['tvd']:.4f}, parity={r['parity']:.4f} "
      f"(+- {r.get('parity_std', 0):.4f}) vs exact {r['parity_ref']:.4f}; variants={r['variants']}")

h("7. Gate cutting: the quasi-probability decomposition of CP(pi/4)")
for c, a, b in cp_cut_terms(np.pi / 4):
    print(f"   coef {c:+.4f}   QPU A: {a:3s}  QPU B: {b}")
print("gamma =", round(gamma(np.pi / 4), 4), "-> sampling overhead gamma^2 =", round(gamma(np.pi / 4) ** 2, 4))

h("8. Circuit-cutting distribution: fragments run independently")
cc = from_qasm(f"{ROOT}/benchmarks/circuits/clustered_10.qasm")
a = np.array([[0] * 5 + [1] * 5])
nl = [o.idx for o in cc.two_qubit_ops if a[0][o.qubits[0]] != a[0][o.qubits[1]]]
cres = evaluate(cc, net, Plan([0, cc.n_layers], a, frozenset(nl)), check=True)
fr = run_fragments(cres["_prog"], cres["_sched"], net, cc, shots_per_fragment=10000)
print(f"cuts={len(nl)}, fragment variants={fr['fragment_variants']}, shots={fr['total_shots']}, "
      f"TVD={fr['tvd']:.4f}, parity={fr['parity']:.4f} vs exact {fr['parity_ref']:.4f}")
frag, _ = build_circuit(cres["_prog"], cres["_sched"], net, variant=[2] * len(nl), qpu_filter=0)
print("fragment for QPU 0 (variant with a mid-circuit measurement), gate counts:", dict(frag.count_ops()))
