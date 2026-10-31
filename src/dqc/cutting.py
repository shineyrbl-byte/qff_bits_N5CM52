"""Gate cutting of CP(theta) by quasi-probability decomposition (implemented from scratch).

    CP(theta) = e^{i theta/4} . RZ(theta/2) x RZ(theta/2) . exp(i phi Z x Z),   phi = theta/4

and the channel of U = exp(i phi Z1 Z2) splits into six LOCAL channels
(Mitarai & Fujii style, derived in REPORT.md):

    U rho U^dag =  cos^2(phi)       [I  x I ]
                 + sin^2(phi)       [Z  x Z ]
                 + s c ( [M x R+] - [M x R-] + [R+ x M] - [R- x M] )

with s = sin(phi), c = cos(phi), R+- = exp(+-i pi/4 Z) = RZ(-+pi/2), and
M = mid-circuit Z measurement whose outcome multiplies the estimator by (-1)^m.
Sampling overhead per cut: gamma = sum |coef| = 1 + 2|sin(2 phi)| = 1 + 2|sin(theta/2)|,
shots scale as gamma^2.  CZ (theta = pi) costs gamma = 3; a QFT phase CP(pi/8) costs only 1.39.
"""
from __future__ import annotations

import itertools

import numpy as np

LABELS = ("I", "Z", "M", "R+", "R-")


def cp_cut_terms(theta: float):
    """Return [(coef, label_a, label_b)] for the exp(i theta/4 ZZ) part of CP(theta)."""
    phi = theta / 4.0
    c, s = np.cos(phi), np.sin(phi)
    sc = s * c
    return [
        (c * c, "I", "I"),
        (s * s, "Z", "Z"),
        (sc, "M", "R+"),
        (-sc, "M", "R-"),
        (sc, "R+", "M"),
        (-sc, "R-", "M"),
    ]


WIRE_TERMS = [(0.5, "T", "P0"), (0.5, "T", "P1"),
              (0.5, "MX", "P+"), (-0.5, "MX", "P-"), (0.5, "MY", "P+i"), (-0.5, "MY", "P-i"),
              (0.5, "MZ", "P0"), (-0.5, "MZ", "P1")]
"""Wire cut (see wirecut.py): source side measures in a basis (sign (-1)^m) or discards ("T");
destination side prepares an eigenstate on a fresh qubit.  gamma = 4."""


def cut_terms(spec):
    """Terms of a cut: spec is a CP angle (gate cut) or the string "wire" (wire cut)."""
    return WIRE_TERMS if spec == "wire" else cp_cut_terms(spec)


def gamma(spec) -> float:
    return float(sum(abs(c) for c, _, _ in cut_terms(spec)))


def sampling_overhead(specs) -> float:
    """Extra sampling factor relative to the uncut circuit: prod(gamma^2) - 1 (0 if no cuts)."""
    g = 1.0
    for t in specs:
        g *= gamma(t) ** 2
    return g - 1.0


def apply_label(qc, label: str, qubit, clbit=None):
    """Append the local operation for one side of a cut term to a qiskit circuit."""
    if label in ("I", "T", "P0"):
        return
    if label == "MX":
        qc.h(qubit); qc.measure(qubit, clbit); return
    if label == "MY":
        qc.sdg(qubit); qc.h(qubit); qc.measure(qubit, clbit); return
    if label == "MZ":
        qc.measure(qubit, clbit); return
    if label == "P1":
        qc.x(qubit); return
    if label == "P+":
        qc.h(qubit); return
    if label == "P-":
        qc.x(qubit); qc.h(qubit); return
    if label == "P+i":
        qc.h(qubit); qc.s(qubit); return
    if label == "P-i":
        qc.x(qubit); qc.h(qubit); qc.s(qubit); return
    if label == "Z":
        qc.z(qubit)
    elif label == "R+":
        qc.rz(-np.pi / 2, qubit)
    elif label == "R-":
        qc.rz(np.pi / 2, qubit)
    elif label == "M":
        qc.measure(qubit, clbit)
    else:
        raise ValueError(label)


def variants(cut_specs):
    """Enumerate all joint variants for a list of cuts: (coef_product, [term_index per cut])."""
    per_cut = [cut_terms(t) for t in cut_specs]
    for combo in itertools.product(*[range(len(p)) for p in per_cut]):
        coef = 1.0
        for pc, j in zip(per_cut, combo):
            coef *= pc[j][0]
        yield coef, combo


# --------------------------------------------------------------- numerical check
def _channel_check(theta: float, seed: int = 0) -> float:
    """Max abs error between CP rho CP^dag and the reconstructed sum of local channels."""
    rng = np.random.default_rng(seed)
    a = rng.normal(size=(4, 4)) + 1j * rng.normal(size=(4, 4))
    rho = a @ a.conj().T
    rho /= np.trace(rho)
    I2, Z = np.eye(2), np.diag([1.0, -1.0])
    P = [np.diag([1.0, 0.0]), np.diag([0.0, 1.0])]
    rz = lambda l: np.diag([np.exp(-1j * l / 2), np.exp(1j * l / 2)])
    local = {"I": [(1, I2)], "Z": [(1, Z)], "R+": [(1, rz(-np.pi / 2))], "R-": [(1, rz(np.pi / 2))],
             "M": [(1, P[0]), (-1, P[1])]}
    pre = np.kron(rz(theta / 2), rz(theta / 2))
    rho1 = pre @ rho @ pre.conj().T
    out = np.zeros((4, 4), complex)
    for coef, la, lb in cp_cut_terms(theta):
        for sa, A in local[la]:
            for sb, B in local[lb]:
                K = np.kron(A, B)  # qiskit little-endian irrelevant: symmetric construction
                out += coef * sa * sb * K @ rho1 @ K.conj().T
    cp = np.diag([1, 1, 1, np.exp(1j * theta)])
    target = cp @ rho @ cp.conj().T
    return float(np.max(np.abs(out - target)))
