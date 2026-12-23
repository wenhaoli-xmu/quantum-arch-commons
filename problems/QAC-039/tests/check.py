#!/usr/bin/env python3
from __future__ import annotations

import json
from pathlib import Path
import sys

import numpy as np

PKG_ROOT = Path(__file__).resolve().parent.parent
for cand in (PKG_ROOT, PKG_ROOT.parent.parent):
    if (cand / "qac").is_dir():
        sys.path.insert(0, str(cand))
        break

from qac.qasm import circuit_stats, circuit_unitary, parse_qasm, unitary_process_fidelity


def main() -> int:
    if len(sys.argv) < 2:
        print(json.dumps({"valid": False, "error": "Usage: check.py <submission_dir>"}))
        return 1
    sub_dir = Path(sys.argv[1])
    qasm_file = sub_dir / "circuit.qasm"
    meta_file = sub_dir / "submission.json"
    if not qasm_file.is_file():
        print(json.dumps({"valid": False, "error": "Missing circuit.qasm"}))
        return 0

    data = json.loads((PKG_ROOT / "files/psvkma7_landscape.json").read_text(encoding="utf-8"))
    task = json.loads((PKG_ROOT / "task.json").read_text(encoding="utf-8"))
    meta = json.loads(meta_file.read_text(encoding="utf-8")) if meta_file.is_file() else {}
    init_l = meta.get("initial_layout", [0, 1, 2, 3, 4, 5, 6])
    fin_l = meta.get("final_layout", init_l)

    if len(init_l) != 7 or len(fin_l) != 7 or len(set(init_l)) != 7 or len(set(fin_l)) != 7:
        print(json.dumps({"valid": False, "error": "Layouts must map 7 distinct qubits in 0..8"}))
        return 0

    try:
        circ = parse_qasm(qasm_file.read_text(encoding="utf-8"))
        if circ.num_qubits > 9:
            raise ValueError(f"Circuit uses {circ.num_qubits} > 9 qubits")
        edge_set = {tuple(sorted(e)) for e in data["hardware"]["coupling"]}
        for idx, op in enumerate(circ.ops):
            if op.name in ("barrier", "measure"):
                continue
            if op.name == "reset":
                raise ValueError("Mid-circuit reset not allowed")
            if len(op.qubits) == 2 and tuple(sorted(op.qubits)) not in edge_set:
                raise ValueError(f"Coupling violation at op #{idx}: {op.qubits} not on 3x3 grid")

        u_full = circuit_unitary(circ, active_qubits=list(range(circ.num_qubits)))
        n_phys = circ.num_qubits
        in_extra = [q for q in range(n_phys) if q not in init_l]
        out_extra = [q for q in range(n_phys) if q not in fin_l]
        u_t = u_full.reshape((2,) * (2 * n_phys))
        perm = list(fin_l) + out_extra + [n_phys + q for q in init_l] + [n_phys + q for q in in_extra]
        u_perm = np.transpose(u_t, perm).reshape((128, 2 ** len(out_extra), 128, 2 ** len(in_extra)))
        sub = u_perm[:, :, :, 0]
        if out_extra:
            leak = float(np.max(np.sum(np.abs(sub[:, 1:, :]) ** 2, axis=(0, 1))))
            if leak > 1e-6:
                raise ValueError(f"Ancilla grid qubits did not return to |0> (leakage={leak:.3e})")
        u_eff = sub[:, 0, :]
        u_target = np.diag(np.exp(-1j * float(data["gamma"]) * np.asarray(data["costs_msb"], dtype=float)))
        fid = unitary_process_fidelity(u_target, u_eff)
    except Exception as exc:
        print(json.dumps({"valid": False, "error": str(exc)}))
        return 0

    if 1.0 - fid > 1e-7:
        print(json.dumps({"valid": False, "error": f"Unitary process fidelity {fid:.8f} < 0.9999999", "process_fidelity": fid}))
        return 0

    stats = circuit_stats(circ)
    score = int(stats["two_qubit_gates"])
    baseline = int(task["baseline_record"])
    beats = score < baseline
    ms_hit = None
    for ms in task["milestones"]:
        if score <= int(ms["threshold"]):
            ms_hit = ms["id"]
    level = "A" if ms_hit == "M3" else ("B" if beats else "C")

    print(json.dumps({
        "valid": True,
        "problem": task["id"],
        "score": score,
        "metric": "two_qubit_gates",
        "beats_record": beats,
        "milestone": ms_hit,
        "level": level,
        "depth_2q": stats["depth_2q"],
        "process_fidelity": round(fid, 10),
    }))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
