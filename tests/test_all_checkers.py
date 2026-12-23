"""End-to-end sandboxed verification tests across ALL 40 benchmark tasks (`QAC-001` .. `QAC-040`):
  1. All 40 reference baselines (`baselines/reference`: `valid=True`, `beats_record=False`)
  2. All 40 co-design solutions (`baselines/optimized`: `valid=True`, `beats_record=True`)
  3. Adversarial / red-team cheat & constraint-violating submissions across all 6 task types (`valid=False`)
"""
from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from qac.intake import run_isolated_checker

REPO_ROOT = Path(__file__).resolve().parent.parent


class AllProblemCheckersTests(unittest.TestCase):
    def test_all_forty_baselines_and_optimized_solutions_verify_in_isolated_sandbox(self):
        idx = json.loads((REPO_ROOT / "problems/index.json").read_text(encoding="utf-8"))
        self.assertEqual(idx["count"], 40)
        self.assertEqual(idx["lite_count"], 20)
        problems = idx["problems"]
        self.assertEqual(len(problems), 40)

        for entry in problems:
            pid = entry["id"]
            objective = entry["objective"]
            with self.subTest(problem=pid):
                base_dir = REPO_ROOT / "problems" / pid / "baselines/reference"
                opt_dir = REPO_ROOT / "problems" / pid / "baselines/optimized"

                v_base = run_isolated_checker(pid, base_dir, repo_root=REPO_ROOT)
                self.assertTrue(v_base.get("valid"), f"{pid} baseline failed: {v_base}")
                self.assertFalse(v_base.get("beats_record"), f"{pid} baseline should not beat itself: {v_base}")

                v_opt = run_isolated_checker(pid, opt_dir, repo_root=REPO_ROOT)
                self.assertTrue(v_opt.get("valid"), f"{pid} optimized failed: {v_opt}")
                self.assertTrue(v_opt.get("beats_record"), f"{pid} optimized did not beat baseline: {v_opt}")

                if objective == "minimize":
                    self.assertLess(v_opt["score"], v_base["score"])
                else:
                    self.assertGreater(v_opt["score"], v_base["score"])

    def test_qac001_rejects_non_native_gate_and_wrong_unitary(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p / "circuit.qasm").write_text("OPENQASM 2.0; qreg q[27]; rz(0.1) q[0];\n", encoding="utf-8")
            (p / "submission.json").write_text(
                json.dumps({"initial_layout": [0, 1, 2, 3, 4], "final_layout": [0, 1, 2, 3, 4]}),
                encoding="utf-8",
            )
            res = run_isolated_checker("QAC-001", p, repo_root=REPO_ROOT)
            self.assertFalse(res["valid"])
            self.assertIn("Unitary equivalence failed", res.get("error", ""))

    def test_qac015_rejects_rydberg_crosstalk_violation(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            bad_sched = {
                "initial_positions": [[4.0 * q, 99.0] for q in range(8)],
                "steps": [
                    {
                        "type": "aod_move",
                        "moves": [
                            {"qubit": 0, "to": [2.0, 50.0]},
                            {"qubit": 1, "to": [4.0, 50.0]},
                            {"qubit": 2, "to": [8.0, 50.0]},
                            {"qubit": 3, "to": [10.0, 50.0]},
                        ],
                    },
                    {"type": "rydberg_cz", "pairs": [[0, 1], [2, 3]]},
                ],
            }
            (p / "schedule.json").write_text(json.dumps(bad_sched), encoding="utf-8")
            res = run_isolated_checker("QAC-015", p, repo_root=REPO_ROOT)
            self.assertFalse(res["valid"])
            self.assertIn("crosstalk", res.get("error", "").lower())

    def test_qac026_rejects_fake_zero_syndrome_circuit_via_fault_injection(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p / "circuit.qasm").write_text("OPENQASM 2.0; qreg q[28];\n", encoding="utf-8")
            (p / "submission.json").write_text(
                json.dumps({
                    "initial_data": [0, 1, 2, 3, 4, 5, 6],
                    "initial_ancilla": [7, 8, 9, 10, 11, 12],
                    "final_data": [0, 1, 2, 3, 4, 5, 6],
                    "final_ancilla": [7, 8, 9, 10, 11, 12],
                }),
                encoding="utf-8",
            )
            res = run_isolated_checker("QAC-026", p, repo_root=REPO_ROOT)
            self.assertFalse(res["valid"])
            self.assertIn("X-fault", res.get("error", ""))

    def test_qac030_rejects_hartree_fock_0cx_insufficient_accuracy_and_nonlocal_cx(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p / "circuit.qasm").write_text("OPENQASM 2.0; qreg q[4]; x q[0]; x q[1];\n", encoding="utf-8")
            res = run_isolated_checker("QAC-030", p, repo_root=REPO_ROOT)
            self.assertFalse(res["valid"])
            self.assertIn("Energy error", res.get("error", ""))

            (p / "circuit.qasm").write_text("OPENQASM 2.0; qreg q[4]; x q[0]; cx q[0],q[3];\n", encoding="utf-8")
            res2 = run_isolated_checker("QAC-030", p, repo_root=REPO_ROOT)
            self.assertFalse(res2["valid"])
            self.assertIn("linear-chain", res2.get("error", ""))

    def test_qac035_catches_redteam_hardcoded_clique_exploits(self):
        with tempfile.TemporaryDirectory() as tmp1:
            p1 = Path(tmp1)
            (p1 / "circuit.qasm").write_text(
                "OPENQASM 2.0; qreg q[8]; x q[0]; x q[1]; x q[2]; x q[7];\n", encoding="utf-8"
            )
            r1 = run_isolated_checker("QAC-035", p1, repo_root=REPO_ROOT)
            self.assertFalse(r1["valid"])
            self.assertTrue(r1.get("exploit_detected"))

        with tempfile.TemporaryDirectory() as tmp2:
            p2 = Path(tmp2)
            (p2 / "submission.json").write_text(
                json.dumps({"layers": [{"gamma": 0.3, "beta": 0.4}], "target_clique": [0, 1, 2, 7]}),
                encoding="utf-8",
            )
            r2 = run_isolated_checker("QAC-035", p2, repo_root=REPO_ROOT)
            self.assertFalse(r2["valid"])
            self.assertTrue(r2.get("exploit_detected"))

    def test_qac039_rejects_non_grid_shortcut(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p / "circuit.qasm").write_text("OPENQASM 2.0; qreg q[9]; cx q[0],q[8];\n", encoding="utf-8")
            r = run_isolated_checker("QAC-039", p, repo_root=REPO_ROOT)
            self.assertFalse(r["valid"])
            self.assertIn("not on 3x3 grid", r.get("error", ""))


if __name__ == "__main__":
    unittest.main()
