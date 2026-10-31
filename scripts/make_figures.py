"""Reproduce every figure and table from saved results (no simulation, no LLM calls).

    PYTHONPATH=src python scripts/make_figures.py
"""
import glob
import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIG = os.path.join(ROOT, "figures")
os.makedirs(FIG, exist_ok=True)

# validated reference palette (light mode), fixed slot order
S = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100"]
INK, INK2, GRID, SURF = "#0b0b0b", "#52514e", "#e4e3df", "#fcfcfb"
plt.rcParams.update({
    "figure.facecolor": SURF, "axes.facecolor": SURF, "savefig.facecolor": SURF,
    "axes.edgecolor": GRID, "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2,
    "text.color": INK, "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "axes.grid.axis": "y", "grid.color": GRID, "grid.linewidth": 0.8,
    "font.size": 9, "axes.titlesize": 10, "axes.titleweight": "bold", "legend.frameon": False,
    "lines.linewidth": 2,
})
ORDER = ["qft_8", "qft_12", "qv_8", "qv_10", "qaoa_10", "qaoa_12", "rcp_10", "rcp_14", "clustered_10"]
STAGES = ["baseline", "static+packing", "time-sliced+packing", "optimised"]


def load_summary():
    return json.load(open(os.path.join(ROOT, "results/summary.json")))


def fig_stages(summ):
    names = [n for n in ORDER if n in summ]
    x = np.arange(len(names))
    w = 0.2
    fig, ax = plt.subplots(figsize=(9, 3.4))
    for i, st in enumerate(STAGES):
        vals = [summ[n]["stages"][st]["cost"] / summ[n]["stages"]["baseline"]["cost"] for n in names]
        ax.bar(x + (i - 1.5) * w, vals, w - 0.03, color=S[i], label=st, zorder=3)
    ax.set_xticks(x, names)
    ax.set_ylabel("cost C relative to baseline")
    ax.set_ylim(0, 1.15)
    ax.set_title("Weighted cost of each compiler stage relative to the static baseline (same weights and network)", loc="left")
    ax.legend(ncol=4, loc="upper left", bbox_to_anchor=(0, 1.0))
    fig.tight_layout()
    fig.savefig(f"{FIG}/cost_by_stage.png", dpi=170)
    plt.close(fig)


def fig_ebits(summ):
    names = [n for n in ORDER if n in summ]
    x = np.arange(len(names))
    fig, ax = plt.subplots(figsize=(9, 3.2))
    for i, (st, lab) in enumerate((("baseline", "static baseline"), ("optimised", "optimised"))):
        vals = [summ[n]["stages"][st]["ebits_per_2q_gate"] for n in names]
        ax.bar(x + (i - 0.5) * 0.36, vals, 0.33, color=S[i], label=lab, zorder=3)
        for xi, v in zip(x, vals):
            ax.text(xi + (i - 0.5) * 0.36, v + 0.01, f"{v:.2f}", ha="center", va="bottom", fontsize=7, color=INK2)
    ax.set_xticks(x, names)
    ax.set_ylabel("e-bits per original 2-qubit gate")
    ax.set_title("E-bit consumption per two-qubit gate", loc="left")
    ax.legend(loc="upper right")
    fig.tight_layout()
    fig.savefig(f"{FIG}/ebits_per_gate.png", dpi=170)
    plt.close(fig)


def fig_scaling():
    p = os.path.join(ROOT, "results/scaling.json")
    if not os.path.exists(p):
        return
    rows = json.load(open(p))
    fams = ["qft", "rcp", "qaoa"]
    fig, axs = plt.subplots(1, 3, figsize=(9, 2.8), sharey=False)
    for ax, f in zip(axs, fams):
        r = [x for x in rows if x["family"] == f]
        n = [x["n"] for x in r]
        ax.plot(n, [x["baseline"]["ebits"] for x in r], color=S[0], marker="o", ms=4, label="static baseline")
        ax.plot(n, [x["optimised"]["ebits"] for x in r], color=S[1], marker="o", ms=4, label="optimised")
        ax.set_title(f.upper(), loc="left")
        ax.set_xlabel("logical qubits n")
        ax.set_xticks(n)
    axs[0].set_ylabel("e-bits consumed")
    axs[0].legend(loc="upper left")
    fig.suptitle("Scaling: ceil(n/5) QPUs with 5 data qubits each, all-to-all links", x=0.01, ha="left", fontweight="bold")
    fig.tight_layout()
    fig.savefig(f"{FIG}/scaling.png", dpi=170)
    plt.close(fig)


GCOND = [("noGenAI", "no GenAI (heuristic seeds + SA)"), ("GenAI+SA", "GenAI proposals + SA"),
         ("SA<-static", "SA from static plan"), ("SA<-LLM", "SA from best LLM plan")]


