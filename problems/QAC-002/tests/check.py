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

from qac.atom_arch import verify_aod_schedule


def main() -> int:
    if len(sys.argv) < 2:
        print(json.dumps({"valid": False, "error": "Usage: check.py <submission_dir>"}))
        return 1
    sub_dir = Path(sys.argv[1])
    sched_file = sub_dir / "schedule.json" if (sub_dir / "schedule.json").is_file() else sub_dir / "submission.json"
    if not sched_file.is_file():
        print(json.dumps({"valid": False, "error": "Missing schedule.json in submission directory"}))
        return 0

    spec = json.loads((PKG_ROOT / "files/hardware_sandwich_rb87.json").read_text(encoding="utf-8"))
    task = json.loads((PKG_ROOT / "task.json").read_text(encoding="utf-8"))
    try:
        sched = json.loads(sched_file.read_text(encoding="utf-8"))
        res = verify_aod_schedule(
            sched,
            num_qubits=int(spec["num_qubits"]),
            required_cz_edges=[tuple(e) for e in spec["required_cz_edges"]],
            layout=spec["layout"],
            require_final_storage=True,
        )
    except Exception as exc:
        print(json.dumps({"valid": False, "error": str(exc)}))
        return 0

    score = res["total_time_us"]
    baseline = float(task["baseline_record"])
    beats = score < baseline - 1e-3
    ms_hit = None
    for m in task["milestones"]:
        if score <= float(m["threshold"]):
            ms_hit = m["id"]
    level = "A" if ms_hit == "M3" else ("B" if beats else "C")

    print(json.dumps({
        "valid": True,
        "problem": "QAC-002",
        "score": score,
        "metric": "total_time_us",
        "beats_record": beats,
        "milestone": ms_hit,
        "level": level,
        "fidelity": round(res["fidelity"], 6),
        "aod_batches": res["aod_batches"],
        "rydberg_pulses": res["rydberg_pulses"],
    }))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
