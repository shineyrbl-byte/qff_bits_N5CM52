"""Noise-aware extension: a fidelity estimate computed from the schedule, and a matching noisy
Aer simulation to validate it.

Noise model (network JSON field "noise"):
  * e-bit: Werner state of fidelity F  ==  2-qubit depolarising channel, lambda = 4(1-F)/3
  * local 2-qubit gate (and each of the 3 CX of a SWAP): 2-qubit depolarising, p2
  * readout error p_meas on every mid-circuit measurement: the recorded bit is flipped (X, measure,
    X flips the record and leaves the post-measurement state correct, an exact model)
  * idle dephasing on every qubit that holds quantum information while it waits between
    scheduled operations: Z-flip probability r = (1 - exp(-t / T_mem)) / 2
    (not applied to qubits known to be |0>: fresh or just reset)

Estimates (products of per-event fidelity factors):
  F_est     (worst case)  = F^{N_ebit} * (1 - 15/16 p2)^{N_2q} * prod_idle (1 - r(t))
  F_est_avg (Haar average)= (1 - 4/5 P_e)^{N_ebit} * (1 - 4/5 * 15/16 p2)^{N_2q} * prod_idle (1 - 2/3 r(t)),
                            P_e = 15/16 * lambda.  The cost uses F_est_avg.
"""
from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass

import numpy as np


@dataclass
class NoiseModel:
    ebit_fidelity: float = 0.97
    t_mem: float = 200.0       # us
    p2: float = 0.002
    p_meas: float = 0.0        # readout error of every mid-circuit measurement (classical bit flip)

    @classmethod
    def from_net(cls, net):
        return cls(**net.noise) if getattr(net, "noise", None) else None


def _key(r):
    return r if r[0] == "d" else ("t", r[1])


def idle_gaps(prog, sched):
    """{op id: [(ref, idle time before this op)]} for qubits holding quantum information.

    A qubit is 'fresh' (in a known basis state, so dephasing is harmless) initially, after a
    reset or a measurement; an e-bit half is live from the end of its generation."""
    last_end, fresh, gaps = {}, set(), {}
    for i in sched.order:
        o = prog.ops[i]
        g = []
        for r in o.refs:
            k = _key(r)
            if k in last_end and k not in fresh:
                g.append((r, max(sched.start[i] - last_end[k], 0.0)))
        gaps[i] = g
        if o.kind == "ebit":
            for t in o.tokens:
                last_end[("t", t)] = sched.end[i]
                fresh.discard(("t", t))
        for r in o.refs:
            k = _key(r)
            last_end[k] = sched.end[i]
            if o.kind in ("reset", "meas"):
                fresh.add(k)
            else:
                fresh.discard(k)
        if o.kind == "swap":   # token side now holds the slot's |0>
            fresh.add(_key(o.refs[0]))
    return gaps


def dephase_r(t, t_mem):
    return (1.0 - math.exp(-t / t_mem)) / 2.0


def estimate(prog, sched, nm: NoiseModel):
    n_ebit = sum(1 for o in prog.ops if o.kind == "ebit")
    n_2q = sum(1 for o in prog.ops if o.kind == "g2") + 3 * sum(1 for o in prog.ops if o.kind == "swap")
    log_idle, log_idle_avg, idle_total = 0.0, 0.0, 0.0
    for gaps in idle_gaps(prog, sched).values():
        for _, t in gaps:
            if t > 0:
                r = dephase_r(t, nm.t_mem)
                log_idle += math.log(1 - r)
                log_idle_avg += math.log(1 - 2 * r / 3)      # Haar-average state
                idle_total += t
    n_meas = sum(1 for o in prog.ops if o.kind == "meas")
    log_m = n_meas * math.log(1 - nm.p_meas) if nm.p_meas > 0 else 0.0
    lam = 4 * (1 - nm.ebit_fidelity) / 3
    log_e = n_ebit * math.log(nm.ebit_fidelity)
    log_e_avg = n_ebit * math.log(1 - 0.8 * 15 / 16 * lam)
    log_g = n_2q * math.log(1 - 15 / 16 * nm.p2)
    log_g_avg = n_2q * math.log(1 - 0.8 * 15 / 16 * nm.p2)
    return {"F_est": math.exp(log_e + log_g + log_idle + log_m),
            "F_est_avg": math.exp(log_e_avg + log_g_avg + log_idle_avg + log_m), "n_meas": n_meas, "log_meas": log_m,
            "log_ebit": log_e, "log_gates": log_g, "log_idle": log_idle, "idle_us": idle_total,
            "n_ebit": n_ebit, "n_2q": n_2q}


