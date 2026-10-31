# Split the Circuit — technical report

Team `TEAM-N5CM52` (solo: Avisha Srivastava). QFF 2026 Hackathon, Advanced track.

## 1. Architecture

```
            ┌────────────┐   ┌──────────────┐   ┌────────────┐   ┌─────────────┐   ┌──────────────────────┐
 circuit ──►│ IR (ir.py) │──►│ partitioner  │──►│ compiler   │──►│ scheduler   │──►│ controller (Aer)     │
 network ──►│ 1q + CP(θ) │   │ KL / sliced /│   │ PhysOps +  │   │ + comm.     │   │ dynamic circuit or   │
  (JSON)    └────────────┘   │ SA / GenAI   │   │ comm plan  │   │ manager     │   │ fragments → stitch   │
                             └──────▲───────┘   └────────────┘   └─────────────┘   └──────────┬───────────┘
                                    │  cost C + hard-constraint validator (cost.py)           │ fidelity / TVD /
                                    └──────────────────────────────────────────────────────────┘ parity ± σ
```

Every optimiser (baseline, heuristics, simulated annealing, the LLM) produces the same object, a **Plan**:
slice boundaries in circuit layers, a qubit→QPU table for every slice, and the set of CP gates covered by
cutting. A plan is always scored by *compiling and scheduling it for real*; there is no proxy cost.

## 2. Intermediate representation

Inputs (QuantumCircuit or QASM) are transpiled once to `{u, rz, h, …} ∪ {cx, cz, cp, rzz, swap}` and every
two-qubit gate is rewritten to **CP(θ)** (CX = H·CP(π)·H, CZ = CP(π), RZZ(θ) = RZ(θ)⊗RZ(θ)·CP(−2θ),
SWAP = 3 CX). CP is symmetric and diagonal on both qubits, which gives two simplifications:

* either operand can act as the "control" of a gate teleportation, so the compiler chooses the endpoint that
  maximises packing;
* one cutting decomposition covers every two-qubit gate.

Each single-qubit gate is labelled *diagonal* or not; packing depends on this label. Benchmarks are frozen
as QASM after normalisation, because Qiskit's unitary synthesis is not bit-reproducible across runs.

## 3. Network model, durations and weights

The network is given by QPUs (data capacity, communication capacity), links (e-bit rate), operation
durations and cost weights (see README for the JSON format). Values used in all experiments:

| quantity | value |
|---|---|
| 1q gate / 2q gate / measure / reset | 0.05 / 0.30 / 1.0 / 0.5 µs |
| classical message latency | 1.0 µs |
| e-bit generation per link | rate 0.25 µs⁻¹ (4 µs per e-bit, ≫ a local 2q gate), one at a time per link |
| communication qubits per QPU | 2 |
| cost weights | w₁ = 1 (per e-bit), w₂ = 1 (O_sampling), w₃ = 0.05 (per µs of makespan), w₄ = 0.1 (per message) |
| max cuts per plan | 2 (bounds the 6^k cut variants) |
| tolerances | statevector fidelity ≥ 0.999; TVD within the shot-noise floor; parity within 3σ for cut plans |

No organiser defaults for weights or durations were provided, so these are our own choices. Every
method in every comparison uses the same values.

Networks: `net_2x5_all`, `net_3x4_all`, `net_3x5_all` (all-to-all), `net_4x4_line` and `net_4x4_ring`
(sparse; remote operations between non-adjacent QPUs need entanglement swapping).

## 4. Partitioning

**Interaction graph.** Vertices are logical qubits. The weight `w_ij` is the number of CP gates between
i and j in the window considered. After normalisation every two-qubit gate is exactly one CP, so the cut
weight counts non-local gates. On sparse networks a cut edge between QPUs a and b is multiplied by
`hops(a, b)`, the number of e-bits one remote interaction consumes there.

**Static baseline: multi-way Kernighan–Lin.** Free slots are modelled as dummy vertices with no edges,
so a swap with a dummy is a move and capacities are always respected. Each pass tentatively performs the
best unlocked swap (even with negative gain), locks both nodes, and finally applies the prefix with the
largest cumulative gain. Greedy growth from 4 seeds provides the starting points. On random 7-node
instances KL matched the brute-force optimum in 13/20 cases and was within 3 in the rest (checked during
development). The **baseline** is this partition, compiled with *one e-bit per remote gate*: no packing,
no migrations, no cuts.

**Time-sliced partition.** Layers are split into S slices holding roughly equal numbers of CP gates. Each
slice is partitioned by KL on its own interaction graph plus an exponentially decayed look-ahead of later
slices. A unary term `λ·hops(prev, new)` makes moving a qubit away from its previous QPU cost something,
so reassignment is never free. S ∈ {2, 3, 4} and λ ∈ {1, 2} produce the heuristic seeds.

**Optimiser.** Starting from the best seed, it greedily cuts the non-local gate that lowers C the most,
then runs simulated annealing. The moves are:
- move a qubit to another QPU over a slice range, swapping with an occupant if that QPU is full;
- swap two qubits;
- copy one slice's assignment onto the next, which removes migrations;
- toggle a cut on a non-local gate, sampled with weight ∝ γ⁻⁴ so cheap gates are tried first.

Each move is scored by a full compile and schedule. The budget is counted in evaluator calls.

## 5. Non-local operations

All primitives are emitted as QPU-local physical operations plus explicit e-bit, message and correction
operations. Every primitive is verified by statevector simulation over random measurement branches
(`tests/test_dqc.py`).

**State teleportation (migration).** An e-bit (cA, cB) is created. QPU A performs CX(q, cA), H(q) and
measures q and cA (2 bits). One message goes A→B, then QPU B applies X^{m₂} and Z^{m₁} to cB. A local
SWAP moves the state into a free data slot that is in |0⟩. q and cA are reset and reused. Cost: 1 e-bit
per hop, 1 message.

When two full QPUs exchange qubits, the cycle is broken by letting one state wait ("held") in a
communication qubit until the other side has teleported out.

**Gate teleportation (cat-entangler).** For control c on QPU A and remote QPU R: an e-bit (cA, cR) is
created, A performs CX(c, cA) and measures cA (bit m), sends m to R, and R applies X^m to cR. Now
α|0⟩_c|0⟩_cR + β|1⟩_c|1⟩_cR, so cR is a Z-basis copy of c, and any CP(θ)(c, t) with t on R is executed
locally as CP(θ)(cR, t). The disentangler is H(cR) and a measurement (bit m′) on R, a message R→A, and
Z^{m′} on c. Cost: 1 e-bit per hop, 2 messages.

