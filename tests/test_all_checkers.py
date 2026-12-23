"""End-to-end sandboxed verification tests across all 6 problems (`QAC-001` .. `QAC-006`):
  1. Reference baseline reproduction (`valid=True`, `beats_record=False`)
  2. Optimized SOTA record-breaking solutions (`valid=True`, `beats_record=True`)
  3. Adversarial / red-team cheat & constraint-violating submissions (`valid=False`)
"""
from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from qac.intake import run_isolated_checker

REPO_ROOT = Path(__file__).resolve().parent.parent

PROBLEM_CASES = [
    ("QAC-001", "naive_linear", "hub_star_routed", "maximize"),
    ("QAC-002", "sequential_shuttling", "parallel_noncrossing", "minimize"),
    ("QAC-003", "naive_honeycomb_bfs", "compact_syndrome_embed", "minimize"),
    ("QAC-004", "reference_uccsd", "sota_6cx", "minimize"),
    ("QAC-005", "vqs_p1_default", "optimized_p4_qaoa", "maximize"),
    ("QAC-006", "vqs_gray_routed", "steiner_grid_optimized", "minimize"),
]


class AllProblemCheckersTests(unittest.TestCase):
    def test_all_six_baselines_and_sota_solutions_verify_in_isolated_sandbox(self):
        for pid, base_name, sota_name, objective in PROBLEM_CASES:
            with self.subTest(problem=pid):
                base_dir = REPO_ROOT / "problems" / pid / "baselines" / base_name
                sota_dir = REPO_ROOT / "problems" / pid / "baselines" / sota_name

                v_base = run_isolated_checker(pid, base_dir, repo_root=REPO_ROOT)
                self.assertTrue(v_base.get("valid"), f"{pid} baseline failed: {v_base}")
                self.assertFalse(v_base.get("beats_record"), f"{pid} baseline should not beat itself: {v_base}")

                v_sota = run_isolated_checker(pid, sota_dir, repo_root=REPO_ROOT)
                self.assertTrue(v_sota.get("valid"), f"{pid} SOTA failed: {v_sota}")
                self.assertTrue(v_sota.get("beats_record"), f"{pid} SOTA did not beat baseline: {v_sota}")

                if objective == "minimize":
                    self.assertLess(v_sota["score"], v_base["score"])
                else:
                    self.assertGreater(v_sota["score"], v_base["score"])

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

    def test_qac002_rejects_rydberg_crosstalk_violation(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            bad_sched = {
                "initial_positions": [[4.0 * q, 95.0] for q in range(8)],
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
            res = run_isolated_checker("QAC-002", p, repo_root=REPO_ROOT)
            self.assertFalse(res["valid"])
            self.assertIn("crosstalk", res.get("error", "").lower())

    def test_qac003_rejects_fake_zero_syndrome_circuit_via_fault_injection(self):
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
            res = run_isolated_checker("QAC-003", p, repo_root=REPO_ROOT)
            self.assertFalse(res["valid"])
            self.assertIn("X-fault", res.get("error", ""))

    def test_qac004_rejects_hartree_fock_0cx_insufficient_accuracy_and_nonlocal_cx(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p / "circuit.qasm").write_text("OPENQASM 2.0; qreg q[4]; x q[0]; x q[1];\n", encoding="utf-8")
            res = run_isolated_checker("QAC-004", p, repo_root=REPO_ROOT)
            self.assertFalse(res["valid"])
            self.assertIn("Energy error", res.get("error", ""))

            (p / "circuit.qasm").write_text("OPENQASM 2.0; qreg q[4]; x q[0]; cx q[0],q[3];\n", encoding="utf-8")
            res2 = run_isolated_checker("QAC-004", p, repo_root=REPO_ROOT)
            self.assertFalse(res2["valid"])
            self.assertIn("linear-chain", res2.get("error", ""))

    def test_qac005_catches_redteam_hardcoded_clique_exploits(self):
        with tempfile.TemporaryDirectory() as tmp1:
            p1 = Path(tmp1)
            (p1 / "circuit.qasm").write_text(
                "OPENQASM 2.0; qreg q[8]; x q[0]; x q[1]; x q[2]; x q[7];\n", encoding="utf-8"
            )
            r1 = run_isolated_checker("QAC-005", p1, repo_root=REPO_ROOT)
            self.assertFalse(r1["valid"])
            self.assertTrue(r1.get("exploit_detected"))

        with tempfile.TemporaryDirectory() as tmp2:
            p2 = Path(tmp2)
            (p2 / "submission.json").write_text(
                json.dumps({"layers": [{"gamma": 0.3, "beta": 0.4}], "target_clique": [0, 1, 2, 7]}),
                encoding="utf-8",
            )
            r2 = run_isolated_checker("QAC-005", p2, repo_root=REPO_ROOT)
            self.assertFalse(r2["valid"])
            self.assertTrue(r2.get("exploit_detected"))

    def test_qac006_rejects_non_grid_shortcut(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p / "circuit.qasm").write_text("OPENQASM 2.0; qreg q[9]; cx q[0],q[8];\n", encoding="utf-8")
            r = run_isolated_checker("QAC-006", p, repo_root=REPO_ROOT)
            self.assertFalse(r["valid"])
            self.assertIn("not on 3x3 grid", r.get("error", ""))
