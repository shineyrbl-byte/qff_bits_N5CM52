from collections import Counter
from dqc.benchmarks import random_cp_fraction
from dqc.network import make_network
from dqc.optimizer import baseline
circ, net = random_cp_fraction(12), make_network("4x4ring",4,4,topology="ring")
bp, br = baseline(circ, net)
prog, sch = br["_prog"], br["_sched"]
print(br["violations"][:5], sch.peak_comm)
rel = Counter(t for o in prog.ops for t in o.releases)
print("multi-release", [t for t,c in rel.items() if c>1][:5], "never", [t for t in range(prog.n_tokens) if t not in rel][:5])
# find overlapping on QPU
life={}
for o in prog.ops:
    for t in o.tokens: life[t]=[sch.start[o.id],None,o.id]
    for t in o.releases: life[t][1]=sch.end[o.id]
for p in range(net.k):
    iv=sorted((a,b,t) for t,(a,b,_) in life.items() if prog.token_qpu[t]==p)
    for a,b,t in iv:
        over=[x for x in iv if x[0]<b-1e-9 and x[1]>a+1e-9]
        if len(over)>2:
            print("QPU",p,[(round(x[0],2),round(x[1],2),x[2],sch.comm_index[x[2]], prog.ops[life[x[2]][2]].tag) for x in over]); break
