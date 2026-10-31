"""Qubit-interaction graphs, Kernighan-Lin static partitioning, windowed time-sliced partitioning.

Edge weight definition: w_ij = number of CP gates between logical qubits i and j in the
window considered (after normalisation every two-qubit gate is exactly one CP), so the
weighted cut approximates the number of non-local gates.  On sparse networks a cut edge
between QPUs a and b is multiplied by hops(a, b), the number of e-bits one remote gate
between them consumes.
"""
from __future__ import annotations

import numpy as np

from .compiler import Plan
from .network import Network


def interaction_matrix(circ, lo=0, hi=None, future_decay=0.0):
    """W[i, j] for gates with layer in [lo, hi); optional exponentially decayed look-ahead."""
    hi = circ.n_layers if hi is None else hi
    W = np.zeros((circ.n, circ.n))
    span = max(hi - lo, 1)
    for o in circ.two_qubit_ops:
        a, b = o.qubits
        if lo <= o.layer < hi:
            w = 1.0
        elif o.layer >= hi and future_decay > 0:
            w = future_decay * np.exp(-(o.layer - hi) / span)
        else:
            continue
        W[a, b] += w
        W[b, a] += w
    return W


UNLINKED = 6.0   # partition weight for QPUs without a quantum path (only cuts can cross)


def hop_matrix(net: Network):
    return np.array([[net.hops(a, b) if net.linked(a, b) else UNLINKED for b in range(net.k)]
                     for a in range(net.k)], dtype=float)


def objective(W, D, U, a):
    return 0.5 * float(np.sum(W * D[np.ix_(a, a)])) + float(U[np.arange(len(a)), a].sum())


def kernighan_lin(W, D, caps, init, U=None, max_passes=20):
    """Multi-way KL with dummy nodes standing for free slots (so swaps can also be moves).

    Each pass tentatively performs the best unlocked swap (even if negative), locks both
    nodes, and finally keeps the prefix of swaps with the best cumulative gain."""
    n, k = W.shape[0], D.shape[0]
    if U is None:
        U = np.zeros((n, k))
    slots = sum(caps)
    m = slots  # real + dummy nodes
    Wf = np.zeros((m, m))
    Wf[:n, :n] = W
    Uf = np.zeros((m, k))
    Uf[:n] = U
    a = list(init)
    used = np.bincount(a, minlength=k)
    for p in range(k):
        a += [p] * (caps[p] - used[p])
    a = np.array(a)
    best_obj = objective(Wf, D, Uf, a)
    for _ in range(max_passes):
        cur = a.copy()
        locked = np.zeros(m, bool)
        cum, best_cum, best_step, history = 0.0, 0.0, 0, []
        for step in range(n):
            # node cost if placed in each QPU: C[i, p] = sum_k W_ik D[p, a_k] + U[i, p]
            C = Wf @ D[cur] + Uf          # shape (m, k)
            own = C[np.arange(m), cur]
            best = None
            for i in range(n):
                if locked[i]:
                    continue
                pi = cur[i]
                cand = np.where((cur != pi) & ~locked)[0]
                if len(cand) == 0:
                    continue
                pj = cur[cand]
                # C[i, pj] and C[j, pi] each count the i-j edge as if the partner had not moved;
                # the edge length is unchanged by the swap, so add back 2 W_ij D[pi, pj].
                gain = (own[i] - C[i, pj]) + (own[cand] - C[cand, pi]) - 2 * Wf[i, cand] * D[pi, pj]
                j_local = int(np.argmax(gain))
                if best is None or gain[j_local] > best[0] + 1e-12:
                    best = (float(gain[j_local]), i, int(cand[j_local]))
            if best is None:
                break
            g, i, j = best
            cur[i], cur[j] = cur[j], cur[i]
            locked[i] = locked[j] = True
            cum += g
            history.append((i, j))
            if cum > best_cum + 1e-9:
                best_cum, best_step = cum, len(history)
        if best_step == 0:
            break
        for i, j in history[:best_step]:
            a[i], a[j] = a[j], a[i]
        new_obj = objective(Wf, D, Uf, a)
        if new_obj >= best_obj - 1e-9:
            break
        best_obj = new_obj
    return a[:n].copy()


def greedy_init(W, caps, n, seed=0):
    """BFS-like growth: fill each QPU with the qubits most strongly tied to it."""
    rng = np.random.default_rng(seed)
    k = len(caps)
    target = np.zeros(k, int)
    for i in range(n):
        p = int(np.argmax([(caps[p] - target[p]) / max(caps[p], 1) for p in range(k)]))
        target[p] += 1
    a = -np.ones(n, int)
    left = set(range(n))
    for p in range(k):
        if not left or target[p] == 0:
            continue
        deg = {i: W[i].sum() + 1e-3 * rng.random() for i in left}
        seed_q = max(left, key=deg.get)
        members = [seed_q]
        left.discard(seed_q)
        while len(members) < target[p] and left:
            nxt = max(left, key=lambda i: W[i, members].sum() + 1e-3 * rng.random())
            members.append(nxt)
            left.discard(nxt)
        a[members] = p
    return a


def static_partition(circ, net: Network, restarts=4, seed=0):
    W = interaction_matrix(circ)
    D = hop_matrix(net)
    caps = [q.data_capacity for q in net.qpus]
    if sum(caps) < circ.n:
        raise ValueError("network capacity smaller than circuit width")
    best, best_obj = None, np.inf
    for r in range(restarts):
        init = greedy_init(W, caps, circ.n, seed + r)
        a = kernighan_lin(W, D, caps, init)
        obj = objective(W, D, np.zeros((circ.n, net.k)), a)
        if obj < best_obj:
            best, best_obj = a, obj
    return best


def slice_bounds(circ, n_slices):
    """Split layers so each slice holds about the same number of two-qubit gates."""
    layers = sorted(o.layer for o in circ.two_qubit_ops)
    if n_slices <= 1 or not layers:
        return [0, circ.n_layers]
    b = [0]
    for s in range(1, n_slices):
        cut = layers[int(len(layers) * s / n_slices)]
        if cut > b[-1]:
            b.append(cut)
    b.append(circ.n_layers)
    return b


def static_plan(circ, net, **kw):
    return Plan([0, circ.n_layers], static_partition(circ, net, **kw)[None, :], frozenset(), "static_kl")


def windowed_plan(circ, net, n_slices, move_penalty=1.5, lookahead=0.5, seed=0, bounds=None):
    """Time-sliced partition: KL per slice on the slice's (look-ahead weighted) interaction
    graph, plus a unary penalty move_penalty * hops for moving a qubit from its previous QPU."""
    bounds = bounds or slice_bounds(circ, n_slices)
    D = hop_matrix(net)
    caps = [q.data_capacity for q in net.qpus]
    rows = []
    prev = None
    for s in range(len(bounds) - 1):
        W = interaction_matrix(circ, bounds[s], bounds[s + 1], future_decay=lookahead)
        if prev is None:
            U = np.zeros((circ.n, net.k))
            init = greedy_init(W, caps, circ.n, seed)
        else:
            U = move_penalty * D[prev]
            init = prev
        a = kernighan_lin(W, D, caps, init, U=U)
        rows.append(a)
        prev = a
    return Plan(bounds, np.array(rows), frozenset(), f"windowed_S{len(bounds) - 1}")
