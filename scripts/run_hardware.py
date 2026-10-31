"""Run the gate-teleportation primitives as real dynamic circuits on an IBM backend.

One logical control qubit fans CP gates out to 3 target qubits that live on the "other QPU".
Three versions of the same logical circuit are compiled by our stack and run on the device:
  direct    : the original circuit (no distribution) - hardware reference
  packed    : distributed, one cat-entangled e-bit shared by all 3 gates (1 e-bit, 2 messages)
  unpacked  : distributed, one e-bit per gate (3 e-bits, 6 messages)
The two "QPUs" and the e-bit are mapped onto one physical chip (no inter-chip links exist yet),
but measurement, classical feed-forward (if_test) and corrections run as real dynamic circuits.
Metric: TVD between measured and ideal output distributions.

    PYTHONPATH=src python scripts/run_hardware.py --backend fake_torino      # calibrated local simulation
    PYTHONPATH=src python scripts/run_hardware.py --backend ibm_torino --real # real QPU (needs saved IBM account)
"""
import argparse, json, os, time
import numpy as np
from qiskit import QuantumCircuit, ClassicalRegister, transpile
from dqc.compiler import Compiler, Plan
from dqc.controller import build_circuit, reference, tvd
from dqc.ir import normalize
from dqc.network import make_network
from dqc.scheduler import schedule

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def fanout(n=4):
    qc = QuantumCircuit(n)
    for q in range(n):
        qc.ry(0.4 + 0.35 * q, q)
    qc.h(0)
    for q in range(1, n):
        qc.cp(np.pi / q, 0, q)
    qc.h(0)
    for q in range(1, n):
        qc.h(q)
    return normalize(qc, "fanout_4")


def versions(circ):
    net = make_network("hw", 2, 3)
    plan = Plan([0, circ.n_layers], np.array([[0, 1, 1, 1]]))
    out = {}
    direct = circ.circuit.copy()
    direct.measure_all()
    out["direct"] = direct
    for name, packing in (("packed", True), ("unpacked", False)):
        prog = Compiler(circ, net, packing=packing).compile(plan)
        sch = schedule(prog, net)
        qc, _ = build_circuit(prog, sch, net, compress=True)
        qc.metadata = {"ebits": prog.stats["ebits"], "messages": prog.stats["messages"]}
        out[name] = qc
    return out


def counts_to_probs(counts, n, key_from_out):
    p = np.zeros(2 ** n)
    tot = sum(counts.values())
    for k, c in counts.items():
        p[key_from_out(k)] += c / tot
    return p


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--backend", default="fake_torino")
    ap.add_argument("--real", action="store_true")
    ap.add_argument("--shots", type=int, default=4000)
    ap.add_argument("--repeats", type=int, default=1)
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
    vs = versions(circ)
    isa = {k: transpile(v, backend=backend, optimization_level=3, seed_transpiler=7) for k, v in vs.items()}
    t0 = time.time()
    job = SamplerV2(mode=backend).run(list(isa.values()) * a.repeats, shots=a.shots)
    res = list(job.result())
    out = {"backend": a.backend, "real": a.real, "shots": a.shots, "job_id": job.job_id() if a.real else None, "versions": {}}
    names = list(isa)
    for j, (name, qc) in enumerate(isa.items()):
        tv = []
        for rep in range(a.repeats):
            r = res[rep * len(names) + j]
            counts = r.data.meas.get_counts() if name == "direct" else r.data.out.get_counts()
            tv.append(tvd(counts_to_probs(counts, circ.n, lambda k: int(k, 2)), ideal))
        ops = qc.count_ops()
        out["versions"][name] = {"tvd": float(np.mean(tv)), "tvd_std": float(np.std(tv, ddof=1)) if len(tv) > 1 else None, "two_qubit_gates": int(sum(v for k, v in ops.items() if k in ("cz", "ecr", "cx"))),
                                 "depth": qc.depth(), "ebits": vs[name].metadata.get("ebits", 0) if vs[name].metadata else 0,
                                 "mid_circuit_measurements": int(ops.get("measure", 0)) - circ.n,
                                 "if_else": int(ops.get("if_else", 0))}
        print(name, out["versions"][name], flush=True)
    rng = np.random.default_rng(0)
    out["tvd_shot_floor"] = float(np.mean([tvd(rng.multinomial(a.shots, ideal) / a.shots, ideal) for _ in range(50)]))
    out["wall_s"] = time.time() - t0
    print("shot-noise floor", out["tvd_shot_floor"])
    json.dump(out, open(f"{ROOT}/results/hardware_{a.backend}.json", "w"), indent=1, default=float)
