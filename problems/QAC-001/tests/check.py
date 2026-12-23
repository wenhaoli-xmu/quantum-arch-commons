#!/usr/bin/env python3
from __future__ import annotations

import json
from pathlib import Path
import sys

PKG_ROOT = Path(__file__).resolve().parent.parent
for cand in (PKG_ROOT, PKG_ROOT.parent.parent):
    if (cand / "qac").is_dir():
        sys.path.insert(0, str(cand))
        break

from qac.qasm import check_routed_unitary_equivalence, parse_qasm
from qac.sc_arch import NATIVE_GATES, evaluate_sc_circuit


def main() -> int:
    if len(sys.argv) < 2:
        print(json.dumps({"valid": False, "error": "Usage: check.py <submission_dir>"}))
        return 1
    sub_dir = Path(sys.argv[1])
    qasm_file = sub_dir / "circuit.qasm"
    meta_file = sub_dir / "submission.json"
    if not qasm_file.is_file():
        print(json.dumps({"valid": False, "error": "Missing circuit.qasm in submission directory"}))
        return 0

    meta = json.loads(meta_file.read_text(encoding="utf-8")) if meta_file.is_file() else {}
    init_layout = meta.get("initial_layout", [0, 1, 2, 3, 4])
    final_layout = meta.get("final_layout", init_layout)

    target = parse_qasm((PKG_ROOT / "files/target_qft5.qasm").read_text(encoding="utf-8"))
    hw = json.loads((PKG_ROOT / "files/hardware_ibm_falcon_27.json").read_text(encoding="utf-8"))
    task = json.loads((PKG_ROOT / "task.json").read_text(encoding="utf-8"))

    try:
        routed = parse_qasm(qasm_file.read_text(encoding="utf-8"))
        sc_metrics = evaluate_sc_circuit(routed, hw, allowed_gates=NATIVE_GATES, include_readout=False)
        eq_ok, proc_fid, msg = check_routed_unitary_equivalence(
            target, routed, init_layout, final_layout, tol=1e-7
        )
    except Exception as exc:
        print(json.dumps({"valid": False, "error": str(exc)}))
        return 0

    if not eq_ok:
        print(json.dumps({"valid": False, "error": f"Unitary equivalence failed: {msg}", "process_fidelity": proc_fid}))
        return 0

    score = round(sc_metrics["fidelity"], 6)
    baseline = float(task["baseline_record"])
    beats = score > baseline + 1e-6
    ms_hit = None
    for m in task["milestones"]:
        if score >= float(m["threshold"]):
            ms_hit = m["id"]
    level = "A" if ms_hit == "M3" else ("B" if beats else "C")

    print(json.dumps({
        "valid": True,
        "problem": "QAC-001",
        "score": score,
        "metric": "survival_fidelity",
        "beats_record": beats,
        "milestone": ms_hit,
        "level": level,
        "cz_gates": sc_metrics["two_q_gates"],
        "duration_ns": sc_metrics["duration_ns"],
        "process_fidelity": round(proc_fid, 10),
    }))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
