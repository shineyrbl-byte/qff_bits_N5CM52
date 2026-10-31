"""Readout-aware packing: how many gates should share one e-bit?

A control qubit fans CP gates out to 6 targets on the other QPU.  The same logical circuit is
compiled with the packing cap max_pack in {1, 2, 3, 6} (1 = no packing, 6 = full packing) and run
as a dynamic circuit on IBM device models with different readout errors (and optionally on real
hardware).  A larger cap means fewer e-bits and feed-forward rounds, but one wrong mid-circuit
readout corrupts more gates.

    PYTHONPATH=src python scripts/run_pack_cap.py --backend fake_torino
    PYTHONPATH=src python scripts/run_pack_cap.py --backend ibm_kingston --real
"""
import argparse, json, os
import numpy as np
from qiskit import QuantumCircuit, transpile
from dqc.compiler import Compiler, Plan
from dqc.controller import build_circuit, reference, tvd
from dqc.ir import normalize
from dqc.network import make_network
from dqc.scheduler import schedule

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CAPS = (1, 2, 3, 6)


def fanout(n=7):
    qc = QuantumCircuit(n)
    for q in range(n):
        qc.ry(0.4 + 0.3 * q, q)
    qc.h(0)
    for q in range(1, n):
        qc.cp(np.pi / (1 + q % 3), 0, q)
    qc.h(0)
    for q in range(1, n):
        qc.h(q)
    return normalize(qc, "fanout_7")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--backend", default="fake_torino")
    ap.add_argument("--real", action="store_true")
    ap.add_argument("--shots", type=int, default=4000)
    ap.add_argument("--repeats", type=int, default=3)
    a = ap.parse_args()
    from qiskit_ibm_runtime import SamplerV2
    if a.real:
        from qiskit_ibm_runtime import QiskitRuntimeService
        backend = QiskitRuntimeService().backend(a.backend)
    else:
        from qiskit_ibm_runtime import fake_provider as fp
        backend = getattr(fp, "Fake" + a.backend.replace("fake_", "").capitalize())()
    circ = fanout()
    _, ideal = reference(circ)
    circuits, meta = {}, {}
    d = circ.circuit.copy(); d.measure_all()
    circuits["direct"] = d; meta["direct"] = 0
    for cap in CAPS:
        net = make_network("cap", 2, 7)
        net.max_pack = cap
        prog = Compiler(circ, net).compile(Plan([0, circ.n_layers], np.array([[0] + [1] * 6])))
        qc, _ = build_circuit(prog, schedule(prog, net), net, compress=True)
        circuits[f"cap_{cap}"] = qc; meta[f"cap_{cap}"] = prog.stats["ebits"]
    isa = {k: transpile(v, backend=backend, optimization_level=3, seed_transpiler=7) for k, v in circuits.items()}
    job = SamplerV2(mode=backend).run(list(isa.values()) * a.repeats, shots=a.shots)
    res = list(job.result())
    names = list(isa)
    out = {"backend": a.backend, "real": a.real, "job_id": job.job_id() if a.real else None, "versions": {}}
    for j, k in enumerate(names):
        tv = []
        for rep in range(a.repeats):
            r = res[rep * len(names) + j]
            counts = r.data.meas.get_counts() if k == "direct" else r.data.out.get_counts()
            p = np.zeros(2 ** circ.n)
            tot = sum(counts.values())
            for key, c in counts.items():
                p[int(key, 2)] += c / tot
            tv.append(tvd(p, ideal))
        ops = isa[k].count_ops()
        out["versions"][k] = {"ebits": meta[k], "tvd": float(np.mean(tv)), "tvd_std": float(np.std(tv, ddof=1)),
                              "if_else": int(ops.get("if_else", 0)),
                              "two_qubit_gates": int(sum(v for kk, v in ops.items() if kk in ("cz", "ecr", "cx")))}
        print(k, out["versions"][k], flush=True)
    json.dump(out, open(f"{ROOT}/results/pack_cap_{a.backend}.json", "w"), indent=1, default=float)
