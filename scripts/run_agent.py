"""GenAI v2 ablation: interleaved annealing + kicks, kick source = none | random | llm.

    PYTHONPATH=src python scripts/run_agent.py [--only qft_8] [--seeds 0,1] [--budget 400]
Same instances, network, weights, evaluator, budget, annealing schedule and seeds for all three.
"""
import argparse, json, os
from concurrent.futures import ProcessPoolExecutor
from dqc.agent import run_agent
from dqc.ir import from_qasm
from dqc.network import Network

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def one(entry, seeds, budget, rounds, k):
    circ = from_qasm(os.path.join(ROOT, entry["circuit"]))
    net = Network.from_json(os.path.join(ROOT, entry["network"]))
    log = lambda m: print(f"[{circ.name}] {m}", flush=True)
    out = {"instance": circ.name, "network": net.name, "budget": budget, "rounds": rounds, "k": k, "runs": []}
    for s in seeds:
        for kick in (os.environ.get("DQC_AGENT_KICKS", "none,random,llm").split(",")):
            r = run_agent(circ, net, budget=budget, rounds=rounds, k=k, seed=s, kick=kick, log=log)
            out["runs"].append(r)
            log(f"seed {s} {kick:6s} cost={r['cost']:.3f} valid={r['valid']} kicks_beating_incumbent={r['kicks_beating_incumbent']}")
    model = os.environ.get("DQC_LLM_MODEL", "sonnet")
    outdir = os.path.join(ROOT, "results", "agent" + ("" if model == "sonnet" else f"_{model}"))
    os.makedirs(outdir, exist_ok=True)
    json.dump(out, open(os.path.join(outdir, f"{circ.name}.json"), "w"), indent=1, default=float)
    return circ.name


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    ap.add_argument("--seeds", default="0,1")
    ap.add_argument("--budget", type=int, default=400)
    ap.add_argument("--rounds", type=int, default=3)
    ap.add_argument("--k", type=int, default=4)
    ap.add_argument("--workers", type=int, default=3)
    a = ap.parse_args()
    suite = json.load(open(os.path.join(ROOT, "benchmarks/suite.json")))
    only = set(filter(None, a.only.split(",")))
    todo = [e for e in suite if not only or os.path.basename(e["circuit"])[:-5] in only]
    seeds = [int(x) for x in a.seeds.split(",")]
    with ProcessPoolExecutor(a.workers) as ex:
        for nm in ex.map(one, todo, [seeds] * len(todo), [a.budget] * len(todo), [a.rounds] * len(todo), [a.k] * len(todo)):
            print("done", nm, flush=True)
