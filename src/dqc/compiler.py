"""Distributed compiler: (logical circuit, plan, network) -> physical program + communication plan.

A *plan* is a time-sliced assignment of logical qubits to QPUs plus a set of CP
gates to cover by circuit cutting.  The compiler walks the circuit in ASAP-layer
order and emits physical operations on QPU-local data slots and communication
qubits ("tokens", allocated later by the scheduler):

* local gates                         -> g1 / g2 on data slots
* non-local CP, gate teleportation    -> cat-entangler group (1 e-bit, 2 messages),
                                         re-used by every later CP between the same
                                         control qubit and the same remote QPU while
                                         the control only sees Z-diagonal gates
                                         (= gate packing)
* non-local CP, circuit cutting       -> local cut sides (variants chosen at run time)
* change of assignment between slices -> state teleportation (1 e-bit, 1 message)
                                         + local SWAP of the landed state into a free slot
* QPUs without a direct link          -> e-bit by entanglement swapping along the path
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .cutting import gamma
from .ir import LogicalCircuit
from .network import InfeasiblePlan, Network  # noqa: F401  (re-exported)


@dataclass
class Plan:
    bounds: list            # layer boundaries; slice s = layers [bounds[s], bounds[s+1])
    assign: np.ndarray      # (S, n) QPU of each logical qubit in each slice
    cuts: frozenset = frozenset()   # op.idx of CP gates covered by cutting
    source: str = "manual"
    wire_cuts: frozenset = frozenset()  # (slice, qubit): the move INTO this slice is a wire cut

    @property
    def n_slices(self):
        return len(self.bounds) - 1

    def copy(self, **kw):
        d = dict(bounds=list(self.bounds), assign=self.assign.copy(), cuts=self.cuts, source=self.source,
                 wire_cuts=self.wire_cuts)
        d.update(kw)
        return Plan(**d)

    def to_dict(self):
        return {"bounds": list(map(int, self.bounds)), "assign": self.assign.tolist(),
                "cuts": sorted(int(c) for c in self.cuts), "source": self.source,
                "wire_cuts": sorted([int(a), int(b)] for a, b in self.wire_cuts)}

    @classmethod
    def from_dict(cls, d):
        return cls(list(d["bounds"]), np.array(d["assign"], dtype=int), frozenset(d.get("cuts", [])),
                   d.get("source", "loaded"), frozenset(tuple(x) for x in d.get("wire_cuts", [])))

    def slice_of_layer(self, layer):
        return int(np.searchsorted(self.bounds, layer, side="right") - 1)


@dataclass
class PhysOp:
    id: int
    kind: str               # g1 g2 ebit meas reset msg cond swap cut
    qpus: tuple
    refs: tuple = ()        # ('d', qpu, slot) | ('t', token)
    gate: str = ""
    params: tuple = ()
    duration: float = 0.0
    deps: list = field(default_factory=list)
    clbit: int = -1         # meas: written bit; cond: bit to test
    tokens: tuple = ()      # ebit: produced tokens (one per endpoint)
    link: tuple = ()        # ebit: (a, b)
    releases: tuple = ()    # tokens freed when this op finishes
    tag: str = ""           # provenance for the communication plan
    cut: tuple = ()         # cut: (cut_id, side)


@dataclass
class Program:
    ops: list
    n_tokens: int
    token_qpu: dict
    n_clbits: int
    final_slot: dict        # logical q -> (qpu, slot)
    initial_slot: dict
    comm_plan: list
    cut_list: list          # [(cut_id, op_idx, theta, (qa, qpu_a), (qb, qpu_b))]
    stats: dict


class Compiler:
    def __init__(self, circ: LogicalCircuit, net: Network, packing: bool = True,
                 control_choice: str = "lookahead"):
        self.c, self.net, self.packing, self.choice = circ, net, packing, control_choice
        self.order = sorted(circ.ops, key=lambda o: (o.layer, o.idx))
        self.pos = {o.idx: i for i, o in enumerate(self.order)}
        self.qops = {q: [] for q in range(circ.n)}
        for o in self.order:
            for q in o.qubits:
                self.qops[q].append(o)
        self.qpos = {(o.idx, q): i for q, lst in self.qops.items() for i, o in enumerate(lst)}
        for q in self.net.qpus:
            if q.comm_capacity < 2:
                raise ValueError("every QPU needs >= 2 communication qubits")

    # ------------------------------------------------------------ emit helpers
    def _op(self, kind, qpus, refs=(), **kw):
        d = self.net.durations
        dur = {"g1": d.single_qubit, "g2": d.two_qubit, "meas": d.measure, "reset": d.reset,
               "msg": d.classical_latency, "cond": d.single_qubit, "swap": 3 * d.two_qubit,
               "cut": d.measure}.get(kind, 0.0)
        op = PhysOp(len(self.ops), kind, tuple(qpus), tuple(refs), duration=kw.pop("duration", dur), **kw)
        self.ops.append(op)
        return op

    def _token(self, qpu):
        t = self.n_tokens
        self.n_tokens += 1
        self.token_qpu[t] = qpu
        return t

    def _clbit(self):
        self.n_clbits += 1
        return self.n_clbits - 1

    def _slot(self, q):
        return ("d", self.loc[q], self.slot[q])

    def _ebit(self, a, b, tag):
        """Create an e-bit between QPUs a and b; returns (token at a, token at b)."""
        path = self.net.path(a, b)
        self.ebits += len(path) - 1
        toks = []
        for u, v in zip(path, path[1:]):
            tu, tv = self._token(u), self._token(v)
            self._op("ebit", (u, v), tokens=(tu, tv), link=(u, v), tag=tag,
                     duration=self.net.ebit_time(u, v))
            toks.append((tu, tv))
        start, end = toks[0][0], toks[-1][1]
        # entanglement swapping at every intermediate QPU
        for i in range(1, len(toks)):
            m = path[i]
            left, right = toks[i - 1][1], toks[i][0]
            self._op("g2", (m,), (("t", left), ("t", right)), gate="cx", tag=tag)
            self._op("g1", (m,), (("t", left),), gate="h", tag=tag)
            b1, b2 = self._clbit(), self._clbit()
            m1 = self._op("meas", (m,), (("t", left),), clbit=b1, tag=tag)
            m2 = self._op("meas", (m,), (("t", right),), clbit=b2, tag=tag)
            self._op("reset", (m,), (("t", left),), releases=(left,), tag=tag)
            self._op("reset", (m,), (("t", right),), releases=(right,), tag=tag)
            msg = self._op("msg", (m, b), deps=[m1.id, m2.id], tag=tag)
            self.messages += 1
            self._op("cond", (b,), (("t", end),), gate="x", clbit=b2, deps=[msg.id], tag=tag)
            self._op("cond", (b,), (("t", end),), gate="z", clbit=b1, deps=[msg.id], tag=tag)
        return start, end

    def _reserve(self, qpu, need):
        """Evict (close) the oldest open groups held on `qpu` until `need` comm qubits stay free."""
        cap = self.net.qpus[qpu].comm_capacity
        while True:
            held = [g for g in self.groups.values() if g["remote"] == qpu]
            hold_landing = sum(1 for h in self.landing if h[1] == qpu)
            if len(held) + hold_landing <= cap - need:
                return
            if not held:
                raise InfeasiblePlan(f"comm capacity on QPU {qpu} too small")
            self._close(min(held, key=lambda g: g["opened"]))

    def _comm_need(self, a, b):
        path = self.net.path(a, b)
        need = {a: 1, b: 1}
        for m in path[1:-1]:
            need[m] = need.get(m, 0) + 2
        for q, k in need.items():
            self._reserve(q, k)

    # ------------------------------------------------------------ groups
    def _open(self, ctrl, remote):
        A = self.loc[ctrl]
        self._comm_need(A, remote)
        self._reserve(remote, 1 + 1)   # the held half + room for one transient
        gid = len(self.comm_plan)
        tag = f"G{gid}"
        ta, tb = self._ebit(A, remote, tag)
        self._op("g2", (A,), (self._slot(ctrl), ("t", ta)), gate="cx", tag=tag)
        b = self._clbit()
        m = self._op("meas", (A,), (("t", ta),), clbit=b, tag=tag)
        self._op("reset", (A,), (("t", ta),), releases=(ta,), tag=tag)
        msg = self._op("msg", (A, remote), deps=[m.id], tag=tag)
        self.messages += 1
        self._op("cond", (remote,), (("t", tb),), gate="x", clbit=b, deps=[msg.id], tag=tag)
        g = {"id": gid, "ctrl": ctrl, "home": A, "remote": remote, "token": tb, "gates": [],
             "opened": len(self.ops), "tag": tag}
        self.groups[(ctrl, remote)] = g
        self.comm_plan.append({"type": "gate_teleport", "id": tag, "control": ctrl, "from_qpu": A,
                               "to_qpu": remote, "path": self.net.path(A, remote),
                               "ebits": self.net.hops(A, remote), "messages": 2 + self.net.hops(A, remote) - 1,
                               "gates": g["gates"]})
        return g

    def _close(self, g):
        tag, tb, A, R = g["tag"], g["token"], g["home"], g["remote"]
        self._op("g1", (R,), (("t", tb),), gate="h", tag=tag)
        b = self._clbit()
        m = self._op("meas", (R,), (("t", tb),), clbit=b, tag=tag)
        self._op("reset", (R,), (("t", tb),), releases=(tb,), tag=tag)
        msg = self._op("msg", (R, A), deps=[m.id], tag=tag)
        self.messages += 1
        self._op("cond", (A,), (self._slot(g["ctrl"]),), gate="z", clbit=b, deps=[msg.id], tag=tag)
        del self.groups[(g["ctrl"], R)]

    def _close_where(self, pred):
        for g in sorted([g for g in self.groups.values() if pred(g)], key=lambda g: g["opened"]):
            self._close(g)

    def _pack_score(self, ctrl, other_qpu, start_op, sl):
        """How many upcoming CPs (ctrl, x on other_qpu) one cat-entangler could cover."""
        if not self.packing:
            return 0
        lst, score = self.qops[ctrl], 0
        assign = self.plan.assign[sl]
        lo, hi = self.plan.bounds[sl], self.plan.bounds[sl + 1]
        for o in lst[self.qpos[(start_op.idx, ctrl)]:]:
            if o.layer >= hi:
                break
            if not o.diagonal:
                break
            if o.is_2q:
                x = o.qubits[0] if o.qubits[1] == ctrl else o.qubits[1]
                if assign[x] == other_qpu and o.idx not in self.plan.cuts:
                    score += 1
        return score

    # ------------------------------------------------------------ migrations
    def _teleport(self, q, dest, hold=False):
        A = self.loc[q]
        tag = f"T{len(self.comm_plan)}"
        self._comm_need(A, dest)
        ta, tb = self._ebit(A, dest, tag)
        src = self._slot(q)
        self._op("g2", (A,), (src, ("t", ta)), gate="cx", tag=tag)
        self._op("g1", (A,), (src,), gate="h", tag=tag)
        b1, b2 = self._clbit(), self._clbit()
        m1 = self._op("meas", (A,), (src,), clbit=b1, tag=tag)
        m2 = self._op("meas", (A,), (("t", ta),), clbit=b2, tag=tag)
        self._op("reset", (A,), (src,), tag=tag)
        self._op("reset", (A,), (("t", ta),), releases=(ta,), tag=tag)
        msg = self._op("msg", (A, dest), deps=[m1.id, m2.id], tag=tag)
        self.messages += 1
        self._op("cond", (dest,), (("t", tb),), gate="x", clbit=b2, deps=[msg.id], tag=tag)
        self._op("cond", (dest,), (("t", tb),), gate="z", clbit=b1, deps=[msg.id], tag=tag)
        self.free[A].append(self.slot[q])
        self.comm_plan.append({"type": "state_teleport", "id": tag, "qubit": q, "from_qpu": A, "to_qpu": dest,
                               "path": self.net.path(A, dest), "ebits": self.net.hops(A, dest),
                               "messages": self.net.hops(A, dest)})
        self.loc[q], self.slot[q] = dest, None
        if hold:
            self.landing.append((q, dest, tb, tag))
        else:
            self._land(q, dest, tb, tag)

    def _land(self, q, dest, tb, tag):
        s = self.free[dest].pop(0)
        self._op("swap", (dest,), (("t", tb), ("d", dest, s)), releases=(tb,), tag=tag)
        self.slot[q] = s

    def _wire_out(self, q, dest):
        """Source side of a wire cut: basis measurement (variant-dependent), then reset."""
        A = self.loc[q]
        cid = len(self.cut_list)
        src = self._slot(q)
        self._op("cut", (A,), (src,), cut=(cid, 0), tag=f"W{cid}")
        self._op("reset", (A,), (src,), tag=f"W{cid}")
        self.free[A].append(self.slot[q])
        self.cut_list.append((cid, -1, "wire", (q, A), (q, dest)))
        self.comm_plan.append({"type": "wire_cut", "id": f"W{cid}", "qubit": q, "from_qpu": A, "to_qpu": dest,
                               "gamma": 4.0, "linked": self.net.linked(A, dest)})
        self.loc[q], self.slot[q] = dest, None
        self.preps.append((q, dest, cid))

    def _wire_in(self, q, dest, cid):
        """Destination side of a wire cut: prepare an eigenstate on a fresh data slot."""
        s = self.free[dest].pop(0)
        self._op("cut", (dest,), (("d", dest, s),), cut=(cid, 1), tag=f"W{cid}",
                 duration=self.net.durations.single_qubit)
        self.slot[q] = s

    def _migrate(self, new_assign, sl=None):
        self._close_where(lambda g: True)
        moves = [(q, int(new_assign[q])) for q in range(self.c.n) if self.loc[q] != new_assign[q]]
        for mv in list(moves):
            if (sl, mv[0]) in self.plan.wire_cuts or not self.net.linked(self.loc[mv[0]], mv[1]):
                moves.remove(mv)
                self._wire_out(*mv)
        while moves or self.landing or self.preps:
            for pr in list(self.preps):
                if self.free[pr[1]]:
                    self.preps.remove(pr)
                    self._wire_in(*pr)
            for h in list(self.landing):
                if self.free[h[1]]:
                    self.landing.remove(h)
                    self._land(*h)
            progressed = False
            for mv in list(moves):
                if self.free[mv[1]]:
                    moves.remove(mv)
                    self._teleport(*mv)
                    progressed = True
            if moves and not progressed:
                if self.landing:
                    # a held state can only land after its destination frees a slot; move the
                    # qubit occupying that destination next
                    dest = self.landing[0][1]
                    mv = next((m for m in moves if self.loc[m[0]] == dest), moves[0])
                else:
                    mv = moves[0]
                moves.remove(mv)
                self._teleport(*mv, hold=True)
            elif not moves and (self.landing or self.preps) and not any(
                    self.free[h[1]] for h in self.landing + self.preps):
                raise InfeasiblePlan("migration deadlock")

    # ------------------------------------------------------------ main
    def compile(self, plan: Plan) -> Program:
        n, net = self.c.n, self.net
        self.plan = plan
        if plan.assign.shape != (plan.n_slices, n):
            raise InfeasiblePlan("assignment shape mismatch")
        for s in range(plan.n_slices):
            counts = np.bincount(plan.assign[s], minlength=net.k)
            if len(counts) > net.k or plan.assign[s].min() < 0:
                raise InfeasiblePlan("unknown QPU index")
            for p, cnt in enumerate(counts):
                if cnt > net.qpus[p].data_capacity:
                    raise InfeasiblePlan(f"slice {s}: QPU {p} holds {cnt} > capacity")
        self.ops, self.n_tokens, self.token_qpu, self.n_clbits = [], 0, {}, 0
        self.ebits = self.messages = 0
        self.comm_plan, self.groups, self.landing, self.cut_list, self.preps = [], {}, [], [], []
        self.loc, self.slot = {}, {}
        self.free = {p: list(range(net.qpus[p].data_capacity)) for p in range(net.k)}
        for q in range(n):
            p = int(plan.assign[0][q])
            self.loc[q], self.slot[q] = p, self.free[p].pop(0)
        initial = {q: (self.loc[q], self.slot[q]) for q in range(n)}

        sl = 0
        for o in self.order:
            new_sl = plan.slice_of_layer(o.layer)
            while sl < new_sl:
                sl += 1
                self._migrate(plan.assign[sl], sl)
            if not o.is_2q:
                q = o.qubits[0]
                if not o.diagonal:
                    self._close_where(lambda g: g["ctrl"] == q)
                self._op("g1", (self.loc[q],), (self._slot(q),), gate=o.name, params=o.params,
                         tag=f"L{o.idx}")
                continue
            q1, q2 = o.qubits
            A, B = self.loc[q1], self.loc[q2]
            if A == B:
                self._op("g2", (A,), (self._slot(q1), self._slot(q2)), gate="cp", params=o.params,
                         tag=f"L{o.idx}")
                continue
            if o.idx in plan.cuts or not self.net.linked(A, B):   # unlinked QPUs: cutting is forced
                cid = len(self.cut_list)
                th = o.theta
                for q, side in ((q1, 0), (q2, 1)):
                    self._op("g1", (self.loc[q],), (self._slot(q),), gate="rz", params=(th / 2,), tag=f"C{cid}")
                    self._op("cut", (self.loc[q],), (self._slot(q),), cut=(cid, side), tag=f"C{cid}")
                self.cut_list.append((cid, o.idx, th, (q1, A), (q2, B)))
                self.comm_plan.append({"type": "cut", "id": f"C{cid}", "op": o.idx, "theta": th,
                                       "qubits": [q1, q2], "qpus": [A, B], "gamma": gamma(th)})
                continue
            g = self.groups.get((q1, B)) or self.groups.get((q2, A))
            if g is None:
                if self.choice == "first":
                    ctrl = q1
                else:
                    s1 = self._pack_score(q1, B, o, sl)
                    s2 = self._pack_score(q2, A, o, sl)
                    ctrl = q1 if s1 >= s2 else q2
                g = self._open(ctrl, B if ctrl == q1 else A)
            tgt = q2 if g["ctrl"] == q1 else q1
            self._op("g2", (g["remote"],), (("t", g["token"]), self._slot(tgt)), gate="cp",
                     params=o.params, tag=g["tag"])
            g["gates"].append(o.idx)
            if not self.packing or (self.net.max_pack and len(g["gates"]) >= self.net.max_pack):
                self._close(g)   # unpacked, or the readout-aware cap is reached
        self._close_where(lambda g: True)
        final = {q: (self.loc[q], self.slot[q]) for q in range(n)}
        thetas = [c[2] for c in self.cut_list]
        n2q = len(self.c.two_qubit_ops)
        stats = {"ebits": self.ebits, "messages": self.messages, "n_cuts": len(self.cut_list),
                 "cut_thetas": thetas, "n_gate_teleports": sum(1 for c in self.comm_plan if c["type"] == "gate_teleport"),
                 "n_state_teleports": sum(1 for c in self.comm_plan if c["type"] == "state_teleport"),
                 "n_wire_cuts": sum(1 for c in self.comm_plan if c["type"] == "wire_cut"),
                 "nonlocal_gates_teleported": sum(len(c["gates"]) for c in self.comm_plan if c["type"] == "gate_teleport"),
                 "two_qubit_gates": n2q, "ebits_per_2q_gate": self.ebits / max(n2q, 1)}
        return Program(self.ops, self.n_tokens, self.token_qpu, self.n_clbits, final, initial,
                       self.comm_plan, self.cut_list, stats)
