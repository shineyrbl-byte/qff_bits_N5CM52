"""Noise-aware compilation experiment.

For each benchmark small enough to simulate, compare plans under a noise model:
baseline, the noise-blind optimised plan (from run_experiments) and a noise-aware optimised
plan (cost + w_noise * -ln F_est_avg).  Fidelity is estimated from the schedule and measured by
noisy Aer trajectories.     PYTHONPATH=src python scripts/run_noise.py
"""
import copy, json, os, time
import numpy as np
from dqc.compiler import Plan
from dqc.cost import evaluate, public
from dqc.ir import from_qasm
from dqc.network import Network
from dqc.noise import NoiseModel, estimate, simulate_fidelity
from dqc.optimizer import baseline, optimise

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NOISE = {"ebit_fidelity": 0.97, "t_mem": 200.0, "p2": 0.002}
W_NOISE = 50.0
CASES = [("qft_8", "net_2x5_all"), ("qv_8", "net_2x5_all"), ("rcp_10", "net_3x4_all"),
         ("qaoa_10", "net_3x4_all"), ("qv_10", "net_3x4_all"), ("clustered_10", "net_2x5_all")]
rows = []
for name, netname in CASES:
    circ = from_qasm(f"{ROOT}/benchmarks/circuits/{name}.qasm")
    d = json.load(open(f"{ROOT}/configs/{netname}.json"))
    d_blind = copy.deepcopy(d); d_blind["noise"] = NOISE
    d_aware = copy.deepcopy(d_blind); d_aware["weights"]["noise"] = W_NOISE
    net_b, net_a = Network.from_dict(d_blind), Network.from_dict(d_aware)
    nm = NoiseModel(**NOISE)
    saved = json.load(open(f"{ROOT}/results/instances/{name}/result.json"))["stages"]
    plans = {"baseline": (Plan.from_dict(saved["baseline"]["plan"]), dict(packing=False, choice="first")),
             "optimised (noise-blind)": (Plan.from_dict(saved["optimised"]["plan"]), {})}
    t = time.time()
    pa, ra, _ = optimise(circ, net_a, budget=800, seed=0)
    plans["optimised (noise-aware)"] = (pa, {})
    for label, (plan, kw) in plans.items():
        r = evaluate(circ, net_b, plan, check=True, **kw)
        sim = simulate_fidelity(r["_prog"], r["_sched"], net_b, circ, nm, trajectories=160, seed=11)
        row = {"instance": name, "plan": label, "cost_no_noise_term": r["cost"], "ebits": r["ebits"],
               "makespan": r["makespan"], "messages": r["messages"], "n_cuts": r["n_cuts"],
               "sampling_overhead": r["sampling_overhead"], "F_est": r["F_est"], "F_est_avg": r["F_est_avg"],
               **sim, "valid": r["feasible"], "plan_dict": plan.to_dict()}
        rows.append(row)
        print(f"{name:13s} {label:24s} ebits={r['ebits']:3d} cuts={r['n_cuts']} makespan={r['makespan']:6.1f} "
              f"F_est={r['F_est']:.3f} F_avg={r['F_est_avg']:.3f} F_sim={sim['F_sim']:.3f}±{sim['F_sim_stderr']:.3f}", flush=True)
json.dump({"noise": NOISE, "w_noise": W_NOISE, "rows": rows}, open(f"{ROOT}/results/noise.json", "w"), indent=1, default=float)