**Gate packing.** One cat-entangled copy serves every CP between c and any qubit on R, provided that
between those gates c undergoes only **Z-diagonal** operations. These include RZ/P/S/T, CP with local
partners, CP with other remote QPUs (separate copies), and cut-side measurements in Z. The reason is that
diagonal operations commute with the copy map |x⟩_c → |x⟩_c|x⟩_cR. A non-diagonal gate on c (H, RX,
SX, U), a slice boundary, or eviction (see §6) closes the group. The compiler picks the control endpoint
by look-ahead: whichever endpoint has more upcoming packable partners on the other QPU. Verified exactly
in `test_gate_packing_shares_one_ebit`: 3 remote gates use 1 e-bit, fidelity 1.

**Entanglement swapping.** When QPUs a and b are not linked, one e-bit per link of the shortest path is
generated. Each intermediate QPU performs a Bell measurement on its two halves and sends the 2 bits to
the endpoint, which applies the accumulated X/Z corrections. This consumes `hops` e-bits.

**Gate cutting (implemented from scratch).** First,
CP(θ) = e^{iθ/4} · RZ(θ/2)⊗RZ(θ/2) · exp(iφ Z⊗Z) with φ = θ/4. Writing U = cos φ I + i sin φ ZZ,

U ρ U† = cos²φ ρ + sin²φ (ZZ)ρ(ZZ) + i sinφ cosφ [ZZ, ρ].

With P± = (I ± Z)/2, the measure-and-sign channel M(ρ) = P₊ρP₊ − P₋ρP₋ = ½(Zρ + ρZ), and
R± = e^{±iπ/4 Z}:

(R₊·R₊† − R₋·R₋†)(ρ) = i[Z, ρ].

A short calculation then gives

i[Z₁Z₂, ρ] = (M₁ ⊗ (R₊ − R₋)₂)(ρ) + ((R₊ − R₋)₁ ⊗ M₂)(ρ),

so CP(θ) is a signed sum of **six products of local operations**:

| coefficient | QPU A | QPU B |
|---|---|---|
| cos²φ | I | I |
| sin²φ | Z | Z |
| +sinφ cosφ | M | R₊ |
| −sinφ cosφ | M | R₋ |
| +sinφ cosφ | R₊ | M |
| −sinφ cosφ | R₋ | M |

Here M is a mid-circuit Z measurement whose outcome multiplies the estimator by (−1)^m. The normalisation
is γ = Σ|c| = 1 + 2|sin(θ/2)|, and the sampling cost grows as γ². `cutting._channel_check` verifies the
identity as a channel on random density matrices to 1e-16.

Reported overhead: O_sampling = Π γᵢ² − 1, i.e. the extra shots relative to the uncut circuit.
Reconstruction draws shots for each joint variant in proportion to |coefficient| (total shots = base × Πγ²)
and sums the signed estimates. Uncertainty is estimated by bootstrap.

## 6. Communication manager and scheduler

The compiler emits physical operations in program order. The scheduler is event-driven:

* an operation starts once its explicit dependencies are done (measurement → message → correction) and
  once the previous operation on every physical qubit or communication token it touches has finished;
* an **e-bit generation** occupies the link for 1/rate. It also needs a free communication qubit at
  **both** ends from the start of generation until the token is released (reset or swap-out), so the
  scheduler never uses an e-bit before it exists and never exceeds the communication capacity;
* communication qubits are granted **first-come-first-served in program order per QPU**;
* a **classical message** takes the configured latency, and the correction waits for it.

E-bits have no data dependencies, so they are generated as early as resources allow. Entanglement is
therefore pre-distributed while the QPUs compute (visible in `figures/timeline_qft_8.png`).

*Deadlock freedom.* The compiler reserves communication capacity: before a transient need (sender half,
intermediate Bell pair) it evicts, i.e. closes, the oldest open packing groups held on that QPU, so that
held + needed ≤ capacity. Combined with FIFO granting, every request waits only for operations earlier in
program order, so the program-earliest unfinished operation can always progress. The scheduler still
detects deadlock and raises an infeasibility error as a safety net.

Output: start and end times for every operation, the communication-qubit index assigned to every e-bit
half, the makespan, and peak data and communication occupancy per QPU (`results/instances/*/timeline.json`).

**Independent validator** (`cost.validate`). It re-derives every hard constraint from the timeline and does
not trust the scheduler:
- data capacity;
- communication occupancy from token lifetimes, plus no double-booked communication qubit;
- no e-bit used before generation ends;
- messages sent only after their measurements, and corrections run only after message arrival;
- no physical qubit running two operations at once.

During development it caught a real issue (sub-ns float overlap at release/grant instants), fixed with an
explicit tolerance. All optimiser outputs and every GenAI proposal pass through it.

## 7. Controller and reconstruction (Qiskit Aer)

**Teleportation model.** The schedule becomes one global dynamic circuit with QPU-local registers
(`Q0_d`, `Q0_c`, …), e-bit preparation (H + CX between communication qubits on the two QPUs, standing in
for the physical link), `measure`, `reset` and `if_test` corrections, emitted in scheduled start-time
order. Final measurements are mapped back to logical order.

For simulation speed a compressed layout reuses a wire once its physical qubit has been reset. This is
interval colouring over lifetimes, so the wire count equals the peak number of live physical qubits. It is
the same physics, because a fresh wire and a reset qubit are both |0⟩. Per-QPU fragments are also
exported with faithful registers in OpenQASM 3 (`results/instances/*/fragment_Q*.qasm`).

**Cutting model.** When every non-local gate is cut, each QPU's fragment variants run as *independent*
circuits; there is no quantum link at all. Each fragment yields a signed marginal over its logical qubits
and its cut-measurement signs. The joint quasi-distribution is Σ_v c_v Π_f q_{f,v}(x_f), and fragments
are shared between variants that need the same local labels (50 fragment runs instead of 36 × 2 for 2
cuts). Plans mixing teleportation with a few cuts run each cut variant as a global dynamic circuit and
combine the results with the signed coefficients. The two procedures are kept separate in code
(`run_shots` vs `run_fragments`).

**Verification metrics.**

1. **Statevector fidelity.** Single-shot runs with different seeds sample different mid-circuit outcome
   branches. For each branch the logical amplitudes are extracted at the final wires. We check
   |⟨ψ_ideal|ψ⟩|² ≥ 0.999 and that the norm of the logical subspace is 1, which means every ancilla and
   communication qubit is back in |0⟩. For cut plans this runs on every combination of the non-measuring
   cut terms (I⊗I, Z⊗Z), whose exact logical reference is known. This checks the whole teleportation layer
   of cut plans exactly.
2. **Shot-based TVD** of the logical output distribution, compared with the *shot-noise floor*, i.e. the
   TVD of an ideal sampler with the same number of shots. Dynamic circuits are simulated shot by shot, so
   circuits needing more than 14 simulator wires use 1000 shots, or 300 above 18 wires. The floor is
   computed for the same shot count.
3. For cut reconstructions, the **global parity ⟨Z⊗…⊗Z⟩**, which is sensitive to correlations across
   fragments, compared with the exact value within 3 bootstrap σ.

A run that violates any hard constraint is marked invalid regardless of its output.

