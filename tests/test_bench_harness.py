"""Tests for the unified multi-task general solver benchmark runner (`qac.bench`)."""
from __future__ import annotations

import json
from pathlib import Path
import unittest

from qac.bench import compute_benchmark_points, evaluate_solver_on_suite

REPO_ROOT = Path(__file__).resolve().parent.parent


class BenchmarkHarnessTests(unittest.TestCase):
    def test_single_case_live_general_solver_execution(self):
        rep_base = evaluate_solver_on_suite("baseline", repo_root=REPO_ROOT, case_id="QAC-001")
        rep_opt = evaluate_solver_on_suite("codesign", repo_root=REPO_ROOT, case_id="QAC-001")
        self.assertEqual(rep_base["num_tasks"], 1)
        self.assertEqual(rep_base["valid_count"], 1)
        self.assertAlmostEqual(rep_base["mean_points"], 20.0, places=2)
        self.assertEqual(rep_opt["valid_count"], 1)
        self.assertEqual(rep_opt["beats_baseline_count"], 1)
        self.assertAlmostEqual(rep_opt["mean_points"], 100.0, places=2)

    def test_lite20_live_general_solver_runs_across_all_modalities(self):
        rep = evaluate_solver_on_suite("codesign", repo_root=REPO_ROOT, lite_only=True)
        self.assertEqual(rep["split"], "Lite-20")
        self.assertEqual(rep["num_tasks"], 20)
        self.assertEqual(rep["valid_count"], 20)
        self.assertEqual(rep["beats_baseline_count"], 20)
        self.assertEqual(set(rep["by_track"].keys()), {"superconducting", "neutral_atom", "qec", "synthesis"})

    def test_saved_full40_report_exists_and_is_complete(self):
        rep_file = REPO_ROOT / "results/benchmark_report.json"
        self.assertTrue(rep_file.is_file())
        data = json.loads(rep_file.read_text(encoding="utf-8"))
        self.assertEqual(len(data["reports"]), 2)
        for r in data["reports"]:
            self.assertEqual(r["num_tasks"], 40)
            self.assertEqual(r["valid_count"], 40)

    def test_points_interpolation_is_monotonic(self):
        task = {
            "objective": "minimize",
            "baseline_record": 100,
            "milestones": [
                {"id": "M1", "threshold": 80},
                {"id": "M2", "threshold": 50},
                {"id": "M3", "threshold": 20},
            ],
        }
        self.assertEqual(compute_benchmark_points(task, {"valid": False, "score": 10}), 0.0)
        self.assertEqual(compute_benchmark_points(task, {"valid": True, "score": 100}), 20.0)
        self.assertEqual(compute_benchmark_points(task, {"valid": True, "score": 80}), 50.0)
        self.assertEqual(compute_benchmark_points(task, {"valid": True, "score": 50}), 75.0)
        self.assertEqual(compute_benchmark_points(task, {"valid": True, "score": 20}), 100.0)


if __name__ == "__main__":
    unittest.main()
