"""GenAI proposal loop: an LLM proposes time-sliced assignments + cut sets; every proposal
is parsed into a structured Plan, checked by the deterministic validator, scored by the real
compiler/scheduler, and the feedback is returned to the LLM for the next round.

What the LLM contributes: *candidate plans only* (slice boundaries, the qubit->QPU table per
slice, and which non-local gates to cut).  Gate packing, scheduling, cost evaluation and
validation are deterministic code.  Responses are cached (results/llm_cache) so every
experiment can be reproduced without new LLM calls.

Backends: Anthropic SDK if ANTHROPIC_API_KEY is set, else the local `claude` CLI.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import time

import numpy as np

from .compiler import Plan
from .cost import evaluate
from .cutting import gamma
from .partition import slice_bounds

CACHE = os.path.join(os.path.dirname(__file__), "..", "..", "results", "llm_cache")
MODEL = os.environ.get("DQC_LLM_MODEL", "sonnet")

SYSTEM = """You are an expert distributed-quantum-computing compiler engineer. You assign the
logical qubits of a circuit to QPUs (time-sliced), choosing which non-local gates to cover by
gate cutting, to minimise a weighted cost. Reply with ONE JSON object and nothing else."""


# ------------------------------------------------------------------ LLM backends
def _call_llm(prompt: str) -> tuple[str, dict]:
    key = hashlib.sha256((MODEL + SYSTEM + prompt).encode()).hexdigest()[:24]
    os.makedirs(CACHE, exist_ok=True)
    path = os.path.join(CACHE, f"{key}.json")
    if os.path.exists(path):
        with open(path) as f:
            d = json.load(f)
        return d["text"], {"cached": True, "latency_s": d.get("latency_s", 0), "model": d.get("model")}
    if os.environ.get("DQC_LLM_OFFLINE"):
        raise RuntimeError("LLM response not cached and DQC_LLM_OFFLINE is set")
    t0 = time.time()
    if os.environ.get("ANTHROPIC_API_KEY"):
        import anthropic
        model = os.environ.get("DQC_LLM_API_MODEL", "claude-sonnet-5-5")
        msg = anthropic.Anthropic().messages.create(model=model, max_tokens=8000, system=SYSTEM,
                                                    messages=[{"role": "user", "content": prompt}])
        text = "".join(b.text for b in msg.content if b.type == "text")
        used = model
    else:
        import fcntl
        with open(os.path.join(CACHE, ".lock"), "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)          # one CLI call at a time across workers
            t0 = time.time()
            err = ""
            for attempt in range(4):
                r = subprocess.run(["claude", "-p", "--model", MODEL, "--output-format", "json",
                                    "--append-system-prompt", SYSTEM],
                                   input=prompt, capture_output=True, text=True, timeout=900, cwd="/tmp")
                try:
                    out = json.loads(r.stdout)
                except json.JSONDecodeError:
                    out = {}
                if r.returncode == 0 and not out.get("is_error") and out.get("result"):
                    break
                err = (r.stderr or "")[:300] + " | " + (r.stdout or "")[:300]
                time.sleep(20 * (attempt + 1))
            else:
                raise RuntimeError(f"claude CLI failed after retries: {err}")
        text = out.get("result", "")
        used = next(iter(out.get("modelUsage", {}) or {MODEL: 0}))
    lat = time.time() - t0
    with open(path, "w") as f:
        json.dump({"model": used, "prompt": prompt, "text": text, "latency_s": lat}, f, indent=1)
    return text, {"cached": False, "latency_s": lat, "model": used}


def _extract_json(text: str):
    m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.S)
    raw = m.group(1) if m else text[text.find("{"): text.rfind("}") + 1]
    return json.loads(raw)


# ------------------------------------------------------------------ prompt
def summarise(circ, net, bounds, ref_plan, ref_res):
    lines = []
    lines.append(f"NETWORK '{net.name}': {net.k} QPUs")
    for i, q in enumerate(net.qpus):
        lines.append(f"  QPU {i}: data_capacity={q.data_capacity}, comm_capacity={q.comm_capacity}")
    lines.append("  links (e-bit generation time in us): " + ", ".join(
        f"{l.a}-{l.b}:{1 / l.ebit_rate:.1f}" for l in net.links))
    hops = [[net.hops(a, b) for b in range(net.k)] for a in range(net.k)]
    lines.append(f"  hops matrix (e-bits per remote interaction): {hops}")
    d, w = net.durations, net.weights
    lines.append(f"  durations us: 1q={d.single_qubit} 2q={d.two_qubit} meas={d.measure} reset={d.reset} "
                 f"classical_msg={d.classical_latency}")
    lines.append(f"COST C = {w.ebit}*N_ebit + {w.sampling}*O_sampling + {w.makespan}*T_makespan_us + "
                 f"{w.messages}*N_messages ; max_cuts={net.max_cuts}")
    lines.append("""RULES OF THE COMPILER (deterministic, applied to your plan):
  * A CP gate between qubits on different QPUs is gate-teleported: 1 e-bit per hop + 2 messages.
    GATE PACKING: once qubit c has a cat-entangled copy on QPU R, every further CP between c and
    any qubit on R reuses it for free, until c gets a non-diagonal gate (H, RX, SX, U...) or the
    slice ends. So grouping a qubit's partners of one 'diagonal run' on the same QPU is cheap.
  * Changing a qubit's QPU between consecutive slices = state teleportation (1 e-bit per hop,
    1 message, plus a local SWAP). Reassignment is NOT free.
  * A cut CP(theta) costs no e-bit but multiplies sampling by gamma^2, gamma=1+2|sin(theta/2)|;
    O_sampling = prod(gamma^2) - 1. Only small-angle gates are worth cutting.
  * Each slice must respect data_capacity of every QPU.""")
    lines.append(f"CIRCUIT '{circ.name}': {circ.n} logical qubits, {circ.n_layers} layers, "
                 f"{len(circ.two_qubit_ops)} CP gates.")
    lines.append(f"DEFAULT SLICES (layer boundaries): {bounds}  -> {len(bounds) - 1} slices. You may instead give "
                 f"your own 'bounds' (strictly increasing, first 0, last {circ.n_layers}, at most 8 slices).")
    for s in range(len(bounds) - 1):
        lo, hi = bounds[s], bounds[s + 1]
        inter = {}
        for o in circ.two_qubit_ops:
            if lo <= o.layer < hi:
                k = tuple(sorted(o.qubits))
                inter.setdefault(k, []).append(o)
        items = ", ".join(f"{a}-{b}x{len(v)}" for (a, b), v in sorted(inter.items()))
        lines.append(f"  slice {s} (layers {lo}-{hi - 1}) interactions: {items}")
        # diagonal runs (packing opportunities)
        runs = _diag_runs(circ, lo, hi)
        if runs:
            lines.append("    packable runs (qubit: partners in one diagonal run): " +
                         "; ".join(f"q{q}:{sorted(set(p))}" for q, p in runs if len(set(p)) >= 2))
    cheap = sorted(circ.two_qubit_ops, key=lambda o: abs(o.theta))[:20]
    lines.append("CHEAPEST GATES TO CUT (op_id: qubits, gamma^2): " + ", ".join(
        f"{o.idx}:({o.qubits[0]},{o.qubits[1]}) {gamma(o.theta) ** 2:.2f}" for o in cheap))
    lines.append(f"REFERENCE PLAN (deterministic heuristic) assign={ref_plan.assign.tolist()} "
                 f"bounds={ref_plan.bounds} cuts={sorted(ref_plan.cuts)} -> {_fmt(ref_res)}")
    return "\n".join(lines)


def _diag_runs(circ, lo, hi):
    runs = []
    per_q = {q: [] for q in range(circ.n)}
    for o in sorted(circ.ops, key=lambda o: (o.layer, o.idx)):
        if not (lo <= o.layer < hi):
            continue
        for q in o.qubits:
            per_q[q].append(o)
    for q, lst in per_q.items():
        cur = []
        for o in lst:
            if not o.diagonal:
                if cur:
                    runs.append((q, cur))
                cur = []
            elif o.is_2q:
                cur.append(o.qubits[0] if o.qubits[1] == q else o.qubits[1])
        if cur:
            runs.append((q, cur))
    return runs


def _fmt(r):
    if not r.get("feasible"):
        return f"INVALID: {r.get('reason') or r.get('violations')}"
    return (f"cost={r['cost']:.3f} (ebits={r['ebits']}, O_sampling={r['sampling_overhead']:.3f}, "
            f"makespan={r['makespan']:.2f}us, messages={r['messages']}, cuts={r['n_cuts']}, "
            f"state_teleports={r['state_teleports']})")


INSTRUCTIONS = """TASK: propose {k} candidate plans that beat the reference cost. Make them use DIFFERENT
strategies (e.g. a static layout chosen for packing, a layout that migrates a few qubits between
slices, a plan that cuts the cheapest remote gates, a different grouping of qubits); do not
return near-copies of each other or of the reference. Reason about the packable runs: a qubit
whose diagonal-run partners all sit on ONE remote QPU costs a single e-bit for the whole run.
Return JSON exactly of the form:
{{"candidates": [{{"bounds": [optional, default slices], "assign": [[QPU of q0..q{nm1}] for each slice],
                  "cuts": [op_id, ...], "rationale": "<= 25 words"}}, ...]}}
