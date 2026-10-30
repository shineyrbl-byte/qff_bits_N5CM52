"""Scaling study (cost metrics only, no simulation): baseline vs optimiser as width grows.

    PYTHONPATH=src python scripts/run_scaling.py
"""
import json
import math
import os
import time

from dqc import benchmarks as B
from dqc.network import make_network
from dqc.optimizer import baseline, optimise

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
rows = []
for fam, gen in (("qft", lambda n: B.qft(n, seed=n)), ("rcp", lambda n: B.random_cp_fraction(n, depth=6, seed=n)),
                 ("qaoa", lambda n: B.qaoa(n, p=2, seed=n))):
    for n in (8, 12, 16, 20, 24):
        circ = gen(n)
        k = max(2, math.ceil(n / 5))
        net = make_network(f"{k}x5_all", k, 5)
        t = time.time(); _, br = baseline(circ, net); tb = time.time() - t
        t = time.time(); _, orr, tr = optimise(circ, net, budget=500, seed=0); to = time.time() - t
        row = {"family": fam, "n": n, "qpus": k, "two_qubit_gates": len(circ.two_qubit_ops),
               "baseline": {x: br[x] for x in ("cost", "ebits", "messages", "makespan", "ebits_per_2q_gate")},
               "optimised": {x: orr[x] for x in ("cost", "ebits", "messages", "makespan", "ebits_per_2q_gate",
                                                  "sampling_overhead", "n_cuts", "state_teleports")},
               "optimised_valid": orr["feasible"], "opt_time_s": to, "eval_ms_mean": 1e3 * to / tr.evals}
        rows.append(row)
        print(f"{fam:5s} n={n:2d} k={k} 2q={row['two_qubit_gates']:3d} base cost={br['cost']:7.2f} ebits={br['ebits']:3d} | "
              f"opt cost={orr['cost']:7.2f} ebits={orr['ebits']:3d} valid={orr['feasible']} [{to:.1f}s]", flush=True)
json.dump(rows, open(os.path.join(ROOT, "results/scaling.json"), "w"), indent=1, default=float)
