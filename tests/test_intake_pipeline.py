"""Tests for GitHub Issue intake parsing, automated verdict comments, label assignment,
slash-command review workflows, and leaderboard archival.
"""
from __future__ import annotations

import json
from pathlib import Path
import shutil
import tempfile
import unittest

from qac.intake import process_issue_event, record_accepted_contribution

REPO_ROOT = Path(__file__).resolve().parent.parent


class IntakePipelineTests(unittest.TestCase):
    def test_inline_sota_solution_issue_passes_and_assigns_new_sota_label(self):
        md = (REPO_ROOT / "tests/fixtures/sample_solution_issue.md").read_text(encoding="utf-8")
        lines = md.splitlines()
        title = lines[0][2:].strip()
        body = "\n".join(lines[1:])

        res = process_issue_event(title=title, body=body, user="wenhaoli-xmu", issue_number=42, repo_root=REPO_ROOT)
        self.assertEqual(res["action"], "checked")
        self.assertEqual(res["problem_id"], "QAC-004")
        self.assertTrue(res["verdict"]["valid"])
        self.assertTrue(res["verdict"]["beats_record"])
        self.assertEqual(res["verdict"]["score"], 6)
        self.assertIn("checker-passed", res["add_labels"])
        self.assertIn("new-sota", res["add_labels"])
        self.assertNotIn("needs-trace", res["add_labels"])
        self.assertIn("NEW RECORD", res["comment"])

    def test_grade_a_without_ai_trajectory_gets_needs_trace_label(self):
        md = (REPO_ROOT / "tests/fixtures/sample_solution_issue.md").read_text(encoding="utf-8")
        md_no_trace = md.replace("https://gist.github.com/example/redacted-qac004-trace", "not applicable")
        lines = md_no_trace.splitlines()
        res = process_issue_event(title=lines[0][2:], body="\n".join(lines[1:]), user="agent01", repo_root=REPO_ROOT)
        self.assertTrue(res["verdict"]["valid"])
        self.assertEqual(res["verdict"]["level"], "A")
        self.assertIn("needs-trace", res["add_labels"])

    def test_invalid_inline_circuit_gets_checker_failed_label(self):
        body = "### Problem\n\nQAC-004\n\n### Materials URL\n\ninline\n\n### Inline Submission Payload\n\n```qasm\nOPENQASM 2.0;\nqreg q[4];\nx q[0];\nx q[1];\n```\n"
        res = process_issue_event(title="[QAC-004] Solution: 0-CX attempt", body=body, user="bob", repo_root=REPO_ROOT)
        self.assertFalse(res["verdict"]["valid"])
        self.assertIn("checker-failed", res["add_labels"])

    def test_problem_proposal_challenge_and_review_slash_commands(self):
        p_res = process_issue_event(title="[New problem] Surface-5 lattice surgery routing", body="...", repo_root=REPO_ROOT)
        self.assertEqual(p_res["action"], "ack-problem")
        self.assertIn("type:problem", p_res["add_labels"])

        c_res = process_issue_event(title="[Challenge] QAC-002: tighter acceleration bound", body="...", repo_root=REPO_ROOT)
        self.assertEqual(c_res["action"], "ack-challenge")
        self.assertIn("type:challenge", c_res["add_labels"])

        claim_res = process_issue_event(
            title="[QAC-004] Solution", body="...", comment_body="/claim", comment_user="hmyuuu", repo_root=REPO_ROOT
        )
        self.assertEqual(claim_res["action"], "claim")
        self.assertIn("in-review", claim_res["add_labels"])

        rev_res = process_issue_event(
            title="[QAC-004] Solution",
            body="...",
            comment_body="/review\nVerdict: confirmed\nChecked SVD angles and 5-CNOT parity ladder.",
            comment_user="hmyuuu",
            repo_root=REPO_ROOT,
        )
        self.assertEqual(rev_res["action"], "review")
        self.assertEqual(rev_res["review_verdict"], "confirmed")
        self.assertIn("expert-reviewed", rev_res["add_labels"])

    def test_record_accepted_contribution_updates_index_and_leaderboard(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_repo = Path(tmp) / "repo"
            (tmp_repo / "problems").mkdir(parents=True)
            shutil.copy2(REPO_ROOT / "problems/index.json", tmp_repo / "problems/index.json")
            shutil.copy2(REPO_ROOT / "problems/contributions.json", tmp_repo / "problems/contributions.json")

            record_accepted_contribution(
                issue_number=7,
                problem_id="QAC-004",
                solver="Wenhao Li",
                affiliation="Open-QI",
                verdict={"valid": True, "score": 6, "level": "A", "milestone": "M3", "beats_record": True},
                summary="6-CX analytical Schmidt + GF(2) linear-chain loader",
                repo_root=tmp_repo,
            )
            idx = json.loads((tmp_repo / "problems/index.json").read_text(encoding="utf-8"))
            p4 = next(p for p in idx["problems"] if p["id"] == "QAC-004")
            self.assertEqual(p4["current_best"], 6)
            self.assertEqual(p4["current_holder"], "Wenhao Li")
            self.assertEqual(p4["status"], "partially_resolved")

            contrib = json.loads((tmp_repo / "problems/contributions.json").read_text(encoding="utf-8"))
            self.assertEqual(contrib["solutions"]["7"]["score"], 6)
