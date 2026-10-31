"""Controller: executes scheduled programs on Qiskit Aer and reconstructs results.

Two execution models (kept separate, as the brief requires):

1. Teleportation-based distribution: one global *dynamic* circuit, with QPU-local
   registers (`Q0_d`, `Q0_c`, ...), explicit e-bit creation, mid-circuit measurements and
   `if_test` corrections, emitted in scheduled start-time order.  Final bits are mapped
   back to logical order.  If the plan contains cuts, every cut variant is run as such a
   circuit and combined with signed coefficients.
2. Circuit-cutting distribution: when every non-local gate is cut, each QPU's fragment
   variants run as *independent* circuits; the joint quasi-distribution is the signed sum
   over variants of products of per-fragment signed marginals.
"""
from __future__ import annotations

import itertools
from collections import defaultdict

import numpy as np
from qiskit import ClassicalRegister, QuantumCircuit, QuantumRegister
from qiskit.circuit.library import get_standard_gate_name_mapping
from qiskit.quantum_info import Statevector
from qiskit_aer import AerSimulator

from .compiler import Program
from .cutting import apply_label, cp_cut_terms, cut_terms, variants
from .network import Network
from .scheduler import Schedule

_GATES = get_standard_gate_name_mapping()


def make_gate(name, params):
    proto = _GATES[name]
    return type(proto)(*params) if params else proto


class PhysicalLayout:
    """Maps physical refs to wires.  Only used data slots / comm qubits are instantiated."""

    def __init__(self, prog: Program, sched: Schedule, net: Network):
        data = defaultdict(set)
        comm = defaultdict(set)
        for o in prog.ops:
            for r in o.refs:
                if r[0] == "d":
                    data[r[1]].add(r[2])
            for t in o.tokens:
                comm[prog.token_qpu[t]].add(sched.comm_index[t])
        for q, (p, s) in prog.final_slot.items():
            data[p].add(s)
        for q, (p, s) in prog.initial_slot.items():
            data[p].add(s)
        self.regs, self.wire = [], {}
        for p in range(net.k):
            name = net.qpus[p].name
            if data[p]:
                reg = QuantumRegister(len(data[p]), f"{name}_d")
                self.regs.append(reg)
                for k, s in enumerate(sorted(data[p])):
                    self.wire[("d", p, s)] = reg[k]
            if comm[p]:
                reg = QuantumRegister(len(comm[p]), f"{name}_c")
                self.regs.append(reg)
                for k, c in enumerate(sorted(comm[p])):
                    self.wire[("c", p, c)] = reg[k]
        self.prog, self.sched = prog, sched

    def __call__(self, ref):
        if ref[0] == "d":
            return self.wire[ref]
        t = ref[1]
        return self.wire[("c", self.prog.token_qpu[t], self.sched.comm_index[t])]

    @property
    def n_wires(self):
        return len(self.wire)


class CompressedLayout:
    """Simulation layout that re-uses a wire once the physical qubit on it has been reset
    (communication qubits after release, data slots after a teleport-out).  Lifetimes are
    intervals in scheduled order, so greedy interval colouring needs only as many wires as
    physical qubits alive at once.  Physics is unchanged: a fresh wire and a reset qubit are
    both |0>."""

    def __init__(self, prog: Program, sched: Schedule):
        active, free, n_wires = {}, [], 0
        self.op_wires, self.ebit_wires = {}, {}

        def key(r):
            return r if r[0] == "d" else ("t", r[1])

        def get(k):
            nonlocal n_wires
            if k not in active:
                if free:
                    active[k] = free.pop()
                else:
                    active[k] = n_wires
                    n_wires += 1
            return active[k]

        for i in sched.order:
            o = prog.ops[i]
            if o.kind == "ebit":
                self.ebit_wires[i] = [get(("t", t)) for t in o.tokens]
            self.op_wires[i] = [get(key(r)) for r in o.refs]
            closing = [("t", t) for t in o.releases]
            if o.kind == "reset" and o.refs and o.refs[0][0] == "d":
                closing.append(o.refs[0])
            for k in closing:
                free.append(active.pop(k))
        self.final = {q: get(("d", p, s)) for q, (p, s) in prog.final_slot.items()}
        self.n_wires = n_wires