## 8. Results

Nine benchmarks covering the four required families (plus a clustered circuit for the cutting model):
8–14 logical qubits on 2–4 QPUs with 4–5 data qubits each, including two sparse networks. Every number
below is in `results/summary.json` and is reproduced by `scripts/make_figures.py`. The optimiser budget is
1000 evaluator calls with seed 0.

![cost by stage](figures/cost_by_stage.png)

### 8.1 Performance (baseline → each added mechanism → full optimiser)

The full table, including all four stages, is in `results/table_benchmarks.md`.

| instance | network | baseline C | optimised C | Δ | e-bits base → opt | e-bits / 2q gate | messages | makespan µs | cuts (O_sampling) | migrations |
|---|---|---|---|---|---|---|---|---|---|---|
| qft_8 | 2×5 all | 21.38 | **5.98** | −72 % | 15 → 4 | 0.54 → 0.14 | 30 → 6 | 67.6 → 23.4 | 1 (0.21) | 2 |
| qft_12 | 3×5 all | 61.86 | **30.28** | −51 % | 45 → 22 | 0.68 → 0.33 | 90 → 35 | 157.2 → 93.2 | 2 (0.11) | 9 |
| qv_8 | 2×5 all | 25.67 | **9.53** | −63 % | 18 → 7 | 0.38 → 0.15 | 36 → 8 | 81.4 → 34.5 | 0 | 6 |
| qv_10 | 3×4 all | 45.20 | **23.52** | −48 % | 33 → 17 | 0.44 → 0.23 | 66 → 26 | 112.1 → 54.2 | 2 (1.21) | 8 |
| qaoa_10 | 3×4 all | 16.50 | **14.14** | −14 % | 12 → 10 | 0.40 → 0.33 | 24 → 20 | 41.9 → 42.9 | 0 | 0 |
| qaoa_12 | 4×4 **line** | 21.95 | **20.85** | −5 % | 16 → 15 | 0.44 → 0.42 | 30 → 28 | 59.0 → 60.9 | 0 | 0 |
| rcp_10 | 3×4 all | 19.34 | **16.71** | −14 % | 14 → 12 | 0.47 → 0.40 | 28 → 20 | 50.7 → 35.5 | 1 (0.93) | 4 |
| rcp_14 | 4×4 **ring** | 32.01 | **30.72** | −4 % | 24 → 23 | 0.57 → 0.55 | 45 → 40 | 70.2 → 55.7 | 1 (0.93) | 4 |
| clustered_10 | 2×5 all | 3.04 | 3.04 | 0 % | 2 → 2 | 0.08 | 4 | 12.8 | 0 | 0 |

Totals: **179 → 112 e-bits (−37 %)** and 353 → 187 classical messages (−47 %). Peak communication-qubit
occupancy is 2 on every QPU (= capacity) and data occupancy never exceeds capacity. All 36 plans
(9 instances × 4 stages) pass the independent validator.

What each mechanism buys (figure above):

* **Gate packing** is decisive for QFT: every qubit has one long Z-diagonal run of controlled phases. On
  qft_8 it cuts e-bits from 15 to 9 on the *same* partition. It gives nothing for QV, whose random SU(4)
  blocks break diagonal runs after every gate.
* **Time-sliced partitioning** gives the largest gain on QV (qv_8: 18 → 7 e-bits). Moving 6 qubits at 1
  e-bit each is far cheaper than keeping a static cut through a dense, changing interaction pattern. On
  QFT it pairs with packing: a migration makes a later diagonal run local.
* **Gate cutting** is cheapest for small-angle gates, where γ² ≈ 1.05–1.4 costs less than an e-bit plus
  2 messages, e.g. the CP(π/64) and CP(π/512) phases of qft_12 (O_sampling = 0.11 for two cuts). Where
  the optimiser accepts a larger overhead (O ≈ 0.9–1.2 on qv_10, rcp_10, rcp_14), the cut also removes e-bits,
  messages and waiting time, and the weighted sum is lower overall.
* **QAOA on sparse networks and random CP circuits gain little.** 3-regular graphs have a near-optimal
  static min-cut, and their RZZ gates sit between non-diagonal mixer layers, so there is nothing to pack.
  On line and ring networks every remote gate between non-neighbours costs 2 e-bits (entanglement
  swapping), so the optimiser keeps the static layout and only shortens the schedule. We report these
  cases honestly; the structure of the circuit sets the limit on the gain.
* **clustered_10** is already optimal for the baseline (2 bridge gates → 2 e-bits). It is used for the
  cutting-only execution model (§8.3).

### 8.2 Correctness (Qiskit Aer)

Full table: `results/table_verification.md`. Baseline and optimised plans of all 9 instances pass, 18/18:

* **Statevector fidelity = 1.000000000** (min over 3 random measurement branches; for cut plans over
  every I/Z cut-term combination) with ancilla norm 1. The global dynamic circuits use 12–22 simulator
  wires.
* **Shot-based TVD** is at the shot-noise floor in every case, e.g. qft_8: 0.0576 vs floor 0.0623 at
  4000 shots; qv_8: 0.0847 vs 0.0887. For ≥ 16 wires the shot count is lower (dynamic circuits are
  simulated shot by shot), so both TVD and floor are large, but they agree (rcp_14: 0.765 vs 0.814 at
  596 shots). The fidelity check is the primary, exact metric.
* **Cut reconstructions** (signed quasi-probability over 6^k variants): the parity estimate lies within
  1–2 σ of the exact value (qft_12: −0.020 ± 0.034 vs 0.001; qv_10: −0.006 ± 0.031 vs −0.027).

### 8.3 Circuit-cutting execution model (independent fragments)

`clustered_10` on 2 QPUs with **both** bridge gates CP(π/4) cut (γ² = 3.12 each, total overhead 9.7×) needs no e-bits, no
messages and no quantum link. QPU 0 and QPU 1 each run 25 distinct fragment variants: 50 independent
circuits (10⁶ shots in total) instead of 72 (36 joint variants × 2 fragments), because variants sharing local labels share runs. The stitched quasi-distribution has
**TVD 0.019** to the exact distribution, and the parity estimate is **0.0212 vs exact 0.0195**.

### 8.4 Scaling

![scaling](figures/scaling.png)

Cost metrics only (no simulation), with ⌈n/5⌉ QPUs of 5 data qubits, budget 500. The QFT advantage
grows in absolute terms (24 qubits: 230 → 177 e-bits). Optimising a 276-gate circuit takes 37 s; the
cost per evaluation (full compile + schedule) is a few ms to 70 ms. Random-CP and QAOA gains stay small,
for the structural reasons in §8.1. `results/scaling.json`.

### 8.5 Schedule

![timeline](figures/timeline_qft_8.png)

E-bit generation (4 µs, the slowest operation) starts at t = 0 on both QPUs and overlaps with local
computation. The makespan of qft_8 is 23.4 µs, dominated by e-bit generation and the 1 µs message
latencies of the teleportation corrections.

