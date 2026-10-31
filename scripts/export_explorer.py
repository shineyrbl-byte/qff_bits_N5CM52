"""Export compact data for the interactive explorer page (explorer/data.json)."""
import json, os
from dqc.compiler import Plan
from dqc.cost import evaluate
from dqc.ir import from_qasm
from dqc.network import Network

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
suite = json.load(open(f"{ROOT}/benchmarks/suite.json"))
KIND = {"g1": "gate", "g2": "gate", "swap": "gate", "cut": "gate", "ebit": "ebit", "meas": "meas", "reset": "meas",
        "msg": "msg", "cond": "msg"}
out = {}
for e in suite:
    circ = from_qasm(f"{ROOT}/{e['circuit']}")
    net = Network.from_json(f"{ROOT}/{e['network']}")
    res = json.load(open(f"{ROOT}/results/instances/{circ.name}/result.json"))
    inst = {"n": circ.n, "layers": circ.n_layers, "network": net.name,
            "qpus": [q.name for q in net.qpus], "links": [[l.a, l.b] for l in net.links],
            "data_capacity": net.qpus[0].data_capacity, "stages": {}}
    for st in ("baseline", "optimised"):
        plan = Plan.from_dict(res["stages"][st]["plan"])
        kw = dict(packing=False, choice="first") if st == "baseline" else {}
        r = evaluate(circ, net, plan, check=True, **kw)
        prog, sch = r["_prog"], r["_sched"]
        cover = {}
        for c in prog.comm_plan:
            if c["type"] == "gate_teleport":
                for g in c["gates"]:
                    cover[g] = c["id"]
            elif c["type"] == "cut":
                cover[c["op"]] = c["id"]
        gates = []
        for o in circ.two_qubit_ops:
            s = plan.slice_of_layer(o.layer)
            remote = int(plan.assign[s][o.qubits[0]] != plan.assign[s][o.qubits[1]])
            gates.append([o.layer, o.qubits[0], o.qubits[1], remote, cover.get(o.idx, "")])
        tl = [[KIND[prog.ops[i].kind], list(prog.ops[i].qpus), round(sch.start[i], 3), round(sch.end[i], 3),
               prog.ops[i].tag] for i in sch.order]
        comm = []
        for c in prog.comm_plan:
            d = {k: c[k] for k in ("type", "id") if k in c}
            if c["type"] == "gate_teleport":
                d.update(q=c["control"], frm=c["from_qpu"], to=c["to_qpu"], n=len(c["gates"]), ebits=c["ebits"])
            elif c["type"] == "state_teleport":
                d.update(q=c["qubit"], frm=c["from_qpu"], to=c["to_qpu"], ebits=c["ebits"])
            else:
                d.update(qs=c["qubits"], gamma2=round(c["gamma"] ** 2, 3))
            comm.append(d)
        v = res["stages"][st].get("verification", {})
        inst["stages"][st] = {
            "bounds": plan.bounds, "assign": plan.assign.tolist(), "gates": gates, "timeline": tl, "comm": comm,
            "m": {k: (round(r[k], 3) if isinstance(r[k], float) else r[k]) for k in
                  ("cost", "ebits", "messages", "makespan", "n_cuts", "sampling_overhead", "state_teleports")},
            "fidelity": (v.get("statevector") or {}).get("min_fidelity"),
            "valid": bool(r["feasible"])}
    out[circ.name] = inst
    print(circ.name, {s: len(inst["stages"][s]["timeline"]) for s in inst["stages"]})
json.dump(out, open(f"{ROOT}/explorer/data.json", "w"), separators=(",", ":"))
print(os.path.getsize(f"{ROOT}/explorer/data.json") // 1024, "KB")
