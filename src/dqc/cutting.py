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


def gamma(theta: float) -> float:
    return float(sum(abs(c) for c, _, _ in cp_cut_terms(theta)))


def sampling_overhead(thetas) -> float:
    """Extra sampling factor relative to the uncut circuit: prod(gamma^2) - 1 (0 if no cuts)."""
    g = 1.0
    for t in thetas:
        g *= gamma(t) ** 2
    return g - 1.0


def apply_label(qc, label: str, qubit, clbit=None):
    """Append the local operation for one side of a cut term to a qiskit circuit."""
    if label == "I":
        return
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


def variants(cut_thetas):
    """Enumerate all joint variants for a list of cuts: (coef_product, [term_index per cut])."""
    per_cut = [cp_cut_terms(t) for t in cut_thetas]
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
