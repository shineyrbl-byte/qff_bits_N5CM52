# Split the Circuit — a distributed quantum compiler with Qiskit and GenAI

**QFF 2026 Hackathon (IBM Qiskit Fall Fest, BITS Pilani Goa) — Advanced track, problem "Split the Circuit"**

| | |
|---|---|
| Team | `TEAM-N5CM52` (solo) |
| Member | Avisha Srivastava — f20240273@goa.bits-pilani.ac.in |
| Repository | `qff_bits_TEAM-N5CM52` (private) |

A complete software stack that makes a network of small simulated QPUs usable as one machine:

```
QuantumCircuit / QASM ──► IR (1q gates + CP(θ)) ──► partitioner ──► compiler ──► scheduler ──► controller (Qiskit Aer) ──► reconstruction + verification
                                          ▲  static Kernighan–Lin baseline      │ gate teleport (cat-entangler)      │ e-bits, comm qubits,     │ one global dynamic circuit (teleportation model)
         network config (JSON) ───────────┤  time-sliced KL + migrations         │ gate packing (one e-bit, many CPs)  │ link rates, message      │ independent fragments (cutting model)
                                          │  simulated annealing on true cost    │ state teleport + SWAP (migration)   │ latency, FIFO alloc.     │ signed quasi-probability reconstruction
                                          └─ GenAI proposal loop + validator     │ entanglement swapping (multi-hop)   │ → timeline, makespan     │ statevector fidelity, TVD, parity ± σ
                                                                                 │ gate cutting (6-term QPD, own)      │
```

## The quantum component (what is quantum here)

* **State teleportation** of a logical qubit between QPUs (Bell measurement + `if_test` Pauli corrections), used when the time-sliced partition moves a qubit.
* **Gate teleportation** of CP(θ) with the *cat-entangler / disentangler* (Eisert et al.): one e-bit creates a remote copy of a control qubit in the Z basis.
* **Gate packing**: every CP between that control and any qubit on the remote QPU re-uses the same e-bit while the control only sees Z-diagonal gates (proved and checked in `tests/`). QFT-8: one e-bit covers 5 remote gates.
* **Entanglement swapping** to create e-bits between QPUs that are not directly linked (line / ring networks).
* **Gate cutting** of CP(θ) by a quasi-probability decomposition derived and implemented from scratch (no cutting library): 6 local terms with signed coefficients, γ = 1 + 2|sin(θ/2)|. Small-angle QFT phases are cheap to cut (γ² ≈ 1.05–1.4), CZ is expensive (γ² = 9); the optimiser trades this off against e-bits.
* **Wire cutting** (8-term identity, from scratch): hand a qubit from one QPU to another with *no* e-bit; 10 independent fragment circuits replace the link.
* **Noise-aware compilation**: imperfect e-bits, waiting-time dephasing and gate errors; a fidelity estimate from the schedule (r = 0.96 against noisy Aer trajectories) can be added to the cost.
* **GenAI that finds new best plans**: Claude Opus found new best plans on 4/9 benchmarks (QV-8 −16 %, QV-10 −11 %) and, inside the search loop, beat the optimiser’s current best 33 times (random: 0), all accepted only after validation and Aer verification.
* **Real IBM quantum hardware**: the gate-teleportation protocols ran as dynamic circuits (mid-circuit measurement + feed-forward) on the 156-qubit `ibm_kingston`; gate packing cut the output error **4×** (TVD 0.11 vs 0.46), job `dbiolctep8hs73aob6ug`.
* **Qubit reuse** (§3.3): measure-and-reset finished logical qubits. A 12-qubit GHZ chain runs on 2 physical qubits, exactly.
* Everything executes on **Qiskit Aer** as dynamic circuits with QPU-local registers (`Q0_d`, `Q0_c`, …), mid-circuit measurements and classical feed-forward, and is checked against the original circuit.

## Quick start

```bash
uv venv --python 3.12 .venv && VIRTUAL_ENV=.venv uv pip install -r requirements.txt   # or: python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
export PYTHONPATH=src

python -m pytest -q tests                 # 19 correctness tests (a few seconds)
python scripts/demo.py                    # scripted walkthrough of every layer (~1 min)
# notebooks/walkthrough.ipynb             # the same walkthrough + extensions, with saved outputs
python scripts/make_figures.py            # figures + tables from saved results (no new jobs)

# full reproduction (minutes to ~1 h):
python scripts/run_experiments.py         # baseline vs ablation stages vs optimiser, Aer verification
python scripts/run_scaling.py             # scaling study (cost metrics, up to 24 qubits)
DQC_LLM_OFFLINE=1 python scripts/run_genai.py   # GenAI ablation v1 replayed from cached LLM responses
DQC_LLM_OFFLINE=1 python scripts/run_agent.py   # GenAI v2 (interleaved agent) ablation, replayed from cache
python scripts/run_noise.py               # noise-aware compilation + noisy Aer trajectories
python scripts/run_reuse.py               # qubit reuse, exact verification
python scripts/run_wirecut.py             # wire cutting, exact + shot reconstruction
python scripts/run_islands.py             # QPUs without quantum links: forced gate/wire cuts
python scripts/run_device_noise.py        # noise + timing calibrated on IBM devices
python scripts/run_hardware.py --backend fake_kingston          # protocols on a calibrated device model
python scripts/run_hardware.py --backend ibm_kingston --real    # ...and on real IBM hardware (saved account needed)
```

