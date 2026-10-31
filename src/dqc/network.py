"""Simulated QPU network configuration (documented JSON format, see configs/)."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field

import networkx as nx


class InfeasiblePlan(Exception):
    pass


@dataclass
class QPU:
    name: str
    data_capacity: int      # data qubits (hold logical qubits)
    comm_capacity: int      # communication qubits (hold e-bit halves)


@dataclass
class Link:
    a: int
    b: int
    ebit_rate: float        # e-bits generated per time unit (one at a time per link)


@dataclass
class Durations:
    """Operation durations in microseconds."""
    single_qubit: float = 0.05
    two_qubit: float = 0.30
    measure: float = 1.00
    reset: float = 0.50
    classical_latency: float = 1.00   # one classical message QPU -> QPU


@dataclass
class Weights:
    """C = ebit*N_ebit + sampling*O_sampling + makespan*T_makespan + messages*N_messages"""
    ebit: float = 1.0
    sampling: float = 1.0
    makespan: float = 0.05
    messages: float = 0.1
    noise: float = 0.0      # weight on -ln(F_est) when the network has a noise model


@dataclass
class Network:
    name: str
    qpus: list
    links: list
    durations: Durations = field(default_factory=Durations)
    weights: Weights = field(default_factory=Weights)
    tolerance: dict = field(default_factory=lambda: {"fidelity": 0.999, "tvd": 0.05})
    max_cuts: int = 2
    noise: dict = None          # optional: {"ebit_fidelity", "t_mem", "p2", "p_meas"}, see noise.py
    allow_wire_cuts: bool = False   # let the optimiser replace migrations by wire cuts
    max_pack: int = 0               # >0: at most this many gates share one packed e-bit (readout-aware packing)

    def __post_init__(self):
        self.g = nx.Graph()
        self.g.add_nodes_from(range(len(self.qpus)))
        for l in self.links:
            self.g.add_edge(l.a, l.b, rate=l.ebit_rate, time=1.0 / l.ebit_rate)
        # QPUs without a quantum path between them can still exchange classical messages:
        # operations between them must then be covered by gate cuts or wire cuts.
        self._paths = dict(nx.all_pairs_dijkstra_path(self.g, weight="time"))

    @property
    def k(self) -> int:
        return len(self.qpus)

    @property
    def total_data(self) -> int:
        return sum(q.data_capacity for q in self.qpus)

    def path(self, a: int, b: int) -> list:
        """Cheapest QPU path for an e-bit between a and b (entanglement swapping if > 1 hop)."""
        if b not in self._paths[a]:
            raise InfeasiblePlan(f"no quantum link between QPU {a} and QPU {b}")
        return self._paths[a][b]

    def linked(self, a: int, b: int) -> bool:
        return b in self._paths[a]

    @property
    def wire_cuts_enabled(self) -> bool:
        return self.allow_wire_cuts or any(not self.linked(a, b) for a in range(self.k) for b in range(self.k))

    def ebit_time(self, a: int, b: int) -> float:  # noqa: D401
        return self.g.edges[a, b]["time"]

    def hops(self, a: int, b: int) -> int:
        return len(self.path(a, b)) - 1

    # ------------------------------------------------------------------ io
    @classmethod
    def from_dict(cls, d: dict) -> "Network":
        return cls(
            name=d["name"],
            qpus=[QPU(**q) for q in d["qpus"]],
            links=[Link(**l) for l in d["links"]],
            durations=Durations(**d.get("durations", {})),
            weights=Weights(**d.get("weights", {})),
            tolerance=d.get("tolerance", {"fidelity": 0.999, "tvd": 0.05}),
            max_cuts=d.get("max_cuts", 2),
            noise=d.get("noise"),
            allow_wire_cuts=d.get("allow_wire_cuts", False),
            max_pack=d.get("max_pack", 0),
        )

    @classmethod
    def from_json(cls, path: str) -> "Network":
        with open(path) as f:
            return cls.from_dict(json.load(f))

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "qpus": [asdict(q) for q in self.qpus],
            "links": [asdict(l) for l in self.links],
            "durations": asdict(self.durations),
            "weights": asdict(self.weights),
            "tolerance": self.tolerance,
            "max_cuts": self.max_cuts,
            **({"noise": self.noise} if self.noise else {}),
            **({"allow_wire_cuts": True} if self.allow_wire_cuts else {}),
            **({"max_pack": self.max_pack} if self.max_pack else {}),
        }


def make_network(name, k, data, comm=2, topology="all", rate=0.25, **kw) -> Network:
    qpus = [QPU(f"Q{i}", data, comm) for i in range(k)]
    if topology == "all":
        pairs = [(i, j) for i in range(k) for j in range(i + 1, k)]
    elif topology == "line":
        pairs = [(i, i + 1) for i in range(k - 1)]
    elif topology == "ring":
        pairs = [(i, (i + 1) % k) for i in range(k)] if k > 2 else [(0, 1)]
    else:
        raise ValueError(topology)
    return Network(name, qpus, [Link(a, b, rate) for a, b in pairs], **kw)
