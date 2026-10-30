"""Main benchmark: baseline vs ablation stages vs full optimiser, with Aer verification.

    PYTHONPATH=src python scripts/run_experiments.py [--only qft_8,...] [--budget 800]

Writes results/instances/<name>/*.json, per-QPU fragments (OpenQASM 3) and results/summary.json.
"""
import argparse
import json
import os
import time

import numpy as np
from qiskit import qasm3

from dqc.compiler import Plan
from dqc.controller import build_circuit, reference, run_fragments, run_shots, tvd, verify_statevector
from dqc.cost import evaluate, public
from dqc.ir import from_qasm
from dqc.network import Network
from dqc.optimizer import Tracker, baseline, optimise, seed_plans
from dqc.partition import static_plan

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def shot_floor(p, shots, reps=8, seed=0):
    rng = np.random.default_rng(seed)
    v = [tvd(rng.multinomial(shots, p) / shots, p) for _ in range(reps)]
    return float(np.mean(v)), float(np.std(v))


def verify(circ, net, res, shots):
    prog, sched = res["_prog"], res["_sched"]
    _, ref_p = reference(circ)
    out = {}
    t0 = time.time()
    out["statevector"] = verify_statevector(prog, sched, net, circ, branches=3)
    w = out["statevector"]["wires"]
    shots = shots if w <= 14 else (1000 if w <= 18 else 300)   # dynamic circuits simulate shot-by-shot
    r = run_shots(prog, sched, net, circ, shots=shots)
    out["shots"] = {k: v for k, v in r.items() if k != "probs"}
    fm, fs = shot_floor(ref_p, shots)
    out["shots"]["tvd_floor_mean"], out["shots"]["tvd_floor_std"] = fm, fs
    tol = net.tolerance
    sv = out["statevector"]
    ok = sv["min_fidelity"] >= tol["fidelity"] and sv["ancilla_norm"] > 1 - 1e-6
    if not prog.cut_list:
        ok &= r["tvd"] <= fm + 4 * fs + 1e-3
    else:
        # cut reconstruction: parity within 3 sigma (bootstrap) and TVD within tolerance
        ok &= abs(r["parity"] - r["parity_ref"]) <= 3 * r["parity_std"] + 1e-3
        ok &= r["tvd"] <= tol["tvd"] + fm
    out["passed"] = bool(ok)
    out["verify_s"] = time.time() - t0
    return out


def stage_record(name, plan, res):
    d = public(res)
    d["stage"] = name
    d["plan"] = plan.to_dict()
    return d