`run_genai.py` without `DQC_LLM_OFFLINE` makes new LLM calls through `ANTHROPIC_API_KEY` (Anthropic SDK) or, if no key is set, the local `claude` CLI. No credentials are stored in the repository.

## Inputs (documented formats)

* **Circuit**: any `QuantumCircuit` (`dqc.ir.normalize`) or an OpenQASM 2/3 file (`dqc.ir.from_qasm`). Benchmarks are frozen in `benchmarks/circuits/*.qasm`, generators in `src/dqc/benchmarks.py`.
* **Network**: JSON, e.g. `configs/net_4x4_line.json`:

```json
{ "name": "net_4x4_line",
  "qpus":  [{"name": "Q0", "data_capacity": 4, "comm_capacity": 2}, ...],
  "links": [{"a": 0, "b": 1, "ebit_rate": 0.25}, ...],          // e-bits per us, one at a time per link
  "durations": {"single_qubit": 0.05, "two_qubit": 0.3, "measure": 1.0, "reset": 0.5, "classical_latency": 1.0},
  "weights":   {"ebit": 1.0, "sampling": 1.0, "makespan": 0.05, "messages": 0.1},
  "tolerance": {"fidelity": 0.999, "tvd": 0.05}, "max_cuts": 2,
  "noise": {"ebit_fidelity": 0.97, "t_mem": 200.0, "p2": 0.002} }   // optional; weights.noise adds -ln F to the cost
```

Cost: `C = 1.0·N_ebit + 1.0·O_sampling + 0.05·T_makespan[us] + 0.1·N_messages` (same weights for every method).

## Repository layout

| path | contents |
|---|---|
| `src/dqc/ir.py` | normalisation to the CP IR, QASM loading |
| `src/dqc/network.py` | network model, paths for entanglement swapping |
| `src/dqc/partition.py` | interaction graph, multi-way Kernighan–Lin, time-sliced windowed KL |
| `src/dqc/compiler.py` | plan → physical program + communication plan (teleportation, packing, migration, cutting) |
| `src/dqc/scheduler.py` | communication manager + resource-aware event-driven scheduler |
| `src/dqc/cutting.py` | CP gate-cutting decomposition, overhead, variants |
| `src/dqc/controller.py` | Aer execution (global dynamic circuit / independent fragments), reconstruction, verification |
| `src/dqc/cost.py` | cost model + independent hard-constraint validator |
| `src/dqc/optimizer.py` | baseline, heuristic seeds, greedy cuts, simulated annealing |
| `src/dqc/genai.py` | LLM proposal → validation → evaluation → feedback loop (cached) |
| `src/dqc/agent.py` | GenAI v2: annealing interleaved with LLM / random / no kicks |
| `src/dqc/noise.py` | noise model, schedule-based fidelity estimate, Pauli-trajectory simulation |
| `src/dqc/wirecut.py` | wire cutting: fragments, signed reconstruction |
| `src/dqc/reuse.py` | logical qubit reuse (measure + reset), exact verification |
| `notebooks/` | executed walkthrough notebook |
| `explorer/` | interactive results explorer (`python -m http.server -d explorer`, then open http://localhost:8000) |
| `scripts/` | experiments, scaling, GenAI ablation, figures, demo |
| `results/` | saved metrics (`summary.json`, `table_*.md`, per-instance comm plans, timelines, per-QPU fragments in OpenQASM 3, GenAI logs, LLM cache) |
| `figures/` | plots produced by `make_figures.py` |
| `REPORT.md` | technical report (architecture, algorithms, assumptions, weights, results, GenAI ablation, limitations) |

## Originality, reused packages and AI assistance

* All code in this repository was written during the hackathon (29–31 Oct 2026). No pre-existing project code was used.
* Reused packages: Qiskit 2.6 (circuits, transpiler for input normalisation, `QuantumVolume`, QASM I/O), Qiskit Aer 0.18 (simulation), NumPy, SciPy, NetworkX (graphs, shortest paths, random regular graphs), Matplotlib. Gate cutting, teleportation primitives, gate packing, partitioning, scheduling and reconstruction are implemented here, not taken from `qiskit-addon-cutting` or any other library. Full pinned list: `requirements.txt`.
* AI assistance: the code and documentation were developed with the help of Claude Code (Anthropic) as a coding assistant. The GenAI *component of the product* (an LLM proposing partitions, `src/dqc/genai.py`) is described and ablated in `REPORT.md` §8; its raw prompts and responses are in `results/llm_cache/`.
* Problem statement and references: see `REPORT.md`.