## 9. GenAI component and ablation

**What the LLM does.** It acts as a *plan proposer* (`src/dqc/genai.py`). The prompt contains:
- the network (capacities, links, hop matrix, durations, weights);
- the compiler's rules (packing, migration cost, cutting cost γ²);
- a per-slice interaction list with the **packable diagonal runs** spelled out;
- the 20 cheapest gates to cut;
- the best deterministic heuristic plan and its cost breakdown.

It returns JSON with 4 candidate plans per round: slice bounds, a qubit→QPU table per slice, and cut
gate ids. Each candidate is
1. parsed into a `Plan` and statically checked (shape, QPU indices, capacities, bounds, cut ids, max cuts);
2. compiled and scheduled, and checked by the independent validator;
3. scored with the same cost function.

Rejections and cost breakdowns are fed back for the next round (3 rounds). Packing, scheduling,
evaluation and validation are deterministic code. **The LLM contributes candidate assignments and cut
choices only.** Model: Claude Sonnet via the `claude` CLI. All 27 prompts and responses are cached in
`results/llm_cache/`, so the ablation replays offline (`DQC_LLM_OFFLINE=1`).

**Validity.** 105/108 proposals were valid. The 3 rejected ones exceeded a QPU's data capacity in some
slice and were caught by the static check; the rejection was fed back to the model.

**Ablation.** Same instances, network, weights, evaluator, and a budget of **300 evaluator calls** per run.
LLM proposals evaluated in the loop count against the budget. 3 annealing seeds each.

![genai ablation](figures/genai_ablation.png)

| instance | best raw LLM vs reference | noGenAI | GenAI+SA | SA←static | SA←LLM |
|---|---|---|---|---|---|
| qft_8 | 11.53 vs 11.21 | **6.38** | 6.85 | 7.47 | 9.89 |
| qft_12 | **31.58** vs 34.38 | **29.93** | 31.02 | 35.55 | 31.44 |
| qv_8 | 9.53 = 9.53 | 9.53 | 9.53 | 24.04 | 9.53 |
| qv_10 | **23.52** vs 24.88 | 23.52 | 23.52 | 42.55 | 23.52 |
| qaoa_10 | 16.43 vs 16.50 | **15.74** | 16.37 | 15.74 | 15.99 |
| qaoa_12 | 21.71 vs 21.73 | **21.42** | 21.71 | 21.42 | 21.71 |
| rcp_10 | **18.51** vs 19.32 | 18.58 | **17.50** | 18.67 | **17.50** |
| rcp_14 | 31.03 vs 31.41 | **30.74** | 31.03 | 30.08 | 31.03 |
| clustered_10 | 3.04 = 3.04 | 3.04 | 3.04 | 3.04 | 3.04 |

(mean over 3 seeds; full table with evaluations-to-best in `results/table_genai.md`)

Findings:

1. **The LLM is a good proposer of plans.** In 6/9 instances its best proposal beats the heuristic plan it
   was shown. On qv_10 it reaches **23.52, the same optimum the full annealer finds**, within 12 proposals.
   On rcp_10 its plan leads to the **best result of any method** (17.50 vs 18.58 without GenAI, 6 % lower,
   reached in 97 instead of 300+ evaluations). That plan used a placement the local-search moves did not
   reach within budget.
2. **The LLM's seed fixes where annealing starts.** Starting the annealer from the LLM's plan always beats
   starting it from the static plan when the static start is poor (qv_8: 9.53 vs 24.04; qv_10: 23.52 vs
   42.55). On qft_8 and qft_12, however, the LLM plan pulls GenAI+SA into a worse basin than the heuristic
   seeds alone (6.85 vs 6.38, 31.02 vs 29.93). Because 12 of the 300 evaluations go to checking
   proposals, GenAI+SA also has slightly less search budget.
3. **Net effect: GenAI helps on 1/9 instances (rcp_10), ties on 3, and is slightly worse on 5.** We do
   not claim a general improvement. The deterministic pipeline (KL seeds + windowed time slicing + greedy
   cuts + annealing) already captures most of the structure. The LLM is most useful as a *diversifier*
   that proposes qualitatively different layouts, and should be one seed among several rather than the
   preferred one. A straightforward improvement, not done for lack of time, is to give it the annealer's
   best plan in each round instead of only the initial heuristic plan.
4. LLM latency (20–250 s per round) dwarfs evaluator time (≈ 1–70 ms per plan). We report *evaluator
   calls* as the search-cost measure and list wall-clock separately in `results/genai/*.json`.

### 9.1 GenAI v2: the LLM inside the search loop

