"""Build and execute notebooks/walkthrough.ipynb (the interactive walkthrough).

    PYTHONPATH=src python scripts/make_notebook.py
"""
import os

import nbformat
from nbclient import NotebookClient

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
md, code = nbformat.v4.new_markdown_cell, nbformat.v4.new_code_cell
cells = [
    md("# Split the Circuit: walkthrough\n\nOne circuit through every layer of the distributed compiler, then the "
       "extensions (noise, wire cutting, qubit reuse). Everything runs locally on Qiskit Aer in about a minute; "
       "no LLM calls are made here."),
    code("import os, sys, json, numpy as np\nROOT = os.path.abspath('..')\nsys.path.insert(0, os.path.join(ROOT, 'src'))\n"
         "from dqc.ir import from_qasm\nfrom dqc.network import Network\nfrom dqc.compiler import Plan\n"
         "from dqc.cost import evaluate, public\nfrom dqc.optimizer import baseline, optimise\n"
         "from dqc.controller import verify_statevector, run_shots, run_fragments, build_circuit\n"
         "circ = from_qasm(f'{ROOT}/benchmarks/circuits/qft_8.qasm')\nnet = Network.from_json(f'{ROOT}/configs/net_2x5_all.json')\n"
         "print(circ.n, 'qubits,', len(circ.two_qubit_ops), 'CP gates,', circ.n_layers, 'layers')\n"
         "print(json.dumps(net.to_dict()['qpus']), net.to_dict()['weights'])"),
    md("## 1. Baseline: static Kernighan–Lin partition, one e-bit per remote gate"),
    code("bplan, bres = baseline(circ, net)\nprint('assignment', bplan.assign[0])\n"
         "print({k: round(v, 2) if isinstance(v, float) else v for k, v in public(bres).items() if k in ('cost','ebits','messages','makespan')})"),
    md("## 2. Gate packing on the same partition\nOne cat-entangled copy of a control qubit serves every CP with that remote QPU "
       "while the control only sees Z-diagonal gates."),
    code("pres = evaluate(circ, net, bplan)\nprint({k: pres[k] for k in ('cost','ebits','messages')})\n"
         "for g in pres['_prog'].comm_plan:\n    if g['type'] == 'gate_teleport' and len(g['gates']) > 1:\n        print(g)"),
    md("## 3. Full optimiser: time-sliced partition, migrations, cheap cuts, annealing"),
    code("oplan, ores, tr = optimise(circ, net, budget=400)\nprint('slice bounds', oplan.bounds)\nprint(oplan.assign)\n"
         "print({k: ores[k] for k in ('cost','ebits','messages','makespan','n_cuts','sampling_overhead','state_teleports')})\n"
         "print('violations:', ores['violations'])\nfor c in ores['_prog'].comm_plan: print({k: v for k, v in c.items() if k != 'path'})"),
    md("## 4. The scheduled dynamic circuit for QPU 0 (a local fragment)"),
    code("frag, _ = build_circuit(ores['_prog'], ores['_sched'], net, variant=[0]*len(ores['_prog'].cut_list), qpu_filter=0)\n"
         "print(dict(frag.count_ops()))\nfrag.draw(output='text', fold=-1, idle_wires=False).__str__()[:3000]"),
    md("## 5. Verification on Qiskit Aer\nSingle-shot runs sample different mid-circuit outcomes; each must reproduce the ideal "
       "logical state with every helper qubit back in |0⟩. Shot-based reconstruction includes the signed cut variants."),
    code("v = verify_statevector(ores['_prog'], ores['_sched'], net, circ, branches=3)\nprint('fidelities', v['fidelities'])\n"
         "r = run_shots(ores['_prog'], ores['_sched'], net, circ, shots=4000)\n"
         "print(f\"TVD {r['tvd']:.4f}  parity {r['parity']:.4f} ± {r.get('parity_std', 0):.4f}  exact {r['parity_ref']:.4f}\")"),
    md("## 6. Noise: fewer e-bits means higher fidelity\nPauli-trajectory simulation with imperfect e-bits (F = 0.97), "
       "dephasing while waiting (T = 200 µs) and 2-qubit gate errors (p = 0.002)."),
    code("import copy\nfrom dqc.noise import NoiseModel, estimate, simulate_fidelity\nnm = NoiseModel(0.97, 200.0, 0.002)\n"
         "for label, res in (('baseline', bres), ('optimised', ores)):\n"
         "    s = simulate_fidelity(res['_prog'], res['_sched'], net, circ, nm, trajectories=96)\n"
         "    e = estimate(res['_prog'], res['_sched'], nm)\n"
         "    print(f\"{label:10s} e-bits={res['ebits']:2d}  F_est(avg)={e['F_est_avg']:.3f}  F_sim={s['F_sim']:.3f} ± {s['F_sim_stderr']:.3f}\")"),
    md("## 7. Circuit-cutting distribution: two QPUs, no quantum link"),
    code("cc = from_qasm(f'{ROOT}/benchmarks/circuits/clustered_10.qasm')\na = np.array([[0]*5 + [1]*5])\n"
         "nl = [o.idx for o in cc.two_qubit_ops if a[0][o.qubits[0]] != a[0][o.qubits[1]]]\n"
         "cres = evaluate(cc, net, Plan([0, cc.n_layers], a, frozenset(nl)), check=True)\n"
         "fr = run_fragments(cres['_prog'], cres['_sched'], net, cc, shots_per_fragment=10000)\n"
         "print(f\"{len(nl)} cut gates, {fr['fragment_variants']} independent fragment circuits, TVD {fr['tvd']:.4f}, \"\n"
         "      f\"parity {fr['parity']:.4f} vs exact {fr['parity_ref']:.4f}\")"),
    md("## 8. Wire cutting: hand a qubit from QPU A to QPU B with no e-bit"),
    code("from dqc.wirecut import handoff_circuit, reconstruct\nfrom dqc.controller import reference, tvd\n"
         "h = handoff_circuit(size=4, depth=3, seed=4); m = h.meta\n"
         "P, info = reconstruct(h, m['handoff_qubit'], m['cut_layer'], m['group_a'], m['group_b'])\n"
         "print('exact reconstruction TVD', tvd(P, reference(h)[1]), info)"),
    md("## 9. Qubit reuse: measure-and-reset finished qubits"),
    code("from qiskit import QuantumCircuit\nfrom dqc.ir import normalize\nfrom dqc.reuse import reuse_circuit, exact_distribution\n"
         "qc = QuantumCircuit(12); qc.h(0)\nfor i in range(11):\n    qc.cx(i, i + 1); qc.ry(0.1 * i + 0.2, i)\n"
         "chain = normalize(qc, 'ghz_chain_12')\nrq, info = reuse_circuit(chain)\n"
         "print(info['logical_qubits'], 'logical ->', info['physical_qubits'], 'physical qubits; exact TVD',\n"
         "      tvd(exact_distribution(rq, chain.n), reference(chain)[1]))"),
]
nb = nbformat.v4.new_notebook(cells=cells, metadata={"kernelspec": {"name": "python3", "display_name": "Python 3"}})
os.makedirs(os.path.join(ROOT, "notebooks"), exist_ok=True)
NotebookClient(nb, timeout=900, kernel_name="python3", resources={"metadata": {"path": os.path.join(ROOT, "notebooks")}}).execute()
nbformat.write(nb, os.path.join(ROOT, "notebooks/walkthrough.ipynb"))
print("wrote notebooks/walkthrough.ipynb")