def build_circuit(prog: Program, sched: Schedule, net: Network, variant=None, measure=True,
                  save_statevector=False, qpu_filter=None, compress=False, noise=None, pershot=False, rng=None):
    """Global dynamic circuit (or one QPU's fragment if qpu_filter is set).

    compress=False: faithful QPU-local registers (Q0_d, Q0_c, ...).
    compress=True : wire re-use for fast simulation (same physics)."""
    n = len(prog.final_slot)
    mid = ClassicalRegister(max(prog.n_clbits, 1), "mid")
    cutreg = ClassicalRegister(max(len(prog.cut_list), 1), "cut")
    out = ClassicalRegister(n, "out")
    if compress:
        lay = CompressedLayout(prog, sched)
        qr = QuantumRegister(lay.n_wires, "w")
        qc = QuantumCircuit(qr, mid, cutreg, out)
        wires_of = lambda i, o: [qr[w] for w in lay.op_wires[i]]
        ebit_of = lambda i, o: [qr[w] for w in lay.ebit_wires[i]]
        final_wire = lambda q: qr[lay.final[q]]
    else:
        lay = PhysicalLayout(prog, sched, net)
        qc = QuantumCircuit(*lay.regs, mid, cutreg, out)
        wires_of = lambda i, o: [lay(r) for r in o.refs]
        ebit_of = lambda i, o: [lay(("t", t)) for t in o.tokens]
        final_wire = lambda q: lay(("d", *prog.final_slot[q]))
    labels = {}
    if prog.cut_list:
        for (cid, _, th, _, _), j in zip(prog.cut_list, variant):
            _, la, lb = cut_terms(th)[j]
            labels[(cid, 0)], labels[(cid, 1)] = la, lb
    if noise is not None:
        from .noise import after_op_noise, idle_gaps, readout_flip, sample_dephasing
        gaps = idle_gaps(prog, sched)
        rng = rng if rng is not None else np.random.default_rng(0)
    for i in sched.order:
        o = prog.ops[i]
        if qpu_filter is not None and qpu_filter not in o.qpus:
            continue
        k = o.kind
        if k == "msg":
            continue
        if k == "ebit":
            a, b = ebit_of(i, o)
            qc.h(a)
            qc.cx(a, b)
            if noise is not None:
                after_op_noise(qc, o, None, noise, rng, ebit_wires=(a, b))
            continue
        w = wires_of(i, o)
        if noise is not None:
            for r, t in gaps[i]:
                sample_dephasing(qc, w[o.refs.index(r)], t, noise, rng)
        if k in ("g1", "g2"):
            qc.append(make_gate(o.gate, o.params), w)
        elif k == "swap":
            qc.swap(*w)
        elif k == "meas":
            flip = noise is not None and readout_flip(noise, rng)
            if flip:
                qc.x(w[0])
            qc.measure(w[0], mid[o.clbit])
            if flip:
                qc.x(w[0])
        elif k == "reset":
            qc.reset(w[0])
        elif k == "cond":
            with qc.if_test((mid[o.clbit], 1)):
                qc.append(make_gate(o.gate, ()), w)
        elif k == "cut":
            cid, side = o.cut
            apply_label(qc, labels[(cid, side)], w[0], cutreg[cid])
        if noise is not None and k in ("g2", "swap"):
            after_op_noise(qc, o, w, noise, rng)
    if save_statevector:
        qc.save_statevector(pershot=pershot)
    if measure:
        for q, (p, s) in prog.final_slot.items():
            if qpu_filter is None or qpu_filter == p:
                qc.measure(final_wire(q), out[q])
    qc.metadata = {"final_wire": {q: qc.find_bit(final_wire(q)).index for q in prog.final_slot}}
    return qc, lay


# ------------------------------------------------------------------ helpers
def reference(circ):
    sv = Statevector(circ.circuit)
    return sv, sv.probabilities()   # little-endian: index bit q = logical qubit q


def tvd(p, q):
    return 0.5 * float(np.abs(np.asarray(p) - np.asarray(q)).sum())


def parity_expectation(p):
    idx = np.arange(len(p))
    par = np.array([bin(i).count("1") & 1 for i in idx])
    return float(np.sum(np.asarray(p) * (1 - 2 * par)))


def _sim(method="statevector", seed=None):
    return AerSimulator(method=method, seed_simulator=seed)


