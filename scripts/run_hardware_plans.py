"""Full compiled plans on IBM hardware: QFT-8 as (a) the undistributed circuit, (b) the static
baseline plan (15 e-bits) and (c) the optimised plan (4 e-bits, 2 migrations, 1 gate cut).

Each plan is the scheduled global dynamic circuit produced by our controller (both QPUs and the
e-bits live on one physical chip).  The optimised plan's cut is reconstructed on hardware: each of
its 6 variants runs with shots proportional to |coef|, and the signed estimates are combined.
Metrics: TVD and Hellinger fidelity to the ideal output distribution, and global parity.

    PYTHONPATH=src python scripts/run_hardware_plans.py --backend fake_kingston
    PYTHONPATH=src python scripts/run_hardware_plans.py --backend ibm_kingston --real
"""
import argparse, json, os, time
import numpy as np
from qiskit import transpile
from dqc.compiler import Plan
from dqc.controller import build_circuit, parity_expectation, reference, tvd
from dqc.cost import evaluate
from dqc.cutting import variants
from dqc.ir import from_qasm
from dqc.network import Network

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def hellinger_fidelity(p, q):
    return float(np.sum(np.sqrt(np.clip(p, 0, None) * np.clip(q, 0, None))) ** 2)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--backend", default="fake_kingston")
    ap.add_argument("--real", action="store_true")
    ap.add_argument("--shots", type=int, default=4000)
    a = ap.parse_args()
    from qiskit_ibm_runtime import SamplerV2
    if a.real:
        from qiskit_ibm_runtime import QiskitRuntimeService
        backend = QiskitRuntimeService().backend(a.backend)
    else:
        from qiskit_ibm_runtime import fake_provider as fp
        backend = getattr(fp, "Fake" + a.backend.replace("fake_", "").capitalize())()

    circ = from_qasm(f"{ROOT}/benchmarks/circuits/qft_8.qasm")
    net = Network.from_json(f"{ROOT}/configs/net_2x5_all.json")
    saved = json.load(open(f"{ROOT}/results/instances/qft_8/result.json"))["stages"]
    _, ideal = reference(circ)
    n = circ.n

    jobs = []   # (label, coef, circuit, shots)
    direct = circ.circuit.copy(); direct.measure_all()
    jobs.append(("direct", 1.0, direct, a.shots))
    rb = evaluate(circ, net, Plan.from_dict(saved["baseline"]["plan"]), packing=False, choice="first", check=True)
    qb, _ = build_circuit(rb["_prog"], rb["_sched"], net, compress=True)
    jobs.append(("baseline", 1.0, qb, a.shots))
    ro = evaluate(circ, net, Plan.from_dict(saved["optimised"]["plan"]), check=True)
    specs = [c[2] for c in ro["_prog"].cut_list]
    vs = list(variants(specs))
    gam = sum(abs(c) for c, _ in vs)
    total = int(a.shots * gam ** 2)
    for coef, combo in vs:
        qv, _ = build_circuit(ro["_prog"], ro["_sched"], net, variant=list(combo), compress=True)
        jobs.append(("optimised", coef, qv, max(int(round(total * abs(coef) / gam)), 100)))

    isa = [transpile(c, backend=backend, optimization_level=3, seed_transpiler=7) for _, _, c, _ in jobs]
    pubs = [(c, None, s) for c, (_, _, _, s) in zip(isa, jobs)]
    t0 = time.time()
    job = SamplerV2(mode=backend).run(pubs)
    res = list(job.result())

    est = {"direct": np.zeros(2 ** n), "baseline": np.zeros(2 ** n), "optimised": np.zeros(2 ** n)}
    shots_used = {k: 0 for k in est}
    for (label, coef, _, s), r in zip(jobs, res):
        if label == "direct":
            outs = r.data.meas.get_bitstrings()
            signs = [1] * len(outs)
        else:
            outs = r.data.out.get_bitstrings()
            cuts = r.data.cut.get_bitstrings()
            signs = [(-1) ** c.count("1") for c in cuts]
        part = np.zeros(2 ** n)
        for o, sg in zip(outs, signs):
            part[int(o, 2)] += sg
        est[label] += coef * part / len(outs)
        shots_used[label] += len(outs)

    out = {"backend": a.backend, "real": a.real, "job_id": job.job_id() if a.real else None,
           "wall_s": time.time() - t0, "plans": {}}
    meta = {"direct": (0, 0, 0), "baseline": (rb["ebits"], rb["messages"], rb["n_cuts"]),
            "optimised": (ro["ebits"], ro["messages"], ro["n_cuts"])}
    for label, p in est.items():
        i = [k for k, (l, _, _, _) in enumerate(jobs) if l == label][0]
        ops = isa[i].count_ops()
        out["plans"][label] = {
            "tvd": tvd(p, ideal), "hellinger_fidelity": hellinger_fidelity(p, ideal),
            "parity": parity_expectation(p), "parity_exact": parity_expectation(ideal),
            "shots": shots_used[label], "ebits": meta[label][0], "messages": meta[label][1], "cuts": meta[label][2],
            "two_qubit_gates": int(sum(v for k, v in ops.items() if k in ("cz", "ecr", "cx"))),
            "depth": isa[i].depth(), "if_else": int(ops.get("if_else", 0))}
        print(label, {k: (round(v, 4) if isinstance(v, float) else v) for k, v in out["plans"][label].items()}, flush=True)
    rng = np.random.default_rng(0)
    out["tvd_shot_floor"] = float(np.mean([tvd(rng.multinomial(a.shots, ideal) / a.shots, ideal) for _ in range(50)]))
    print("shot-noise floor", round(out["tvd_shot_floor"], 4))
    json.dump(out, open(f"{ROOT}/results/hardware_plans_{a.backend}.json", "w"), indent=1, default=float)
