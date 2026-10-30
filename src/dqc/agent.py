"""Interleaved optimisation agent (GenAI v2).

The search alternates annealing phases with *kicks*: alternative plans injected between
phases.  The kick source is the ablated variable; everything else (instances, network,
weights, evaluator, evaluation budget, annealing schedule, seeds) is identical:

    kick="none"   : the same annealing phases, continuing from the best plan (no kicks)
    kick="random" : k plans made by applying 6-12 random moves to the current best plan
    kick="llm"    : k plans proposed by the LLM, which sees the annealer's CURRENT best plan,
                    how each of its remote gates is covered (packed groups, migrations, cuts),
                    and the validator's feedback on its earlier proposals

After each kick, half of the next phase anneals from the best kick plan and half from the
incumbent, so a kick can only help if it leads somewhere better.  Every kick plan is
validated and scored by the real compiler and counts against the budget.
"""
from __future__ import annotations

import numpy as np

from .compiler import Plan
from .cost import evaluate
from .genai import SYSTEM, _call_llm, _extract_json, _fmt, parse_candidate, summarise  # noqa: F401
from .optimizer import Tracker, anneal, greedy_cuts, random_move, seed_plans


def coverage_summary(circ, net, plan):
    """How the compiled plan covers its remote interactions (the LLM's feedback signal)."""
    r = evaluate(circ, net, plan)
    if not r["feasible"]:
        return f"INVALID: {r['reason']}"
    lines = []
    for c in r["_prog"].comm_plan:
        if c["type"] == "gate_teleport":
            lines.append(f"  e-bit group {c['id']}: control q{c['control']} QPU{c['from_qpu']}->QPU{c['to_qpu']} "
                         f"covers {len(c['gates'])} gate(s), {c['ebits']} e-bit(s)")
        elif c["type"] == "state_teleport":
            lines.append(f"  migration {c['id']}: q{c['qubit']} QPU{c['from_qpu']}->QPU{c['to_qpu']} ({c['ebits']} e-bit)")
        else:
            lines.append(f"  cut {c['id']}: op {c['op']} gamma^2={c['gamma'] ** 2:.2f}")
    single = sum(1 for c in r["_prog"].comm_plan if c["type"] == "gate_teleport" and len(c["gates"]) == 1)
    lines.append(f"  -> {single} groups cover only ONE gate (the most wasteful e-bits)")
    return "\n".join(lines)


AGENT_TASK = """TASK: the annealer is stuck at the CURRENT BEST plan above. Propose {k} plans that could beat it.
Use the coverage report: groups covering only one gate waste an e-bit; a migration that makes a
whole diagonal run local, re-timing a migration to another slice, or moving a group of qubits
together are moves a local search rarely finds. Keep the CURRENT BEST's slice bounds unless
you deliberately change them. Make the {k} plans different from each other.
Return JSON exactly of the form:
{{"candidates": [{{"bounds": [optional], "assign": [[QPU of q0..q{nm1}] for each slice],
                  "cuts": [op_id, ...], "rationale": "<= 25 words"}}, ...]}}
Each assign row has length {n}; one row per slice; QPU indices 0..{km1}; per-row counts must respect data capacities."""


def _llm_kicks(circ, net, best_plan, best_res, history, k, log):
    base = summarise(circ, net, list(best_plan.bounds), best_plan, best_res)
    base = base.replace("REFERENCE PLAN (deterministic heuristic)", "CURRENT BEST plan (from simulated annealing)")
    prompt = base + "\n\nCOVERAGE OF THE CURRENT BEST PLAN:\n" + coverage_summary(circ, net, best_plan) + "\n\n"
    if history:
        prompt += "YOUR EARLIER PROPOSALS (validator / evaluator feedback):\n" + "\n".join(history[-12:]) + "\n\n"
    prompt += AGENT_TASK.format(k=k, n=circ.n, nm1=circ.n - 1, km1=net.k - 1)
    try:
        text, info = _call_llm(prompt)
        cands = _extract_json(text)["candidates"]
    except Exception as e:  # noqa: BLE001
        log(f"    LLM failed: {e}")
        return [], [], 0.0
    plans, errs = [], []
    for c in cands:
        p, err = parse_candidate(c, circ, net, list(best_plan.bounds))
        if p is None:
            errs.append(err)
        else:
            p.source = "llm"
            plans.append((p, c.get("rationale", "")[:160]))
    return plans, errs, info["latency_s"]


def _random_kicks(circ, net, best_plan, k, rng):
    out = []
    for _ in range(k):
        p = best_plan
        for _ in range(int(rng.integers(6, 13))):
            p = random_move(p, circ, net, rng)
        p.source = "random"
        out.append((p, "random kick"))
    return out


def run_agent(circ, net, budget=400, rounds=3, k=4, seed=0, kick="llm", log=print):
    track = Tracker(circ, net)
    rng = np.random.default_rng(1000 + seed)
    start = min(seed_plans(circ, net), key=lambda p: track(p)["cost"])
    start = greedy_cuts(track, start)
    phase = max((budget - track.evals - rounds * k) // (rounds + 1), 10)
    anneal(track, track.best_plan, iters=phase, seed=seed)
    history, record, llm_time = [], [], 0.0
    for r in range(rounds):
        best_plan = track.best_plan
        best_res = evaluate(circ, net, best_plan, check=True)
        if kick == "llm":
            plans, errs, lat = _llm_kicks(circ, net, best_plan, best_res, history, k, log)
            llm_time += lat
            for e in errs:
                history.append(f"round {r}: REJECTED by validator: {e}")
                record.append({"round": r, "valid": False, "error": e})
        elif kick == "random":
            plans = _random_kicks(circ, net, best_plan, k, rng)
        else:
            plans = []
        kick_best = None
        for p, why in plans:
            res = track(p)
            ok = res["feasible"]
            record.append({"round": r, "valid": ok, "cost": res["cost"] if ok else None,
                           "beat_incumbent": bool(ok and res["cost"] < best_res["cost"] - 1e-9),
                           "rationale": why, "plan": p.to_dict()})
            history.append(f"round {r}: assign={p.assign.tolist()} cuts={sorted(p.cuts)} -> {_fmt(res)}")
            if ok and (kick_best is None or res["cost"] < kick_best[0]):
                kick_best = (res["cost"], p)
        left = budget - track.evals
        this_phase = phase if r < rounds - 1 else left
        if kick_best is not None:
            anneal(track, kick_best[1], iters=max(this_phase // 2, 0), seed=seed + 17 * (r + 1))
            anneal(track, track.best_plan, iters=max(min(this_phase - this_phase // 2, budget - track.evals), 0),
                   seed=seed + 31 * (r + 1))
        else:
            anneal(track, track.best_plan, iters=max(min(this_phase, budget - track.evals), 0), seed=seed + 31 * (r + 1))
        log(f"    [{kick}] round {r}: best={track.best:.3f} evals={track.evals}")
    final = evaluate(circ, net, track.best_plan, check=True)
    return {"kick": kick, "seed": seed, "cost": float(track.best), "evals": track.evals,
            "valid": bool(final["feasible"]), "plan": track.best_plan.to_dict(),
            "trace": [(e, float(b)) for e, b, _ in track.trace[::max(1, len(track.trace) // 150)]],
            "kicks": record, "llm_time_s": llm_time,
            "kicks_beating_incumbent": sum(1 for x in record if x.get("beat_incumbent"))}
