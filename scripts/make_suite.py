"""Generate network configs and freeze the benchmark circuits to QASM (run once)."""
import json, os
from qiskit import qasm2
from dqc import benchmarks as B
from dqc.network import make_network

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
nets = {
    "net_2x5_all": make_network("net_2x5_all", 2, 5),
    "net_3x4_all": make_network("net_3x4_all", 3, 4),
    "net_3x5_all": make_network("net_3x5_all", 3, 5),
    "net_4x4_line": make_network("net_4x4_line", 4, 4, topology="line"),
    "net_4x4_ring": make_network("net_4x4_ring", 4, 4, topology="ring"),
}
for name, net in nets.items():
    json.dump(net.to_dict(), open(f"{ROOT}/configs/{name}.json", "w"), indent=2)

circuits = {
    "qft_8": B.qft(8, seed=1), "qft_12": B.qft(12, seed=2),
    "qv_8": B.quantum_volume(8, depth=4, seed=3), "qv_10": B.quantum_volume(10, depth=5, seed=4),
    "qaoa_10": B.qaoa(10, p=2, seed=5), "qaoa_12": B.qaoa(12, p=2, seed=6),
    "rcp_10": B.random_cp_fraction(10, depth=6, seed=7), "rcp_14": B.random_cp_fraction(14, depth=6, seed=8),
    "clustered_10": B.clustered(2, 5, bridges=2, depth=3, seed=9),
}
for name, c in circuits.items():
    open(f"{ROOT}/benchmarks/circuits/{name}.qasm", "w").write(qasm2.dumps(c.circuit))
suite = [
    ["qft_8", "net_2x5_all"], ["qft_12", "net_3x5_all"],
    ["qv_8", "net_2x5_all"], ["qv_10", "net_3x4_all"],
    ["qaoa_10", "net_3x4_all"], ["qaoa_12", "net_4x4_line"],
    ["rcp_10", "net_3x4_all"], ["rcp_14", "net_4x4_ring"],
    ["clustered_10", "net_2x5_all"],
]
json.dump([{"circuit": f"benchmarks/circuits/{c}.qasm", "network": f"configs/{n}.json"} for c, n in suite],
          open(f"{ROOT}/benchmarks/suite.json", "w"), indent=2)
for name, c in circuits.items():
    print(name, c.n, "qubits", len(c.two_qubit_ops), "CP gates", c.n_layers, "layers")
