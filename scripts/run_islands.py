"""Networks where some QPUs share NO quantum link (classical messages only).

Teleportation is impossible between such QPUs; the optimiser must cover remote gates by gate
cuts and qubit moves by wire cuts (forced automatically by the compiler).  We check that it
finds valid plans, and verify them on Aer: the noiseless signed fidelity estimator must give 1
and the shot-based reconstruction must match the ideal distribution.

    PYTHONPATH=src python scripts/run_islands.py
"""
import json, os
import numpy as np
from dqc.controller import run_shots, reference, tvd
from dqc.cost import evaluate, public
from dqc.ir import from_qasm
from dqc.network import Network, QPU, Link
from dqc.noise import NoiseModel, simulate_fidelity
from dqc.optimizer import optimise
from dqc.wirecut import handoff_circuit

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def islands(data=5, k=2, links=()):
    caps = data if isinstance(data, (list, tuple)) else [data] * k
    return Network(f"islands_{'-'.join(map(str, caps))}", [QPU(f"Q{i}", c, 2) for i, c in enumerate(caps)],
                   [Link(a, b, 0.25) for a, b in links])


cases = [("handoff_8", handoff_circuit(size=4, depth=3, seed=4), islands(5, 2)),
         ("handoff_10", handoff_circuit(size=5, depth=3, seed=5), islands(6, 2)),
         ("clustered_10", from_qasm(f"{ROOT}/benchmarks/circuits/clustered_10.qasm"), islands(5, 2)),
         ("handoff_10 (3 QPUs, Q0-Q1 linked, Q2 isolated)", handoff_circuit(size=5, depth=3, seed=5),
          islands(4, 3, links=[(0, 1)])),
         ("handoff_10 (3 QPUs: Q0-Q1 linked with 3 qubits each, Q2 isolated with 6)", handoff_circuit(size=5, depth=3, seed=5),
          islands([3, 3, 6], links=[(0, 1)]))]
rows = []
for label, circ, net in cases:
    best, res, tr = optimise(circ, net, budget=800, seed=0)
    row = {"case": label, "network": net.to_dict(), "valid": bool(res["feasible"]), "plan": best.to_dict()}
    if res["feasible"]:
        prog, sch = res["_prog"], res["_sched"]
        f = simulate_fidelity(prog, sch, net, circ, NoiseModel(1.0, 1e12, 0.0), trajectories=400, seed=3)
        sh = run_shots(prog, sch, net, circ, shots=4000)
        _, p = reference(circ)
        rng = np.random.default_rng(0)
        row.update({k: res[k] for k in ("cost", "ebits", "n_cuts", "wire_cuts", "state_teleports", "sampling_overhead", "makespan")},
                   noiseless_signed_fidelity=f["F_sim"], fidelity_stderr=f["F_sim_stderr"], shots=sh["shots"],
                   tvd=sh["tvd"], parity=sh["parity"], parity_std=sh.get("parity_std"), parity_exact=sh["parity_ref"])
    else:
        row["reason"] = res.get("reason") or res.get("violations")
    rows.append(row)
    print({k: (round(v, 4) if isinstance(v, float) else v) for k, v in row.items() if k not in ("network", "plan")}, flush=True)
json.dump(rows, open(f"{ROOT}/results/islands.json", "w"), indent=1, default=float)