_PAULI = ("i", "x", "y", "z")


def _apply_pauli(qc, label, wire):
    if label != "i":
        getattr(qc, label)(wire)


def sample_dephasing(qc, wire, t, nm: NoiseModel, rng):
    """Pure dephasing for time t == Z with probability (1 - exp(-t/T))/2 (exact Pauli unravelling)."""
    if t > 0 and rng.random() < dephase_r(t, nm.t_mem):
        qc.z(wire)


def _sample_depol2(qc, wires, lam, rng):
    """2-qubit depolarising (1-lam) rho + lam I/4 == each non-identity Pauli pair w.p. lam/16."""
    if rng.random() < lam * 15 / 16:
        k = int(rng.integers(1, 16))
        _apply_pauli(qc, _PAULI[k // 4], wires[0])
        _apply_pauli(qc, _PAULI[k % 4], wires[1])


def readout_flip(nm: NoiseModel, rng):
    return nm.p_meas > 0 and rng.random() < nm.p_meas


def after_op_noise(qc, op, wires, nm: NoiseModel, rng, ebit_wires=None):
    if op.kind == "ebit":
        _sample_depol2(qc, list(ebit_wires), 4 * (1 - nm.ebit_fidelity) / 3, rng)
    elif op.kind == "g2":
        _sample_depol2(qc, list(wires), nm.p2, rng)
    elif op.kind == "swap":
        for _ in range(3):
            _sample_depol2(qc, list(wires), nm.p2, rng)


def logical_fidelity(sv, ideal, pos, nw):
    """<psi_ideal| rho_logical |psi_ideal> for one trajectory (ancillas traced out)."""
    n = len(pos)
    psi = np.asarray(sv).reshape([2] * nw)
    ideal_t = np.asarray(ideal).reshape([2] * n)
    ideal_axes = list(range(n))
    psi_axes = [nw - 1 - pos[n - 1 - i] for i in range(n)]
    ov = np.tensordot(ideal_t.conj(), psi, axes=(ideal_axes, psi_axes))
    return float(np.sum(np.abs(ov) ** 2))


def simulate_fidelity(prog, sched, net, circ, nm: NoiseModel, trajectories=96, seed=5):
    """Mean logical-state fidelity of the noisy distributed execution.

    Each trajectory is the scheduled dynamic circuit with Pauli errors sampled from the noise
    model (an exact unravelling of these Pauli channels), run once on Aer with random
    mid-circuit outcomes.  Plans with cuts: the reconstructed state is sum_v c_v E[sign rho_v];
    trajectories are allocated to variants in proportion to |c_v| (unbiased; std error
    reported).  With a noiseless model this returns 1 for any correct plan, cut or not."""
    from qiskit_aer import AerSimulator

    from .controller import build_circuit, reference
    from .cutting import variants

    ideal = reference(circ)[0].data
    rng = np.random.default_rng(seed)
    sim = AerSimulator(method="statevector")
    combos = list(variants([c[2] for c in prog.cut_list])) if prog.cut_list else [(1.0, None)]
    gam = sum(abs(c) for c, _ in combos)
    est, var_terms, used = 0.0, 0.0, 0
    for coef, combo in combos:
        nv = max(int(round(trajectories * abs(coef) / gam)), 4) if prog.cut_list else trajectories
        circs = []
        for _ in range(nv):
            qc, _ = build_circuit(prog, sched, net, variant=combo, measure=False, save_statevector=True,
                                  compress=True, noise=nm, rng=rng)
            circs.append(qc)
        pos = [circs[0].metadata["final_wire"][q] for q in range(circ.n)]
        res = sim.run(circs, shots=1, memory=True, seed_simulator=int(rng.integers(1 << 30))).result()
        vals = []
        for j in range(nv):
            f = logical_fidelity(np.asarray(res.get_statevector(j)), ideal, pos, circs[j].num_qubits)
            sign = 1
            if prog.cut_list:
                parts = res.get_memory(j)[0].split()      # "out cut mid"
                sign = -1 if parts[1].count("1") % 2 else 1
            vals.append(sign * f)
        vals = np.array(vals)
        est += coef * vals.mean()
        var_terms += (coef ** 2) * (vals.var(ddof=1) / len(vals) if len(vals) > 1 else 0.0)
        used += nv
    return {"F_sim": float(est), "F_sim_stderr": float(np.sqrt(var_terms)), "trajectories": used}
