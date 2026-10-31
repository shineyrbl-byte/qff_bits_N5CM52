"""Noise and timing calibrated on real IBM devices (Qiskit fake backends = calibration snapshots).

Each QPU of the network takes the device's median single-qubit, two-qubit, measure and reset
durations, its median 2-qubit error (p2) and median T2 (t_mem).  E-bit fidelity is not a device
property (no inter-QPU links exist yet) and is set to 0.97.  For each device: baseline, the
noise-blind optimiser and the noise-aware optimiser are re-run with these numbers, and fidelity
is estimated and simulated with Aer trajectories.     PYTHONPATH=src python scripts/run_device_noise.py
"""
import copy, json, os
import numpy as np
from qiskit_ibm_runtime import fake_provider as fp
from dqc.cost import evaluate
from dqc.ir import from_qasm
from dqc.network import Network
from dqc.noise import NoiseModel, simulate_fidelity
from dqc.optimizer import baseline, optimise

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def calib(name):
    b = getattr(fp, name)(); t = b.target
    op2 = "cz" if "cz" in t.operation_names else "ecr"
    med = lambda op, f: float(np.median([getattr(p, f) for p in t[op].values() if p is not None and getattr(p, f) is not None]))
    t2 = float(np.median([b.qubit_properties(q).t2 for q in range(b.num_qubits) if b.qubit_properties(q).t2]))
    reset = med("reset", "duration") if "reset" in t.operation_names and any(p and p.duration for p in t["reset"].values()) else 1.0e-6
    ro = float(np.median([t["measure"][(q,)].error for q in range(b.num_qubits) if t["measure"][(q,)] and t["measure"][(q,)].error is not None]))
    return {"device": name, "p_meas": ro, "two_qubit_gate": op2, "p2": med(op2, "error"), "t2_us": t2 * 1e6,
            "single_qubit_us": med("sx", "duration") * 1e6, "two_qubit_us": med(op2, "duration") * 1e6,
            "measure_us": med("measure", "duration") * 1e6, "reset_us": reset * 1e6}


rows = []
CASES = [("qft_8", "net_2x5_all"), ("qv_8", "net_2x5_all"), ("rcp_10", "net_3x4_all"), ("clustered_10", "net_2x5_all")]
for dev in ("FakeTorino", "FakeBrisbane"):
    c = calib(dev)
    print(c, flush=True)
    for name, netname in CASES:
        circ = from_qasm(f"{ROOT}/benchmarks/circuits/{name}.qasm")
        d = json.load(open(f"{ROOT}/configs/{netname}.json"))
        d["durations"].update(single_qubit=c["single_qubit_us"], two_qubit=c["two_qubit_us"],
                              measure=c["measure_us"], reset=c["reset_us"])
        d["noise"] = {"ebit_fidelity": 0.97, "t_mem": c["t2_us"], "p2": c["p2"], "p_meas": c["p_meas"]}
        net_b = Network.from_dict(d)
        da = copy.deepcopy(d); da["weights"]["noise"] = 50.0
        net_a = Network.from_dict(da)
        nm = NoiseModel(**d["noise"])
        bp, br = baseline(circ, net_b)
        _, rb, _ = optimise(circ, net_b, budget=600, seed=0)
        pa, ra, _ = optimise(circ, net_a, budget=600, seed=0)
        for label, res in (("baseline", br), ("optimised (noise-blind)", rb), ("optimised (noise-aware)", evaluate(circ, net_b, pa, check=True))):
            sim = simulate_fidelity(res["_prog"], res["_sched"], net_b, circ, nm, trajectories=128, seed=7)
            row = {"device": dev, "instance": name, "plan": label, "ebits": res["ebits"], "makespan": res["makespan"],
                   "n_cuts": res["n_cuts"], "F_est_avg": res["F_est_avg"], **sim, "valid": res["feasible"]}
            rows.append(row)
            print(f"  {dev:12s} {name:13s} {label:24s} ebits={res['ebits']:3d} makespan={res['makespan']:6.1f} "
                  f"F_avg={res['F_est_avg']:.3f} F_sim={sim['F_sim']:.3f}±{sim['F_sim_stderr']:.3f}", flush=True)
    rows.append({"calibration": c})
json.dump(rows, open(f"{ROOT}/results/device_noise.json", "w"), indent=1, default=float)
