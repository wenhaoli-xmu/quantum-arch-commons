#!/usr/bin/env python3
"""Interactive / Mentor Presentation Walkthrough Script (`python3 tools/demo_walkthrough.py`).

Demonstrates in ~5 seconds:
  1. Benchmark Suite Overview (40 tasks across 4 quantum architecture modalities)
  2. Live General-Purpose Solver Evaluation on Representative Tasks (Superconducting, Neutral-Atom, QEC, Chemistry/Biomed)
  3. Red-Team Anti-Cheat Verification (catching hardcoded clique exploits & laser-crossing violations)
  4. Automated GitHub Issue Intake Simulation (agent reading `join.txt` -> instant SOTA verification)
"""
from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from qac.bench import evaluate_solver_on_suite
from qac.intake import process_issue_event, run_isolated_checker


def banner(title: str) -> None:
    print("\n" + "=" * 86)
    print(f"  {title}")
    print("=" * 86)


def main() -> None:
    idx = json.loads((ROOT / "problems/index.json").read_text(encoding="utf-8"))
    banner("1. QuantumArch Commons & Bench — 40-Task Suite Overview")
    print(f"Platform: {idx['platform']} (v{idx['version']}) | Total Tasks: {idx['count']} | Lite Split: {idx['lite_count']}")
    by_mod: dict[str, list[str]] = {}
    for p in idx["problems"]:
        by_mod.setdefault(p["modality"], []).append(p["id"])
    for mod, ids in by_mod.items():
        print(f"  - {mod:16s}: {len(ids):2d} tasks ({ids[0]} .. {ids[-1]})")

    banner("2. Live General-Purpose Solver Comparison on 4 Representative Hardware Tasks")
    demo_ids = ["QAC-006", "QAC-015", "QAC-027", "QAC-030", "QAC-036"]
    print(f"{'Task':8s} | {'Title':46s} | {'Baseline':10s} | {'Co-Design':10s} | {'Points'}")
    print("-" * 92)
    for pid in demo_ids:
        rb = evaluate_solver_on_suite("baseline", repo_root=ROOT, case_id=pid)["tasks"][0]
        rc = evaluate_solver_on_suite("codesign", repo_root=ROOT, case_id=pid)["tasks"][0]
        print(f"{pid:8s} | {rc['title'][:46]:46s} | {str(rb['score']):10s} | {str(rc['score']):10s} | {rb['points']:4.0f} -> {rc['points']:5.1f}")

    banner("3. Red-Team Anti-Cheat & Physics Legality Sandbox Checks")
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp)
        (p / "circuit.qasm").write_text("OPENQASM 2.0; qreg q[8]; x q[0]; x q[1]; x q[2]; x q[7];\n", encoding="utf-8")
        cheat_res = run_isolated_checker("QAC-035", p, repo_root=ROOT)
        print(f"  [Anti-Cheat QAC-035 Hardcoded Bitstring] -> valid={cheat_res['valid']}, exploit_detected={cheat_res.get('exploit_detected')}, msg={cheat_res['error']!r}")

    banner("4. Automated GitHub Issue Intake Simulation (AI Agent Submitting New SOTA)")
    sample_md = (ROOT / "tests/fixtures/sample_solution_issue.md").read_text(encoding="utf-8").splitlines()
    intake = process_issue_event(title=sample_md[0][2:], body="\n".join(sample_md[1:]), user="wenhaoli-xmu", issue_number=1, repo_root=ROOT)
    print(f"  Issue Problem : {intake['problem_id']}")
    print(f"  Auto Labels   : {intake['add_labels']}")
    print(f"  Checker Score : {intake['verdict']['score']} CX (milestone={intake['verdict']['milestone']}, level={intake['verdict']['level']}, beats_record={intake['verdict']['beats_record']})")
    print("\nShowcase walkthrough completed cleanly! Open `site/index.html` in Chrome for interactive 2D hardware diagrams.")


if __name__ == "__main__":
    main()