# ------------------------------------------------------------------ model 1
def _logical_variant_reference(circ, prog, combo):
    """Ideal logical state when each cut CP is replaced by the non-measuring local term
    (RZ(theta/2) x RZ(theta/2) followed by I x I or Z x Z)."""
    from qiskit import QuantumCircuit as QC
    cut_ops = {c[1]: cp_cut_terms(c[2])[j] for c, j in zip(prog.cut_list, combo)}
    qc = QC(circ.n)
    for o in circ.ops:
        if o.idx in cut_ops:
            _, la, lb = cut_ops[o.idx]
            for q, lab in zip(o.qubits, (la, lb)):
                qc.rz(o.theta / 2, q)
                if lab == "Z":
                    qc.z(q)
        elif o.is_2q:
            qc.cp(o.theta, *o.qubits)
        else:
            qc.append(o.gate, list(o.qubits))
    return Statevector(qc)


def verify_statevector(prog, sched, net, circ, branches=3, seed=7):
    """Run single-shot branches with random mid-circuit outcomes and check the final logical
    state equals the ideal one (ancillas must all be back in |0>).  For plans with cuts the
    check runs on every combination of the non-measuring cut terms (I x I, Z x Z), whose
    exact logical reference is known; measuring terms are checked statistically in run_shots."""
    if any(c[2] == "wire" for c in prog.cut_list):
        return None   # a discarded wire leaves a mixed state: verified by the signed estimator instead
    if prog.cut_list:
        combos = list(itertools.product(*[(0, 1)] * len(prog.cut_list)))
    else:
        combos = [None]
    sim = _sim(seed=seed)
    fids, norms, nw = [], [], 0
    for combo in combos:
        ref = reference(circ)[0] if combo is None else _logical_variant_reference(circ, prog, combo)
        qc, lay = build_circuit(prog, sched, net, variant=combo, measure=False, save_statevector=True, compress=True)
        nw = qc.num_qubits
        pos = [qc.metadata["final_wire"][q] for q in range(circ.n)]
        x = np.arange(2 ** circ.n)
        idx = np.zeros_like(x)
        for q in range(circ.n):
            idx |= ((x >> q) & 1) << pos[q]
        for b in range(branches):
            res = sim.run(qc, shots=1, seed_simulator=seed + b).result()
            amp = np.asarray(res.get_statevector())[idx]
            norms.append(float(np.vdot(amp, amp).real))
            fids.append(float(abs(np.vdot(ref.data, amp)) ** 2))
    return {"fidelities": fids, "min_fidelity": min(fids), "ancilla_norm": min(norms), "wires": nw,
            "variants_checked": len(combos)}


def run_shots(prog, sched, net, circ, shots=4000, seed=11, method="automatic"):
    """Shot-based distribution of the logical output (with cut-variant reconstruction if needed)."""
    _, ref_p = reference(circ)
    n = circ.n
    sim = _sim(method=method, seed=seed)
    if not prog.cut_list:
        qc, lay = build_circuit(prog, sched, net, compress=True)
        counts = sim.run(qc, shots=shots).result().get_counts()
        p = np.zeros(2 ** n)
        for key, c in counts.items():
            p[int(key.split()[0], 2)] += c
        p /= shots
        return {"probs": p, "tvd": tvd(p, ref_p), "shots": shots, "variants": 1,
                "parity": parity_expectation(p), "parity_ref": parity_expectation(ref_p)}
    # cut variants executed as global dynamic circuits; shots allocated proportional to |coef|
    thetas = [c[2] for c in prog.cut_list]
    vs = list(variants(thetas))
    gam = sum(abs(c) for c, _ in vs)
    total = int(shots * gam ** 2)
    est = np.zeros(2 ** n)
    samples = []   # (coef_sign, gam, outcome-vector, sign-vector) for bootstrap
    used = 0
    for coef, combo in vs:
        nv = max(int(round(total * abs(coef) / gam)), 20)
        qc, _ = build_circuit(prog, sched, net, variant=combo, compress=True)
        counts = sim.run(qc, shots=nv).result().get_counts()
        used += nv
        part = np.zeros(2 ** n)
        for key, c in counts.items():
            parts = key.split()
            x, cbits = int(parts[0], 2), parts[1]
            sign = -1 if cbits.count("1") % 2 else 1
            part[x] += sign * c
        est += coef * part / nv
        samples.append((coef, nv, part))
    boot = _bootstrap_variants(samples, ref_p)
    return {"probs": est, "tvd": tvd(est, ref_p), "shots": used, "variants": len(vs), "gamma": gam,
            "parity": parity_expectation(est), "parity_ref": parity_expectation(ref_p),
            "parity_std": boot["parity_std"], "tvd_std": boot["tvd_std"]}