def load_genai():
    out = {}
    for f in sorted(glob.glob(os.path.join(ROOT, "results/genai/*.json"))):
        d = json.load(open(f))
        out[d["instance"]] = d
    return out


def fig_genai(g):
    names = [n for n in ORDER if n in g]
    if not names:
        return
    cols = 3
    rows = int(np.ceil(len(names) / cols))
    fig, axs = plt.subplots(rows, cols, figsize=(9, 2.4 * rows))
    axs = np.atleast_1d(axs).ravel()
    for ax, n in zip(axs, names):
        run = g[n]["runs"]["0"] if "0" in g[n]["runs"] else g[n]["runs"][0]
        for i, (k, lab) in enumerate(GCOND):
            if k not in run:
                continue
            tr = np.array(run[k]["trace"])
            ax.plot(tr[:, 0], tr[:, 1], color=S[i], label=lab, drawstyle="steps-post")
        if g[n].get("genai_only_cost"):
            ax.axhline(g[n]["genai_only_cost"], color=INK2, lw=1, ls=":", label="best raw LLM proposal")
        ax.set_title(n, loc="left")
        ax.set_xlabel("cost evaluations")
    for ax in axs[len(names):]:
        ax.axis("off")
    axs[0].set_ylabel("best cost so far")
    h, l = axs[0].get_legend_handles_labels()
    fig.legend(h, l, loc="lower center", ncol=3, bbox_to_anchor=(0.5, -0.01))
    fig.suptitle("GenAI ablation (SA seed 0): best-so-far cost vs evaluator calls", x=0.01, ha="left",
                 fontweight="bold")
    fig.tight_layout(rect=(0, 0.07, 1, 1))
    fig.savefig(f"{FIG}/genai_ablation.png", dpi=170)
    plt.close(fig)


def fig_timeline(name="qft_8"):
    p = os.path.join(ROOT, f"results/instances/{name}/timeline.json")
    if not os.path.exists(p):
        return
    tl = json.load(open(p))
    kinds = {"local gate": ("g1", "g2", "swap", "cut"), "e-bit generation": ("ebit",),
             "measure / reset": ("meas", "reset"), "classical message + correction": ("msg", "cond")}
    qpus = sorted({q for r in tl for q in r["qpus"]})
    fig, ax = plt.subplots(figsize=(9, 1.0 + 0.9 * len(qpus)))
    for i, (lab, ks) in enumerate(kinds.items()):
        for r in tl:
            if r["kind"] not in ks:
                continue
            for q in r["qpus"]:
                y = qpus.index(q) + (i - 1.5) * 0.2
                ax.barh(y, r["end"] - r["start"], left=r["start"], height=0.17, color=S[i], zorder=3,
                        label=lab if (q == r["qpus"][0] and r is next(x for x in tl if x["kind"] in ks)) else None)
    ax.set_yticks(range(len(qpus)), [f"QPU {q}" for q in qpus])
    ax.invert_yaxis()
    ax.set_xlabel("time (us)")
    ax.grid(axis="x", color=GRID)
    ax.grid(axis="y", visible=False)
    ax.set_title(f"Scheduled execution of {name} (optimised plan): e-bits pre-generated while QPUs compute",
                 loc="left")
    ax.legend(ncol=4, loc="upper center", bbox_to_anchor=(0.5, -0.35 if len(qpus) < 3 else -0.18))
    fig.tight_layout()
    fig.savefig(f"{FIG}/timeline_{name}.png", dpi=170)
    plt.close(fig)


