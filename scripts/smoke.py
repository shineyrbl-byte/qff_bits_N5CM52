import time, numpy as np, sys
from dqc.benchmarks import qft, qaoa, quantum_volume
from dqc.network import make_network
from dqc.compiler import Compiler, Plan
from dqc.scheduler import schedule
from dqc.controller import verify_statevector, run_shots

for circ, net in [(qft(6), make_network("n2", 2, 4)), (qaoa(6), make_network("n3", 3, 3, topology="line"))]:
    n = circ.n
    assign = np.array([[i * net.k // n for i in range(n)]])
    for packing in (False, True):
        plan = Plan([0, circ.n_layers], assign)
        t=time.time(); prog = Compiler(circ, net, packing=packing).compile(plan); sch = schedule(prog, net); ct=time.time()-t
        print(circ.name, "packing", packing, prog.stats["ebits"], prog.stats["messages"], round(sch.makespan,2), sch.peak_comm, f"{ct*1e3:.1f}ms")
        v = verify_statevector(prog, sch, net, circ, branches=3); print("  sv", v)
        r = run_shots(prog, sch, net, circ, shots=2000); print("  tvd", round(r["tvd"],4))
    # migration: two slices with swapped halves
    a2 = np.array([assign[0], assign[0][::-1]])
    plan = Plan([0, circ.n_layers//2, circ.n_layers], a2)
    prog = Compiler(circ, net).compile(plan); sch = schedule(prog, net)
    print(" migr", prog.stats, round(sch.makespan,2))
    print("  sv", verify_statevector(prog, sch, net, circ, branches=3))