def _bootstrap_variants(samples, ref_p, B=40, seed=3):
    rng = np.random.default_rng(seed)
    pars, tvds = [], []
    for _ in range(B):
        est = np.zeros_like(ref_p)
        for coef, nv, part in samples:
            # resample signed outcomes: split into positive / negative outcome masses
            pos, neg = np.clip(part, 0, None), np.clip(-part, 0, None)
            pv = np.concatenate([pos, neg]) / nv
            draw = rng.multinomial(nv, pv / pv.sum())
            m = len(part)
            est += coef * (draw[:m] - draw[m:]) / nv
        pars.append(parity_expectation(est))
        tvds.append(tvd(est, ref_p))
    return {"parity_std": float(np.std(pars)), "tvd_std": float(np.std(tvds))}


# ------------------------------------------------------------------ model 2
def run_fragments(prog, sched, net, circ, shots_per_fragment=4000, seed=5):
    """Independent fragment execution for a plan whose non-local gates are all cut."""
    assert not any(c["type"] != "cut" for c in prog.comm_plan), "fragments need a cut-only plan"
    _, ref_p = reference(circ)
    n = circ.n
    sim = _sim(seed=seed)
    qpus = sorted({p for p, _ in prog.final_slot.values()})
    cuts = prog.cut_list
    # which (cut, side) belongs to which QPU
    sides_on = {p: [] for p in qpus}
    for cid, _, th, (qa, pa), (qb, pb) in cuts:
        sides_on[pa].append((cid, 0))
        sides_on[pb].append((cid, 1))
    frag_cache = {}
    fragment_runs = 0
    total_shots = 0

    def frag_dist(p, labels):
        """Signed marginal over the logical qubits held by QPU p for given side labels."""
        nonlocal fragment_runs, total_shots
        key = (p, labels)
        if key in frag_cache:
            return frag_cache[key]
        lab = dict(zip(sides_on[p], labels))
        # choose a full variant consistent with these labels (other QPUs' labels irrelevant)
        combo = []
        for cid, _, th, _, _ in cuts:
            terms = cut_terms(th)
            want = (lab.get((cid, 0)), lab.get((cid, 1)))
            j = next(j for j, (_, la, lb) in enumerate(terms)
                     if (want[0] is None or la == want[0]) and (want[1] is None or lb == want[1]))
            combo.append(j)
        qc, lay = build_circuit(prog, sched, net, variant=combo, qpu_filter=p)
        qc = _strip_idle(qc)
        counts = sim.run(qc, shots=shots_per_fragment).result().get_counts()
        fragment_runs += 1
        total_shots += shots_per_fragment
        local_q = sorted(q for q, (pp, _) in prog.final_slot.items() if pp == p)
        d = {}
        for k, c in counts.items():
            parts = k.split()
            x, cbits = int(parts[0], 2), parts[1]
            sign = -1 if cbits.count("1") % 2 else 1
            xl = tuple((x >> q) & 1 for q in local_q)
            d[xl] = d.get(xl, 0) + sign * c / shots_per_fragment
        frag_cache[key] = (local_q, d)
        return frag_cache[key]

    thetas = [c[2] for c in cuts]
    est = np.zeros(2 ** n)
    for coef, combo in variants(thetas):
        labels = {}
        for (cid, _, th, _, _), j in zip(cuts, combo):
            _, la, lb = cut_terms(th)[j]
            labels[(cid, 0)], labels[(cid, 1)] = la, lb
        parts = [frag_dist(p, tuple(labels[s] for s in sides_on[p])) for p in qpus]
        for combo_x in itertools.product(*[list(d.items()) for _, d in parts]):
            val = coef
            x = 0
            for (local_q, _), (xl, pv) in zip(parts, combo_x):
                val *= pv
                for q, bit in zip(local_q, xl):
                    x |= bit << q
            est[x] += val
    return {"probs": est, "tvd": tvd(est, ref_p), "fragment_variants": fragment_runs,
            "total_shots": total_shots, "joint_variants": 6 ** len(cuts),
            "parity": parity_expectation(est), "parity_ref": parity_expectation(ref_p)}


def _strip_idle(qc):
    """Drop wires a fragment never touches (other QPUs' registers)."""
    from qiskit.converters import circuit_to_dag, dag_to_circuit
    dag = circuit_to_dag(qc)
    dag.remove_qubits(*[q for q in dag.idle_wires() if q in dag.qubits])
    return dag_to_circuit(dag)