Version 1 showed the LLM only the initial heuristic plan. Version 2 (`src/dqc/agent.py`) puts it
*inside* the search, as the brief suggests ("an agent that proposes a partition, calls a cost
evaluator and correctness validator, reads the feedback, and iterates"):

1. Annealing runs for a phase.
2. The LLM sees the annealer's **current best plan**, a **coverage report** for that plan, and the
   validator's feedback on its earlier proposals. The coverage report lists which packed groups cover
   only one gate (wasted e-bits) and which migrations and cuts the plan uses.
3. The LLM proposes 4 plans. The next phase anneals half from the best proposal and half from the
   incumbent.
4. Steps 1–3 repeat for 3 rounds within a budget of 400 evaluator calls.

**Ablation with a diversification control.** The only variable is the source of the injected plans:
*no kicks* (pure annealing), *random kicks* (the incumbent perturbed by 6–12 random moves), or *LLM
kicks*. Everything else is identical: 9 instances × 2 seeds, same budget and annealing schedule, and
every kick validated and counted against the budget.

| instance | no kicks | random kicks | LLM kicks | LLM kicks that beat the incumbent | valid LLM proposals |
|---|---|---|---|---|---|
| qft_8 | **5.98** | **5.98** | **5.98** | 1 | 20/24 |
| qft_12 | 29.42 | 29.40 | **29.39** | 0 | 20/20 |
| qv_8 | **9.53** | **9.53** | **9.53** | 0 | 24/24 |
| qv_10 | **23.52** | **23.52** | **23.52** | 0 | 24/24 |
| qaoa_10 | **14.78** | **14.78** | 15.43 | 5 | 24/24 |
| qaoa_12 | **21.28** | **21.28** | **21.28** | 0 | 24/24 |
| rcp_10 | **17.83** | 18.45 | 18.15 | 6 | 24/24 |
| rcp_14 | 30.74 | 30.74 | **30.72** | 1 | 22/24 |
| clustered_10 | **3.04** | **3.04** | **3.04** | 0 | 22/24 |

(mean final cost over 2 seeds; bold = best)

* **The LLM finds improvements that random variety does not.** At the moment they were injected,
  **13 of 212 LLM proposals beat the annealer's incumbent**, versus **0 of 216 random kicks**. The
  incumbents improved were on rcp_10 (6), qaoa_10 (5), qft_8 (1) and rcp_14 (1). 204/212 proposals
  were valid; the rest exceeded a QPU's capacity and were rejected by the validator.
* **Final quality is mostly unchanged.** Per run, LLM kicks vs no kicks: 4 better, 12 equal, 2 worse.
  LLM kicks vs random kicks: 5 better, 12 equal, 1 worse. The gains are small (qft_12 29.39 vs 29.42,
  rcp_14 30.72 vs 30.74). The losses are on qaoa_10 (15.43 vs 14.78) and rcp_10 (18.15 vs 17.83):
  annealing from the LLM's better point used budget that pure annealing spent finding an even better
  region later.
* **Cost.** About 33 minutes of LLM time in total (37 s per call on average), against milliseconds per
  evaluator call.

**Conclusion.** The LLM makes a real contribution: it is the only source of non-local improvements
the annealer had not found, and every one of them passed the deterministic validator. On these
instances, however, a well-tuned deterministic search under the same evaluator budget reaches
essentially the same final cost. We do not attribute the optimiser's results to the LLM.
`results/agent/*.json`, `scripts/run_agent.py`, `results/table_agent.md`.

### 9.1b The in-the-loop agent with Claude Opus

The §9.1 experiment was repeated with Claude Opus as the kick source: same seeds, budget, annealing
schedule and validator (`results/agent_opus/`, 0 failed calls, ≈ 48 min of LLM time). A first attempt
was discarded because 52/54 calls had failed while the account's usage limit was reached; those runs
had effectively no LLM, and none of their numbers are reported.

| instance | no kicks | random kicks | Sonnet kicks | Opus kicks |
|---|---|---|---|---|
| qft_8 | **5.98** | **5.98** | **5.98** | **5.98** |
| qft_12 | 29.42 | 29.40 | **29.39** | 29.40 |
| qv_8 | 9.53 | 9.53 | 9.53 | **8.02** |
| qv_10 | 23.52 | 23.52 | 23.52 | **22.51** |
| qaoa_10 | **14.78** | **14.78** | 15.43 | 15.43 |
| qaoa_12 | **21.28** | **21.28** | **21.28** | **21.28** |
| rcp_10 | 17.83 | 18.45 | 18.15 | **16.48** |
| rcp_14 | 30.74 | 30.74 | 30.72 | **30.72** |
| clustered_10 | **3.04** | **3.04** | **3.04** | **3.04** |
(mean final cost over 2 seeds; bold = best)

| kick source | proposals beating the annealer's incumbent | final cost vs no kicks (better / equal / worse, 18 runs) |
|---|---|---|
| random | 0 / 216 | — |
| Sonnet | 13 / 212 | 4 / 12 / 2 |
| **Opus** | **33 / 216** | **9 / 7 / 2** |

With Opus in the loop the agent is **better than pure annealing in half of all runs**: qv_8
8.02 vs 9.53 (−16 %), rcp_10 16.48 vs 17.83 (−8 %), qv_10 22.51 vs 23.52 (−4 %). The rcp_10 result
(16.48) is also below the full 1000-evaluation optimiser of §8 (16.71), so it is a new best-known plan.
It only loses on qaoa_10 (15.43 vs 14.78). 203/216 proposals were valid; the rest were rejected by the
validator.

### 9.2 Model comparison: Claude Opus vs Claude Sonnet

The v1 loop (§9: 3 rounds × 4 proposals, the same prompts, validator and budget) was re-run with
**Claude Opus** (`DQC_LLM_MODEL=opus`; `results/genai_opus/`, ≈ 60 min of LLM time).

| instance | reference | best raw proposal: Sonnet / Opus | full optimiser (§8, 1000 evals) | valid: Sonnet / Opus |
|---|---|---|---|---|
| qft_8 | 11.21 | 11.53 / 8.85 | **5.98** | 11/12 / 11/12 |
| qft_12 | 34.38 | 31.58 / 31.58 | **30.28** | 12/12 / 12/12 |
| qv_8 | 9.53 | 9.53 / **8.02** | 9.53 | 12/12 / 12/12 |
| qv_10 | 24.88 | 23.52 / **20.91** | 23.52 | 12/12 / 12/12 |
| qaoa_10 | 16.50 | 16.43 / 16.40 | **14.14** | 11/12 / 12/12 |
| qaoa_12 | 21.73 | 21.71 / 21.71 | **20.85** | 11/12 / 12/12 |
| rcp_10 | 19.32 | 18.51 / 18.23 | **16.71** | 12/12 / 12/12 |
| rcp_14 | 31.41 | 31.03 / **29.62** | 30.72 | 12/12 / 12/12 |
| clustered_10 | 3.04 | 3.04 / 3.04 | 3.04 | 12/12 / 12/12 |

* **Opus is the stronger proposer.** It beat the reference plan on 8/9 instances (Sonnet 6/9), and
  107/108 of its proposals were valid.
* **On 3/9 instances Opus's raw plans beat the full deterministic optimiser,** even at 1000 evaluations:
  qv_8 **8.02 vs 9.53 (−16 %)**, qv_10 **20.91 vs 23.52 (−11 %)**, rcp_14 **29.62 vs 30.72 (−4 %)**.
  All three were re-verified on Aer: statevector fidelity 1.000000, no constraint violations
  (`results/genai_opus_verified.json`). Its stated reasoning is specific and matches what the plans do:
  > qv_8: "Best layout so far, with the last boundary moved later so the q0/q5 teleports overlap idle
  > time and shorten the makespan."
  > rcp_14: "in slice 1 qubit 8 goes to QPU3 next to 13 … the two 8-13 gates become local; e-bit total
  > unchanged, fewer messages."
* On the other 6 instances the deterministic optimiser stays better or equal (QFT and QAOA especially),
  and annealing seeded with Opus plans under the 300-evaluation ablation budget is better on 4, worse
  on 4 and equal on 1.

**Updated conclusion for the GenAI component.** The LLM's contribution grows with model capability.
Sonnet mainly diversifies (§9, §9.1). Opus produces **new best-known plans on four benchmarks**
(qv_8, qv_10, rcp_14, rcp_10) that the deterministic search did not find, and inside the search loop it
improves the final result in 9/18 runs (§9.1b). Every one of them is accepted only after deterministic
validation and Aer verification. The best practical setup is therefore the portfolio used throughout:
deterministic seeds plus LLM proposals, with the validator and the real cost function as the judge.

## 10. Extensions

### 10.1 Qubit reuse (brief §3.3)

**Inside the distributed machine.** Communication qubits are reset and reused after every
teleportation, and a data slot vacated by a migration is reset and refilled. For example, qft_12's
optimised plan cycles 44 e-bit halves through 6 physical communication qubits.

**Logical qubit reuse** (`src/dqc/reuse.py`). A logical qubit's lifetime runs from its first to its
last two-qubit gate; single-qubit gates outside that window can be delayed or advanced. When one
qubit's lifetime ends before another's begins, the first is measured early and reset, and the second
takes over the physical qubit. Interval colouring gives the minimum number of wires for this rule.
The reuse edges cannot create a dependency cycle (argument in the module docstring).

**Verification is exact.** Each `measure → reset` is replaced by a SWAP into a fresh record qubit,
which is physically equivalent, and the full output distribution is computed by statevector.
Shot-based TVD is reported as a secondary check.

| circuit | logical qubits | physical qubits | exact TVD to original |
|---|---|---|---|
| GHZ chain 12 | 12 | **2** | 0 |
| staircase (MPS-like) 12 | 12 | **2** | 0 |
| Bernstein–Vazirani 12 | 12 | **7** | 7e-33 |
| qft_8 / qft_12 / qv_10 / qaoa_12 / rcp_14 / clustered_10 | n | n | no reuse possible |

The six main benchmarks cannot be compressed: every qubit takes part in two-qubit gates from the
first layers to the last. While validating, a 3σ deviation in Aer's *sampled* BV output was traced to
correlated sampler seeds; the exact check shows the transformed circuit is exact, which is why the
exact check is primary. `results/reuse.json`, `scripts/run_reuse.py`.

### 10.2 Noise-aware compilation

`src/dqc/noise.py`. The noise model is an optional `noise` field in the network JSON:
- e-bits are Werner states of fidelity F (a 2-qubit depolarising channel with λ = 4(1−F)/3);
- local two-qubit gates, and the three CX of each SWAP, get 2-qubit depolarising noise p₂;
- every qubit holding quantum information dephases while it waits between scheduled operations,
  with Z-flip probability (1 − e^{−t/T})/2. Qubits known to be in |0⟩ after a reset or measurement
  are skipped.

*Estimate.* The schedule gives a product of per-event fidelity factors: a worst-case version
`F_est` and a Haar-average version `F_est_avg`. The latter enters the cost as an optional
`w_noise · (−ln F_est_avg)` term.

*Simulation.* Both channels are Pauli channels, so each trajectory samples explicit Pauli errors
(an exact unravelling) and runs the dynamic circuit on Aer. Cut plans use the same signed estimator
as the reconstruction. As a check, a noiseless model returns fidelity 1.005 ± 0.009 for a cut plan;
this also validates the cut reconstruction at the level of the full quantum state. Aer's Kraus-channel
path failed on these dynamic circuits ("Kraus is empty"), which is why the Pauli unravelling is used.

![noise](figures/noise.png)

Setting: F = 0.97, T = 200 µs, p₂ = 0.002, 160 trajectories per plan, w_noise = 50.

* **Fewer e-bits means higher fidelity.** Without any noise term, the cost-optimised plans already
  keep far more fidelity than the baseline: qft_8 0.40 → 0.72, qv_8 0.21 → 0.52, qv_10 0.05 → 0.21.
* **The estimate tracks simulation.** Pearson r = 0.96 (Spearman 0.92) between `F_est_avg` and
  simulated fidelity over 18 plans, with mean absolute error 0.05. The worst-case `F_est` is at or
  below the simulated value in 16/18 plans; the other two are within 1.3 standard errors.
* **The noise term helps where cuts can replace noisy e-bits:** clustered_10 0.84 → **0.91**
  (1 e-bit replaced by a cut) and rcp_10 0.38 → **0.50**. On qft_8 and qv_8 it ties. On qaoa_10 and
  qv_10 it is lower (0.29 → 0.23, 0.21 → 0.15; differences of about 1.2σ and 1.3σ). The estimator
  rewards shorter waits that the simulation does not reward as strongly. We report the term as
  useful on some instances, not generally.

`results/noise.json`, `scripts/run_noise.py`.

### 10.3 Wire cutting

`src/dqc/wirecut.py`, implemented from scratch. It moves a logical qubit from QPU A to QPU B at a
chosen layer **without an e-bit**, using the identity
ρ = ½[Tr ρ (|0⟩⟨0| + |1⟩⟨1|) + Σ_{P∈{X,Y,Z}} Tr(Pρ)(|P+⟩⟨P+| − |P−⟩⟨P−|)]. That gives 8 terms
(measure basis on A, prepared eigenstate on B, sign (−1)^m), γ = 4, and a sampling overhead of 16.
QPU A runs 4 fragment variants and QPU B runs 6; they share runs across terms, so **10 independent
circuits replace the quantum link**. The splitter checks that only the cut wire crosses between the
QPUs.

| circuit | qubits | exact reconstruction TVD | TVD with 20 000 shots per fragment | parity (shots / exact) |
|---|---|---|---|---|
| handoff_6 | 6 | 4e-16 | 0.014 | −0.078 / −0.080 |
| handoff_8 | 8 | 4e-16 | 0.020 | −0.019 / −0.017 |
| handoff_10 | 10 | 5e-16 | 0.024 | 0.007 / 0.007 |

Wire cutting is exact, but γ² = 16 makes it expensive. Where a quantum link exists, a state
teleportation (1 e-bit + 1 message) is almost always cheaper. The integrated version (§10.8) lets the
optimiser choose wire cuts, and the compiler forces them across QPUs with no quantum path.
`results/wirecut.json`, `scripts/run_wirecut.py`.

### 10.4 Noise and timing calibrated on real IBM devices

`scripts/run_device_noise.py`. Each QPU of the network takes the median single-qubit, two-qubit,
measure and reset durations, two-qubit error, T2 and readout error of a real IBM device. The values
come from the calibration snapshots in `qiskit_ibm_runtime.fake_provider`. E-bit fidelity is not a
device property, since no inter-chip links exist yet, so it stays at 0.97. Readout error is modelled
exactly: X, measure, X flips the recorded bit and leaves the post-measurement state correct.

| device (median) | 2q error | T2 | readout | 2q time | measure time |
|---|---|---|---|---|---|
| ibm_torino (Heron) | 0.42 % | 141 µs | 2.3 % | 0.068 µs | 1.56 µs |
| ibm_brisbane (Eagle) | 0.77 % | 150 µs | 2.0 % | 0.66 µs | 1.30 µs |

Simulated logical fidelity (128 trajectories) for baseline → noise-blind optimiser → noise-aware
optimiser (w_noise = 50):

| instance | Torino | Brisbane |
|---|---|---|
| qft_8 | 0.21 → **0.55** → 0.49 | 0.20 → 0.43 → **0.50** |
| qv_8 | 0.07 → **0.36** → 0.28 | 0.08 → **0.33** → **0.33** |
| rcp_10 | 0.10 → 0.09 → **0.17** | 0.12 → **0.13** → 0.10 |
| clustered_10 | 0.66 → 0.66 → **0.94** | 0.69 → 0.69 → **0.81** |

The conclusion of §10.2 holds with real device parameters. The cost-optimised plans keep 2.5–5× more
fidelity than the baseline on QFT and QV. The noise term is a mixed blessing. It finds the all-cut plan
for clustered_10 (0 e-bits; fidelity 0.66 → 0.94), but elsewhere it trades e-bits for longer or more
measurement-heavy schedules that cost fidelity, partly because 2 % mid-circuit readout errors are now
in play. `results/device_noise.json`.

### 10.5 Teleportation primitives as real dynamic circuits on an IBM device model

`scripts/run_hardware.py` compiles three versions of one logical circuit, a control qubit fanning CP
gates out to 3 qubits on the "other QPU":
- *direct*: the original circuit, not distributed;
- *packed*: distributed with one shared cat-entangled e-bit;
- *unpacked*: distributed with one e-bit per gate.

Each version is transpiled to the device's native gates and qubit connectivity and runs through
Qiskit Runtime's `SamplerV2` with real mid-circuit measurements and `if_test` feed-forward. Both
"QPUs" sit on one chip. Below: the device model `fake_torino` (Aer with the device's calibrated noise),
8000 shots × 5 repeats; the real-hardware run is §10.6.

| version | e-bits | mid-circuit meas. | feed-forward ops | 2q gates (after routing) | TVD to ideal |
|---|---|---|---|---|---|
| direct | 0 | 0 | 0 | 5 | 0.029 ± 0.005 |
| packed | 1 | 2 | 2 | 10 | 0.071 ± 0.004 |
| unpacked | 3 | 6 | 6 | 14 | 0.064 ± 0.005 |
| shot-noise floor | | | | | 0.013 |

A finding we did not expect: **packing does not reduce the error here, although it halves the
measurements and saves 4 two-qubit gates.** With 2.3 % readout error, a single wrong mid-circuit
result in the packed version corrupts *all three* gates through the shared copy. In the unpacked
version each wrong result spoils only one small-angle gate, which perturbs the output distribution
much less. Packing reduces the *expected number* of errors but makes each error *correlated*. Once
the model includes readout errors, the cost estimate penalises every measurement, but it does not yet
capture this correlation. Capping group size by readout error, or repeating mid-circuit measurements,
are natural next steps.

### 10.6 Real IBM quantum hardware (ibm_kingston)

The same three versions as §10.5 ran on the **real 156-qubit IBM Heron processor `ibm_kingston`**
through Qiskit Runtime (open plan): 4000 shots × 3 repeats per version, job `dbiolctep8hs73aob6ug`. They are
compared with the calibrated model of the same device.

![hardware](figures/hardware.png)

| version | e-bits | mid-circuit meas. / feed-forward | 2q gates after routing | TVD, device model | **TVD, real hardware** |
|---|---|---|---|---|---|
| direct (not distributed) | 0 | 0 / 0 | 5 | 0.028 ± 0.004 | **0.037 ± 0.004** |
| distributed, packed | 1 | 2 / 2 | 10 | 0.032 ± 0.001 | **0.109 ± 0.006** |
| distributed, unpacked | 3 | 6 / 6 | 17 | 0.042 ± 0.004 | **0.458 ± 0.011** |

(shot-noise floor 0.018)

* **The distributed protocols run correctly on real hardware.** Mid-circuit measurement, classical
  feed-forward and Pauli corrections produce the intended output: packed TVD 0.11, against 0.037 for
  the undistributed circuit.
* **Gate packing reduces the error about 4× on the real device** (0.109 vs 0.458). This is much larger
  than the calibrated model predicts (0.032 vs 0.042). The model includes gate, readout and relaxation
  errors but not the real cost of each feed-forward round, during which the other qubits wait for the
  classical result and decohere. Packing needs one round instead of three. On this real backend,
  saving e-bits and messages with packing matters more than any of our simulations suggested.
* On the Torino model (§10.5, higher readout error, no real feed-forward latency) packing did not
  help. The correlated-readout effect and the feed-forward-latency effect pull in opposite
  directions; on the real Heron chip the latency effect dominates.
* **Caveat:** both "QPUs" sit on one physical chip, so the e-bit is made by a local H + CX rather than
  by a network link. The experiment validates the dynamic-circuit protocols and the value of packing,
  not a real inter-chip link.

**Full compiled plans on the real chip (QFT-8).** `scripts/run_hardware_plans.py` ran three
versions of QFT-8 on `ibm_kingston` (job `dbip01dep8hs73aobsb0`):
- the undistributed circuit;
- the static baseline plan: 15 e-bits, 30 feed-forward rounds;
- the optimised plan: 4 e-bits, 2 migrations and 1 gate cut, whose 6 cut variants were run and
  recombined *on the hardware* with signed weights.

| plan | e-bits | feed-forward rounds | 2q gates | Hellinger fidelity, model | **Hellinger fidelity, real** | TVD, real |
|---|---|---|---|---|---|---|
| undistributed | 0 | 0 | 92 | 0.949 | **0.916** | 0.190 |
| static baseline | 15 | 30 | 243 | 0.888 | **0.234** | 0.785 |
| optimised | 4 | 8 | 120 | 0.933 | **0.555** | 0.549 |

On real hardware the optimised plan keeps **2.4× the fidelity of the baseline (0.55 vs 0.23)**. The
calibrated model predicted a gap of only 0.93 vs 0.89, which again confirms that real feed-forward
rounds are far more expensive than the model assumes, so cutting e-bits and messages is worth more
than our simulated cost suggests. Both distributed versions remain well below the undistributed
circuit (0.92): on today's hardware distribution has a real price, and the compiler's job is to
minimise it. (Raw results: `results/hardware_plans_ibm_kingston.json`.)

Reproduce with `python scripts/run_hardware.py --backend ibm_kingston --real` (needs a saved IBM
Quantum account); raw results are in `results/hardware_ibm_kingston.json`.

### 10.9 Readout-aware packing: how many gates should share one e-bit?

§10.5 raised a concern: with high readout error, one wrong mid-circuit result corrupts every gate in
a packed group. The network option `max_pack` caps the gates per packed e-bit, and the compiler
closes and reopens the group when the cap is reached (`test_packing_cap_limits_gates_per_ebit`).
`scripts/run_pack_cap.py` tests caps 1, 2, 3 and 6 on a fan-out of 6 remote CP gates:

![packing cap](figures/pack_cap.png)

| cap (e-bits) | Torino model | Kingston model | **real ibm_kingston** (job `dbisop6ne4hc73bf8gag`) |
|---|---|---|---|
| 1 (6) | 0.170 | 0.105 | **0.611** |
| 2 (3) | 0.156 | 0.119 | **0.513** |
| 3 (2) | 0.163 | 0.085 | **0.368** |
| 6 (1) | 0.096 | 0.083 | **0.128** |
| undistributed | 0.080 | 0.075 | **0.108** |

**Full packing wins everywhere, and on real hardware the trend is strictly monotonic:** every extra
gate per e-bit lowers the error, from 0.61 with no packing to 0.13 with full packing, within 0.02 of
the undistributed circuit. The correlated-readout effect from §10.5 appears only for very small groups
on high-readout-error devices. It is outweighed by the cost of each extra feed-forward round as soon as
a group serves more than a few gates. The compiler therefore keeps full packing by default (cap
disabled) and exposes `max_pack` for devices where readout is the dominant error.

### 10.7 Notebook walkthrough and interactive explorer

* `notebooks/walkthrough.ipynb` is stored with executed outputs and rebuilt by
  `scripts/make_notebook.py`. It takes one circuit through baseline, packing, optimisation, a QPU
  fragment, Aer verification, noise, cutting-only execution, wire cutting and qubit reuse.
* `explorer/index.html` plus `explorer/data.json` (built by `scripts/export_explorer.py`) is an
  interactive page. For every benchmark it shows baseline against optimised: the qubit-to-QPU map
  per layer, with every remote gate drawn by how it is covered (shared e-bit, single e-bit, cut);
  the per-QPU schedule, with a play button that animates the timeline and counts e-bits; and the
  communication plan in words. Open it with any static file server, e.g.
  `python -m http.server -d explorer`.

### 10.8 QPUs without a quantum link: forced and optimised wire and gate cuts

The network model now allows QPUs with **no quantum path** between them, i.e. classical messages
only. The compiler then:
- covers a remote gate between such QPUs by a gate cut,
- covers a qubit move between them by a wire cut (source: basis measurement or discard; destination:
  eigenstate preparation on a fresh slot, with no communication qubit needed),
- and rejects any plan that would need an e-bit between them.

Cut variants of both kinds share one framework (`cutting.cut_terms`), so the scheduler, the controller,
the signed reconstruction and the noisy-fidelity estimator handle them unchanged. On networks with
unlinked QPUs, or with `allow_wire_cuts`, the annealer can also toggle wire cuts on any migration, and
extra seeds place a single slice boundary at every layer. Earlier results are unaffected: the new move
is only active on such networks, and the saved qft_8 optimum reproduces bit for bit.

Verification: wire-cut plans leave a mixed state on the discarded branch, so the exact branch check
is replaced by the noiseless signed fidelity estimator (it must equal 1) plus shot reconstruction.

| case | e-bits | gate cuts | wire cuts | O_sampling | noiseless fidelity | parity (shots / exact) |
|---|---|---|---|---|---|---|
| handoff_8, 2 QPUs, no link | 0 | 0 | 1 | 15 | 1.05 ± 0.05 | 0.001 ± 0.014 / −0.017 |
| handoff_10, 2 QPUs, no link | 0 | 0 | 1 | 15 | 0.94 ± 0.05 | 0.003 ± 0.014 / 0.007 |
| clustered_10, 2 QPUs, no link | 0 | 2 | 0 | 8.7 | 0.99 ± 0.03 | 0.032 ± 0.018 / 0.019 |
| handoff_10, Q0–Q1 linked (3+3), Q2 isolated (6) | 3 | 1 | 1 | 123 | 0.95 ± 0.10 | 0.026 ± 0.017 / 0.007 |
| handoff_10, Q0–Q1 linked (4+4), Q2 isolated (4) | infeasible: would need 6 cuts, max 2 | | | | | |

All feasible plans reproduce the original circuit within error bars. A teleportation-only compiler
cannot run any of these cases. Before seeding by single boundaries the annealer found a 2-wire-cut
plan for handoff_8 (O = 255); with the extra seeds it finds the minimal 1-cut plan (O = 15).
`results/islands.json`, `scripts/run_islands.py`.

## 11. Assumptions and limitations

* **Simulated network.** The main results use perfect e-bits; the noise study (§10.2) uses a simple
  Pauli noise model without heralding failures, amplitude damping or crosstalk. Makespan is a model estimate from the configured durations, not a
  hardware measurement. The weights and durations are our own (§3).
* **Gate set.** Gate packing is implemented for CP with Z-diagonal runs; packing across X-type runs
  (CX targets) and multi-control packing across QPUs are not.
* **Cutting.** Gate cutting of CP is integrated in the optimiser; wire cutting (§10.3) is a standalone
  primitive, not chosen by the optimiser. The number of cuts is capped at
  2 per plan (6² variants); sampling overhead grows as Π γ², so cutting large-angle gates is never chosen.
* **Optimisation.** KL, windowed slicing and annealing are heuristics without optimality guarantees.
  Slice boundaries come from a fixed equal-CP-count grid (S ≤ 4) unless the LLM proposes its own. Groups
  are closed at slice boundaries even when the control does not move.
* **Verification scale.** Exact statevector checks cover all benchmarks (≤ 22 wires). Shot-based TVD for
  ≥ 16-wire circuits uses few shots and is therefore a weak check; we rely on fidelity there. Scaling
  results beyond 14 qubits are cost-model only.
* **Scheduler.** It is greedy event-driven list scheduling with program-order priority; it is not optimal.
  Communication requests are granted FIFO per QPU, which guarantees progress but can delay e-bit
  pre-generation.
* **GenAI.** A single model and prompt design, 3 rounds, 3 seeds: the ablation is small and the
  conclusions in §9 are limited to these instances.

## 11b. Future work (not implemented)

* Real inter-chip links: run the same protocols across two IBM processors once a quantum
  interconnect exists. Today both "QPUs" share one chip.
* Error-corrected or purified e-bits (entanglement distillation) inside the communication manager.
* A feed-forward-latency term in the cost model. Real hardware penalises each feed-forward round far
  more than our calibrated simulation (§10.6, §10.9).
* Larger circuits, beyond exact simulation, with verification by tensor networks or classical shadows.
* An LLM fine-tuned on validated partitions, and wire cuts proposed by the LLM agent.

## 12. Reused software, AI assistance, references

Qiskit 2.6.1 and Qiskit Aer 0.18.2 (circuits, transpilation of inputs, QuantumVolume, QASM I/O,
simulation), NumPy, SciPy, NetworkX, Matplotlib (`requirements.txt`). Teleportation, gate packing,
entanglement swapping, gate cutting and reconstruction, partitioning, scheduling and validation are
implemented in this repository during the hackathon. The project was built with Claude Code (Anthropic)
as an AI coding assistant. Separately, the product's GenAI component calls Claude Sonnet as described
in §9.

References: Burt, Chen & Leung, arXiv:2408.01424 (generalised circuit partitioning); Sinha, Jha & Raj,
arXiv:2505.07711 (LLM circuit partitioning); Eisert et al., PRA 62, 052317 (2000) (non-local gates,
cat-entangler); Mitarai & Fujii, New J. Phys. 23, 023021 (2021) (gate cutting by quasi-probability);
Uchehara et al., IEEE QCE 2024 (GidNET qubit reuse); IBM Quantum documentation on dynamic circuits
and `if_test`.
