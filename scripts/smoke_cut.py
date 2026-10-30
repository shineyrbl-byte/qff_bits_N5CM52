import time, numpy as np
from dqc.benchmarks import clustered, qft
from dqc.network import make_network
from dqc.compiler import Compiler, Plan
from dqc.scheduler import schedule
from dqc.controller import run_shots, run_fragments, reference, tvd
circ = clustered(2, 4, bridges=2, depth=2)
net = make_network("n2", 2, 4)
assign = np.array([[0]*4 + [1]*4])
nl = [o.idx for o in circ.two_qubit_ops if assign[0][o.qubits[0]] != assign[0][o.qubits[1]]]
print("nonlocal", nl, [round(circ.ops[i].theta,3) for i in nl])
plan = Plan([0, circ.n_layers], assign, frozenset(nl))
prog = Compiler(circ, net).compile(plan); sch = schedule(prog, net)
print(prog.stats, sch.makespan)
t=time.time(); r = run_fragments(prog, sch, net, circ, shots_per_fragment=20000); print("frag", round(r["tvd"],4), r["parity"], r["parity_ref"], r["fragment_variants"], r["total_shots"], f"{time.time()-t:.1f}s")
t=time.time(); r = run_shots(prog, sch, net, circ, shots=20000); print("mixed", round(r["tvd"],4), r["parity"], "+-", r["parity_std"], r["parity_ref"], r["shots"], f"{time.time()-t:.1f}s")
# noise floor
_, p = reference(circ); rng=np.random.default_rng(0); s = rng.multinomial(20000, p)/20000; print("floor", tvd(s,p))
# qft with one cut + teleports
circ = qft(6); net = make_network("n2", 2, 4)
assign = np.array([[0,0,0,1,1,1]])
nl = [o for o in circ.two_qubit_ops if assign[0][o.qubits[0]] != assign[0][o.qubits[1]]]
small = min(nl, key=lambda o: abs(o.theta))
plan = Plan([0, circ.n_layers], assign, frozenset([small.idx]))
prog = Compiler(circ, net).compile(plan); sch = schedule(prog, net)
r = run_shots(prog, sch, net, circ, shots=20000); print("qft mixed", prog.stats["ebits"], round(r["tvd"],4), r["parity"], "+-", r["parity_std"], r["parity_ref"], r["gamma"])