Each assign row has length {n}; one row per slice; QPU indices 0..{km1}; per-row counts must respect data capacities."""


def parse_candidate(c, circ, net, bounds):
    """Structured conversion + static checks. Returns (Plan, None) or (None, error)."""
    if c.get("bounds"):
        try:
            b = [int(x) for x in c["bounds"]]
        except Exception as e:  # noqa: BLE001
            return None, f"bounds not integers ({e})"
        if b[0] != 0 or b[-1] != circ.n_layers or any(x >= y for x, y in zip(b, b[1:])) or len(b) > 9:
            return None, f"bounds must be strictly increasing from 0 to {circ.n_layers}, <= 8 slices"
        bounds = b
    try:
        A = np.array(c["assign"], dtype=int)
    except Exception as e:  # noqa: BLE001
        return None, f"assign not an integer table ({e})"
    if A.ndim != 2 or A.shape != (len(bounds) - 1, circ.n):
        return None, f"assign shape {A.shape} != {(len(bounds) - 1, circ.n)}"
    if A.min() < 0 or A.max() >= net.k:
        return None, "QPU index out of range"
    for s, row in enumerate(A):
        cnt = np.bincount(row, minlength=net.k)
        for p, v in enumerate(cnt):
            if v > net.qpus[p].data_capacity:
                return None, f"slice {s}: QPU {p} gets {v} qubits > capacity {net.qpus[p].data_capacity}"
    cuts = c.get("cuts", []) or []
    ids = {o.idx for o in circ.two_qubit_ops}
    if any(int(x) not in ids for x in cuts):
        return None, "cut refers to an op_id that is not a CP gate"
    if len(cuts) > net.max_cuts:
        return None, f"too many cuts ({len(cuts)} > {net.max_cuts})"
    return Plan(list(bounds), A, frozenset(int(x) for x in cuts), "llm"), None


def genai_loop(circ, net, ref_plan, rounds=3, k=4, n_slices=4, log=print):
    """Propose -> validate -> evaluate -> feedback.  Returns dict with all proposals."""
    from .optimizer import finer
    if ref_plan.n_slices >= 2:
        bounds = list(ref_plan.bounds)
    else:
        bounds = slice_bounds(circ, n_slices)
        ref_plan = finer(ref_plan, circ, n_slices)    # same slices as offered to the LLM
    ref_res = evaluate(circ, net, ref_plan, check=True)
    base = summarise(circ, net, bounds, ref_plan, ref_res)
    instr = INSTRUCTIONS.format(k=k, S=len(bounds) - 1, n=circ.n, nm1=circ.n - 1, km1=net.k - 1)
    history, proposals = [], []
    best = (ref_res["cost"], None)
    llm_time, evals = 0.0, 0
    for rnd in range(rounds):
        prompt = base + "\n\n"
        if history:
            prompt += "FEEDBACK FROM THE VALIDATOR / COST EVALUATOR ON YOUR EARLIER PROPOSALS:\n"
            prompt += "\n".join(history[-12:]) + "\n"
            prompt += f"Best valid cost so far: {best[0]:.3f}. Improve on it; avoid repeating invalid moves.\n\n"
        prompt += instr
        try:
            text, info = _call_llm(prompt)
        except Exception as e:  # noqa: BLE001
            log(f"  [genai] round {rnd}: LLM call failed: {e}")
            break
        llm_time += info["latency_s"]
        try:
            cands = _extract_json(text)["candidates"]
        except Exception as e:  # noqa: BLE001
            history.append(f"round {rnd}: response was not valid JSON ({e}); reply with JSON only")
            proposals.append({"round": rnd, "valid": False, "error": "unparseable response"})
            continue
        for j, c in enumerate(cands):
            plan, err = parse_candidate(c, circ, net, bounds)
            entry = {"round": rnd, "index": j, "rationale": c.get("rationale", "")[:200]}
            if plan is None:
                entry.update(valid=False, error=err)
                history.append(f"r{rnd}c{j}: REJECTED by validator: {err}")
            else:
                r = evaluate(circ, net, plan, check=True)
                evals += 1
                entry.update(valid=bool(r["feasible"]), plan=plan.to_dict(),
                             cost=r["cost"] if r["feasible"] else None,
                             error=None if r["feasible"] else (r.get("reason") or r.get("violations")))
                if r["feasible"]:
                    entry["breakdown"] = {k2: r[k2] for k2 in ("ebits", "sampling_overhead", "makespan", "messages", "n_cuts", "state_teleports")}
                    if r["cost"] < best[0]:
                        best = (r["cost"], plan)
                history.append(f"r{rnd}c{j}: assign={plan.assign.tolist()} cuts={sorted(plan.cuts)} -> {_fmt(r)}")
            proposals.append(entry)
        n_valid = sum(1 for p in proposals if p["round"] == rnd and p.get("valid"))
        src = "cached" if info["cached"] else f"{info['latency_s']:.0f}s"
        log(f"  [genai] round {rnd}: {n_valid}/{len(cands)} valid, best={best[0]:.3f} "
            f"(ref {ref_res['cost']:.3f}), {src}")
    valid = [p for p in proposals if p.get("valid")]
    valid_plans = [Plan.from_dict(p["plan"]) for p in valid]
    best_llm = min(valid, key=lambda p: p["cost"]) if valid else None
    return {"proposals": proposals, "best_cost": best[0], "best_plan": best[1].to_dict() if best[1] else None,
            "ref_cost": ref_res["cost"], "llm_time_s": llm_time, "evals": evals, "valid_plans": valid_plans,
            "bounds": bounds, "model": MODEL,
            "best_llm_plan": best_llm["plan"] if best_llm else None,
            "best_llm_cost": best_llm["cost"] if best_llm else None}
