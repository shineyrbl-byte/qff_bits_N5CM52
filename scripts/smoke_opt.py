import time
from dqc.benchmarks import qft, quantum_volume, qaoa, random_cp_fraction
from dqc.network import make_network
from dqc.optimizer import baseline, optimise
from dqc.cost import public
from dqc.controller import verify_statevector
cases = [(qft(10), make_network("3x4", 3, 4)), (quantum_volume(10), make_network("3x4", 3, 4)),
         (qaoa(12), make_network("4x4line", 4, 4, topology="line")), (random_cp_fraction(12), make_network("4x4ring",4,4,topology="ring"))]
for circ, net in cases:
    t=time.time(); bp, br = baseline(circ, net)
    best, fr, tr = optimise(circ, net, budget=400)
    keys = ["cost","ebits","messages","makespan","sampling_overhead","n_cuts","state_teleports","feasible"]
    print(circ.name, len(circ.two_qubit_ops), "2q")
    print("  base", {k: round(br[k],2) if isinstance(br[k], float) else br[k] for k in keys})
    print("  opt ", {k: round(fr[k],2) if isinstance(fr[k], float) else fr[k] for k in keys}, best.source, best.n_slices, f"{time.time()-t:.1f}s evals={tr.evals}", fr.get("violations"))
    if fr["n_cuts"] == 0:
        v = verify_statevector(fr["_prog"], fr["_sched"], net, circ, branches=2); print("  fid", v["min_fidelity"], v["wires"])