def run_instance(entry, budget, shots, outdir):
    circ = from_qasm(os.path.join(ROOT, entry["circuit"]))
    net = Network.from_json(os.path.join(ROOT, entry["network"]))
    name = circ.name
    os.makedirs(outdir, exist_ok=True)
    print(f"\n=== {name} on {net.name}: {circ.n} qubits, {len(circ.two_qubit_ops)} CP gates", flush=True)
    stages = {}
    t0 = time.time()
    bplan, bres = baseline(circ, net)
    stages["baseline"] = (bplan, bres)
    splan = static_plan(circ, net)
    stages["static+packing"] = (splan, evaluate(circ, net, splan, check=True))
    tr = Tracker(circ, net)
    seeds = seed_plans(circ, net)
    best_seed = min(seeds, key=lambda p: tr(p)["cost"])
    stages["time-sliced+packing"] = (best_seed, evaluate(circ, net, best_seed, check=True))
    t1 = time.time()
    oplan, ores, otrack = optimise(circ, net, budget=budget, seed=0)
    opt_time = time.time() - t1
    stages["optimised"] = (oplan, ores)
    rec = {"instance": name, "network": net.name, "n_qubits": circ.n, "two_qubit_gates": len(circ.two_qubit_ops),
           "layers": circ.n_layers, "weights": net.to_dict()["weights"], "durations": net.to_dict()["durations"],
           "optimiser": {"budget": budget, "evals": otrack.evals, "time_s": opt_time,
                         "trace": otrack.trace[::max(1, len(otrack.trace) // 200)]},
           "stages": {}}
    for k, (p, r) in stages.items():
        rec["stages"][k] = stage_record(k, p, r)
        print(f"  {k:22s} cost={r['cost']:7.2f} ebits={r['ebits']:3d} msgs={r['messages']:3d} "
              f"makespan={r['makespan']:7.2f} cuts={r['n_cuts']} O={r['sampling_overhead']:.2f} "
              f"teleports={r['state_teleports']} valid={r['feasible']}", flush=True)
    # verification of baseline and optimised executions on Aer
    for k in ("baseline", "optimised"):
        p, r = stages[k]
        v = verify(circ, net, r, shots)
        rec["stages"][k]["verification"] = v
        sv = v.get("statevector") or {}
        print(f"  verify {k:10s} passed={v['passed']} fid={sv.get('min_fidelity', float('nan')):.6f} "
              f"wires={sv.get('wires', '-')} tvd={v['shots']['tvd']:.4f} (floor {v['shots']['tvd_floor_mean']:.4f}) "
              f"parity={v['shots']['parity']:.4f}/{v['shots']['parity_ref']:.4f} [{v['verify_s']:.1f}s]", flush=True)
    # artefacts for the optimised plan
    p, r = stages["optimised"]
    prog, sched = r["_prog"], r["_sched"]
    json.dump(prog.comm_plan, open(f"{outdir}/comm_plan.json", "w"), indent=1, default=float)
    json.dump(sched.timeline(prog), open(f"{outdir}/timeline.json", "w"), default=float)
    json.dump({"bounds": p.bounds, "assign": p.assign.tolist()}, open(f"{outdir}/layer_mapping.json", "w"))
    variant0 = [0] * len(prog.cut_list)
    for q in range(net.k):
        frag, _ = build_circuit(prog, sched, net, variant=variant0, qpu_filter=q)
        try:
            open(f"{outdir}/fragment_{net.qpus[q].name}.qasm", "w").write(qasm3.dumps(frag))
        except Exception as e:  # noqa: BLE001
            print("  (fragment export failed)", e)
    rec["wall_s"] = time.time() - t0
    json.dump(rec, open(f"{outdir}/result.json", "w"), indent=1, default=float)
    return rec


def fragment_demo(shots):
    """Circuit-cutting distribution model: every non-local gate of the clustered circuit cut,
    fragments executed independently per QPU."""
    circ = from_qasm(os.path.join(ROOT, "benchmarks/circuits/clustered_10.qasm"))
    net = Network.from_json(os.path.join(ROOT, "configs/net_2x5_all.json"))
    a = np.array([[0] * 5 + [1] * 5])
    nl = [o.idx for o in circ.two_qubit_ops if a[0][o.qubits[0]] != a[0][o.qubits[1]]]
    plan = Plan([0, circ.n_layers], a, frozenset(nl), "all-cut")
    r = evaluate(circ, net, plan, check=True)
    fr = run_fragments(r["_prog"], r["_sched"], net, circ, shots_per_fragment=shots)
    _, ref_p = reference(circ)
    fm, fs = shot_floor(ref_p, fr["total_shots"])
    out = {k: v for k, v in fr.items() if k != "probs"}
    out.update(cost=public(r), cut_ops=nl, tvd_floor_mean=fm)
    print(f"\n=== fragment model clustered_10: cuts={len(nl)} fragment variants={fr['fragment_variants']} "
          f"shots={fr['total_shots']} tvd={fr['tvd']:.4f} parity={fr['parity']:.4f} ref={fr['parity_ref']:.4f}")
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    ap.add_argument("--budget", type=int, default=800)
    ap.add_argument("--shots", type=int, default=4000)
    args = ap.parse_args()
    suite = json.load(open(os.path.join(ROOT, "benchmarks/suite.json")))
    only = set(filter(None, args.only.split(",")))
    summary_path = os.path.join(ROOT, "results/summary.json")
    summary = json.load(open(summary_path)) if os.path.exists(summary_path) else {}
    for e in suite:
        nm = os.path.basename(e["circuit"]).replace(".qasm", "")
        if only and nm not in only:
            continue
        rec = run_instance(e, args.budget, args.shots, os.path.join(ROOT, "results/instances", nm))
        summary[nm] = {"network": rec["network"], "n_qubits": rec["n_qubits"], "two_qubit_gates": rec["two_qubit_gates"],
                       "stages": {k: {kk: v.get(kk) for kk in ("cost", "ebits", "ebits_per_2q_gate", "messages", "makespan",
                                                               "sampling_overhead", "n_cuts", "state_teleports",
                                                               "gate_teleports", "peak_comm", "peak_data", "feasible")}
                                  for k, v in rec["stages"].items()},
                       "verification": {k: rec["stages"][k].get("verification") for k in ("baseline", "optimised")}}
        json.dump(summary, open(summary_path, "w"), indent=1, default=float)
    if not only or "fragments" in only:
        summary["_fragment_model"] = fragment_demo(20000)
        json.dump(summary, open(summary_path, "w"), indent=1, default=float)