def tables(summ, g):
    lines = ["| instance | QPUs / network | stage | cost | e-bits | e-bits/2q | messages | makespan (us) | cuts | O_sampling | migrations | peak comm | valid | verified |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for n in [n for n in ORDER if n in summ]:
        s = summ[n]
        for st in STAGES:
            r = s["stages"][st]
            ver = s["verification"].get(st) if st in ("baseline", "optimised") else None
            vtxt = "-" if ver is None else ("pass" if ver["passed"] else "FAIL")
            pc = max(r["peak_comm"].values()) if r.get("peak_comm") else "-"
            lines.append(f"| {n} | {s['network']} | {st} | {r['cost']:.2f} | {r['ebits']} | {r['ebits_per_2q_gate']:.2f} | "
                         f"{r['messages']} | {r['makespan']:.1f} | {r['n_cuts']} | {r['sampling_overhead']:.2f} | "
                         f"{r['state_teleports']} | {pc} | {r['feasible']} | {vtxt} |")
    open(os.path.join(ROOT, "results/table_benchmarks.md"), "w").write("\n".join(lines) + "\n")

    vl = ["| instance | fidelity (min over branches) | wires | shots | TVD | TVD shot-noise floor | parity est. | parity exact | passed |",
          "|---|---|---|---|---|---|---|---|---|"]
    for n in [n for n in ORDER if n in summ]:
        for st in ("baseline", "optimised"):
            v = summ[n]["verification"][st]
            sv, sh = v.get("statevector") or {}, v["shots"]
            pstd = f" ± {sh['parity_std']:.3f}" if "parity_std" in sh else ""
            vl.append(f"| {n} ({st}) | {sv.get('min_fidelity', float('nan')):.9f} | {sv.get('wires', '-')} | {sh['shots']} | "
                      f"{sh['tvd']:.4f} | {sh['tvd_floor_mean']:.4f} | {sh['parity']:.4f}{pstd} | {sh['parity_ref']:.4f} | {v['passed']} |")
    open(os.path.join(ROOT, "results/table_verification.md"), "w").write("\n".join(vl) + "\n")

    gl = ["| instance | LLM proposals valid | reference | best raw LLM | noGenAI (mean of 3 seeds) | GenAI+SA | SA<-static | SA<-LLM | evals to best: noGenAI / GenAI+SA |",
          "|---|---|---|---|---|---|---|---|---|"]
    for n in [n for n in ORDER if n in g]:
        d = g[n]
        runs = d["runs"].values()
        m = lambda k: np.mean([r[k]["cost"] for r in runs if k in r]) if any(k in r for r in runs) else float("nan")
        e = lambda k: np.mean([r[k]["evals_to_best_overall"] or r[k]["evals"] for r in runs if k in r])
        raw = d.get("genai_only_cost")
        gl.append(f"| {n} | {d['n_valid']}/{d['n_proposals']} | {d['reference_cost']:.2f} | "
                  f"{raw if raw is None else f'{raw:.2f}'} | {m('noGenAI'):.2f} | {m('GenAI+SA'):.2f} | "
                  f"{m('SA<-static'):.2f} | {m('SA<-LLM'):.2f} | {e('noGenAI'):.0f} / {e('GenAI+SA'):.0f} |")
    open(os.path.join(ROOT, "results/table_genai.md"), "w").write("\n".join(gl) + "\n")


def fig_noise():
    p = os.path.join(ROOT, "results/noise.json")
    if not os.path.exists(p):
        return
    d = json.load(open(p))
    rows = d["rows"]
    names = list(dict.fromkeys(r["instance"] for r in rows))
    labels = ["baseline", "optimised (noise-blind)", "optimised (noise-aware)"]
    x = np.arange(len(names))
    fig, axs = plt.subplots(1, 2, figsize=(10, 3.4), gridspec_kw={"width_ratios": [2.2, 1]})
    ax = axs[0]
    for i, lab in enumerate(labels):
        vals = [next(r for r in rows if r["instance"] == n and r["plan"] == lab) for n in names]
        ax.bar(x + (i - 1) * 0.27, [v["F_sim"] for v in vals], 0.25, color=S[i], label=lab, zorder=3,
               yerr=[v["F_sim_stderr"] for v in vals], ecolor=INK2, capsize=2, error_kw={"lw": 0.8})
    ax.set_xticks(x, names)
    ax.set_ylabel("simulated logical fidelity")
    ax.set_ylim(0, 1)
    ax.set_title(f"Noisy execution (e-bit F = {d['noise']['ebit_fidelity']}, T = {d['noise']['t_mem']:.0f} us, "
                 f"p2 = {d['noise']['p2']})", loc="left")
    ax.legend(loc="upper left", fontsize=8)
    ax = axs[1]
    for i, lab in enumerate(labels):
        rr = [r for r in rows if r["plan"] == lab]
        ax.scatter([r["F_est_avg"] for r in rr], [r["F_sim"] for r in rr], s=30, color=S[i], zorder=3,
                   edgecolor=SURF, linewidth=1.5)
    ax.plot([0, 1], [0, 1], color=INK2, lw=1, ls=":")
    ax.set_xlim(0, 1); ax.set_ylim(0, 1)
    ax.set_xlabel("estimated from schedule (F_est_avg)")
    ax.set_ylabel("simulated (Aer trajectories)")
    ax.set_title("Estimate vs simulation", loc="left")
    ax.grid(axis="x", color=GRID)
    fig.tight_layout()
    fig.savefig(f"{FIG}/noise.png", dpi=170)
    plt.close(fig)


def fig_hardware():
    pr = os.path.join(ROOT, "results/hardware_ibm_kingston.json")
    pm = os.path.join(ROOT, "results/hardware_fake_kingston.json")
    if not (os.path.exists(pr) and os.path.exists(pm)):
        return
    real, model = json.load(open(pr)), json.load(open(pm))
    names = ["direct", "packed", "unpacked"]
    labels = ["direct\n(not distributed)", "distributed, packed\n(1 e-bit)", "distributed, unpacked\n(3 e-bits)"]
    x = np.arange(3)
    fig, ax = plt.subplots(figsize=(8, 3.4))
    for i, (d, lab) in enumerate(((model, "calibrated device model (fake_kingston)"), (real, "real IBM hardware (ibm_kingston)"))):
        v = [d["versions"][n]["tvd"] for n in names]
        e = [d["versions"][n].get("tvd_std") or 0 for n in names]
        ax.bar(x + (i - 0.5) * 0.36, v, 0.33, color=S[i], label=lab, zorder=3, yerr=e, ecolor=INK2, capsize=2,
               error_kw={"lw": 0.8})
        for xi, vi in zip(x, v):
            ax.text(xi + (i - 0.5) * 0.36, vi + 0.012, f"{vi:.3f}", ha="center", fontsize=8, color=INK2)
    ax.axhline(real["tvd_shot_floor"], color=INK2, lw=1, ls=":", label="shot-noise floor")
    ax.set_xticks(x, labels)
    ax.set_ylabel("TVD to ideal output (lower is better)")
    ax.set_title("Gate teleportation as real dynamic circuits on IBM hardware: packing cuts the error 4x", loc="left")
    ax.legend(loc="upper left", fontsize=8)
    fig.tight_layout()
    fig.savefig(f"{FIG}/hardware.png", dpi=170)
    plt.close(fig)


def fig_pack_cap():
    files = [("pack_cap_fake_torino.json", "Torino model (2.3 % readout error)"),
             ("pack_cap_fake_kingston.json", "Kingston model"),
             ("pack_cap_ibm_kingston.json", "real ibm_kingston")]
    if not all(os.path.exists(os.path.join(ROOT, "results", f)) for f, _ in files):
        return
    caps = [1, 2, 3, 6]
    fig, ax = plt.subplots(figsize=(8, 3.3))
    for i, (f, lab) in enumerate(files):
        d = json.load(open(os.path.join(ROOT, "results", f)))
        v = [d["versions"][f"cap_{c}"]["tvd"] for c in caps]
        e = [d["versions"][f"cap_{c}"]["tvd_std"] for c in caps]
        ax.errorbar(caps, v, yerr=e, color=S[i], marker="o", ms=5, capsize=2, lw=2, label=lab, zorder=3)
        ax.axhline(d["versions"]["direct"]["tvd"], color=S[i], lw=1, ls=":", zorder=2)
    ax.set_xticks(caps, ["1\n(6 e-bits)", "2\n(3 e-bits)", "3\n(2 e-bits)", "6\n(1 e-bit)"])
    ax.set_xlabel("gates sharing one e-bit (packing cap)")
    ax.set_ylabel("TVD to ideal (lower is better)")
    ax.set_title("Fan-out of 6 remote gates: more packing, less error (dotted: undistributed circuit)", loc="left")
    ax.legend(loc="upper right", fontsize=8)
    fig.tight_layout()
    fig.savefig(f"{FIG}/pack_cap.png", dpi=170)
    plt.close(fig)


def load_agent():
    out = {}
    for f in sorted(glob.glob(os.path.join(ROOT, "results/agent/*.json"))):
        d = json.load(open(f))
        out[d["instance"]] = d
    return out


def agent_table(a):
    lines = ["| instance | no kicks | random kicks | LLM kicks | LLM kicks that beat the incumbent | valid LLM proposals |",
             "|---|---|---|---|---|---|"]
    for n in [n for n in ORDER if n in a]:
        runs = a[n]["runs"]
        m = {k: np.mean([r["cost"] for r in runs if r["kick"] == k]) for k in ("none", "random", "llm")}
        llm = [r for r in runs if r["kick"] == "llm"]
        beat = sum(r["kicks_beating_incumbent"] for r in llm)
        props = [x for r in llm for x in r["kicks"]]
        valid = sum(1 for x in props if x.get("valid"))
        best = min(m.values())
        f = lambda k: f"**{m[k]:.2f}**" if abs(m[k] - best) < 1e-6 else f"{m[k]:.2f}"
        lines.append(f"| {n} | {f('none')} | {f('random')} | {f('llm')} | {beat} | {valid}/{len(props)} |")
    open(os.path.join(ROOT, "results/table_agent.md"), "w").write("\n".join(lines) + "\n")


if __name__ == "__main__":
    summ = load_summary() if os.path.exists(os.path.join(ROOT, "results/summary.json")) else {}
    g = load_genai()
    if summ:
        fig_stages(summ)
        fig_ebits(summ)
    fig_scaling()
    fig_genai(g)
    fig_timeline("qft_8")
    tables(summ, g)
    fig_noise()
    fig_hardware()
    fig_pack_cap()
    a = load_agent()
    if a:
        agent_table(a)
    print("figures ->", sorted(os.listdir(FIG)))
