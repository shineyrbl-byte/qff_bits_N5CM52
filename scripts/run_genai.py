"""GenAI loop + ablation (same instances, network, weights, evaluator and evaluation budget).

Conditions per instance and SA seed s in {0,1,2}:
  noGenAI      : heuristic seeds + greedy cuts + simulated annealing, budget B evaluations
  GenAI+SA     : same pipeline with the LLM's valid proposals added to the seed pool; the
                 evaluations spent checking LLM proposals count against the same budget B
  GenAI-only   : best valid LLM proposal, no further search
  SA<-static   : annealing from the static KL plan only (no heuristic seeds)
  SA<-LLM      : annealing from the best LLM plan only  (isolates the value of the LLM seed)

    PYTHONPATH=src python scripts/run_genai.py [--only qft_8] [--workers 3]
Re-running uses cached LLM responses (results/llm_cache); set DQC_LLM_OFFLINE=1 to forbid new calls.
"""
import argparse
import json
import os
import time
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from dqc.compiler import Plan
from dqc.cost import evaluate
from dqc.genai import genai_loop
from dqc.ir import from_qasm
from dqc.network import Network
from dqc.optimizer import Tracker, anneal, greedy_cuts, optimise, seed_plans
from dqc.partition import static_plan

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SEEDS = (0, 1, 2)


def evals_to_reach(trace, target):
    for ev, best, _ in trace:
        if best <= target * (1 + 1e-3):
            return ev
    return None


def sa_from(circ, net, plan, budget, seed):
    tr = Tracker(circ, net)
    p = greedy_cuts(tr, plan)
    anneal(tr, tr.best_plan, iters=max(budget - tr.evals, 0), seed=seed)
    return tr


def run(entry, budget, rounds, k):
    circ = from_qasm(os.path.join(ROOT, entry["circuit"]))
    net = Network.from_json(os.path.join(ROOT, entry["network"]))
    logs = []
    log = lambda m: (logs.append(m), print(f"[{circ.name}] {m}", flush=True))
    # reference given to the LLM = best deterministic heuristic seed (no annealing)
    tr = Tracker(circ, net)
    ref = min(seed_plans(circ, net), key=lambda p: tr(p)["cost"])
    t0 = time.time()
    g = genai_loop(circ, net, ref, rounds=rounds, k=k, n_slices=4, log=log)
    genai_wall = time.time() - t0
    out = {"instance": circ.name, "network": net.name, "budget": budget, "rounds": rounds, "k": k,
           "reference_cost": g["ref_cost"], "genai_only_cost": g["best_llm_cost"], "llm_time_s": g["llm_time_s"],
           "genai_wall_s": genai_wall, "llm_evals": g["evals"], "model": g["model"],
           "proposals": g["proposals"], "n_valid": sum(1 for p in g["proposals"] if p.get("valid")),
           "n_proposals": len(g["proposals"]), "runs": {}}
    llm_plans = g["valid_plans"]
    best_llm = Plan.from_dict(g["best_llm_plan"]) if g["best_llm_plan"] else None
    for s in SEEDS:
        r = {}
        t = time.time(); _, fa, ta = optimise(circ, net, budget=budget, seed=s); r["noGenAI"] = (fa, ta, time.time() - t)
        t = time.time(); _, fc, tc = optimise(circ, net, budget=max(budget - g["evals"], 0), seed=s, extra_seeds=llm_plans)
        r["GenAI+SA"] = (fc, tc, time.time() - t)
        t = time.time(); ts = sa_from(circ, net, static_plan(circ, net), budget, s); r["SA<-static"] = (None, ts, time.time() - t)
        if best_llm is not None:
            t = time.time(); tl = sa_from(circ, net, best_llm, max(budget - g["evals"], 0), s); r["SA<-LLM"] = (None, tl, time.time() - t)
        target = min(x[1].best for x in r.values())
        out["runs"][s] = {name: {"cost": float(trk.best), "evals": trk.evals, "time_s": wall,
                                 "evals_to_best_overall": evals_to_reach(trk.trace, target),
                                 "trace": [(e, float(b)) for e, b, _ in trk.trace[::max(1, len(trk.trace) // 150)]],
                                 "valid": bool(f["feasible"]) if f is not None else True}
                          for name, (f, trk, wall) in r.items()}
        log("seed %d: " % s + ", ".join(f"{n}={v['cost']:.3f}" for n, v in out["runs"][s].items()))
    out["log"] = logs
    outdir = os.path.join(ROOT, "results", "genai" + (f"_{os.environ['DQC_LLM_MODEL']}" if os.environ.get("DQC_LLM_MODEL", "sonnet") != "sonnet" else ""))
    os.makedirs(outdir, exist_ok=True)
    json.dump(out, open(os.path.join(outdir, f"{circ.name}.json"), "w"), indent=1, default=float)
    return circ.name


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    ap.add_argument("--budget", type=int, default=300)
    ap.add_argument("--rounds", type=int, default=3)
    ap.add_argument("--k", type=int, default=4)
    ap.add_argument("--workers", type=int, default=3)
    a = ap.parse_args()
    suite = json.load(open(os.path.join(ROOT, "benchmarks/suite.json")))
    only = set(filter(None, a.only.split(",")))
    todo = [e for e in suite if not only or os.path.basename(e["circuit"])[:-5] in only]
    with ProcessPoolExecutor(a.workers) as ex:
        for name in ex.map(run, todo, [a.budget] * len(todo), [a.rounds] * len(todo), [a.k] * len(todo)):
            print("done", name, flush=True)
