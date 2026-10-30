"""Wire-cutting extension: a qubit hands its state from QPU A to QPU B with no e-bit.

    PYTHONPATH=src python scripts/run_wirecut.py
"""
import json, os
import numpy as np
from dqc.controller import reference, tvd, parity_expectation
from dqc.wirecut import handoff_circuit, reconstruct

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
rows = []
for size in (3, 4, 5):
    c = handoff_circuit(size=size, depth=3, seed=size)
    m = c.meta
    _, p = reference(c)
    P_exact, info = reconstruct(c, m["handoff_qubit"], m["cut_layer"], m["group_a"], m["group_b"])
    shots = 20000
    P_shot, info_s = reconstruct(c, m["handoff_qubit"], m["cut_layer"], m["group_a"], m["group_b"], shots=shots, seed=1)
    rng = np.random.default_rng(0)
    floor = float(np.mean([tvd(rng.multinomial(shots * 10, p) / (shots * 10), p) for _ in range(20)]))
    row = {"circuit": c.name, "n": c.n, "cut_qubit": m["handoff_qubit"], "cut_layer": m["cut_layer"],
           "exact_tvd": tvd(P_exact, p), "shot_tvd": tvd(P_shot, p), "tvd_floor_equal_shots": floor,
           "parity_shot": parity_expectation(P_shot), "parity_exact": parity_expectation(p),
           **{k: v for k, v in info_s.items()}}
    rows.append(row)
    print(row, flush=True)
json.dump(rows, open(f"{ROOT}/results/wirecut.json", "w"), indent=1, default=float)
