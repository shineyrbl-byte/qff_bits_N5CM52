import numpy as np, itertools
from dqc.partition import kernighan_lin, objective, static_partition, windowed_plan, hop_matrix
from dqc.benchmarks import qft
from dqc.network import make_network
rng = np.random.default_rng(1)
# brute-force check KL gain correctness: KL result must be a local optimum vs all swaps
for t in range(20):
    n, k = 7, 3
    W = rng.integers(0, 4, (n, n)); W = np.triu(W, 1); W = (W + W.T).astype(float)
    D = np.array([[0,1,2],[1,0,1],[2,1,0]], float)
    caps = [3,3,3]
    init = np.array([0,0,0,1,1,2,2])
    a = kernighan_lin(W, D, caps, init)
    U = np.zeros((n,k)); f = objective(W, D, U, a)
    # exhaustive optimum
    best = min(objective(W,D,U,np.array(x)) for x in itertools.product(range(3), repeat=n) if max(np.bincount(x, minlength=3))<=3)
    print(round(f,1), best, end=" | ")
print()
