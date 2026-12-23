"""Automated GitHub Issue Intake, Isolated Checker Runner, and Leaderboard Updater
modeled after OpenRSI Physics Commons (`pc-intake`).
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent


def parse_issue_sections(body: str) -> dict[str, str]:
    """Parse GitHub YAML Issue Form rendered markdown (`### Heading\n\nValue`) into a dict."""
    sections: dict[str, str] = {}
    current_key: str | None = None
    buf: list[str] = []
    for line in (body or "").splitlines():
        m = re.match(r"^###\s+(.+?)\s*$", line)
        if m:
            if current_key is not None:
                sections[current_key] = "\n".join(buf).strip()
            current_key = m.group(1).strip().lower()
            buf = []
        else:
            buf.append(line)
    if current_key is not None:
        sections[current_key] = "\n".join(buf).strip()
    return sections


def extract_problem_id(title: str, body: str) -> str | None:
    for text in (title or "", body or ""):
        m = re.search(r"\b(QAC-\d{3})\b", text, flags=re.IGNORECASE)
        if m:
            return m.group(1).upper()
    return None


def extract_inline_code_blocks(text: str) -> list[tuple[str, str]]:
    """Return list of `(lang, content)` from fenced markdown blocks."""
    pattern = re.compile(r"```([A-Za-z0-9_-]*)\s*\n(.*?)```", flags=re.DOTALL)
    return [(m.group(1).strip().lower(), m.group(2)) for m in pattern.finditer(text or "")]


def run_isolated_checker(
    problem_id: str,
    submission_dir: Path,
    *,
    repo_root: Path = REPO_ROOT,
    timeout_s: float = 30.0,
) -> dict[str, Any]:
    """Copy a fresh problem package into an isolated temp directory and run `python -I tests/check.py`."""
    prob_dir = repo_root / "problems" / problem_id
    if not prob_dir.is_dir():
        return {"valid": False, "checker_error": True, "error": f"Unknown problem {problem_id}"}
    checker_src = prob_dir / "tests" / "check.py"
    if not checker_src.is_file():
        return {"valid": False, "no_checker": True, "error": f"No checker found for {problem_id}"}

    with tempfile.TemporaryDirectory(prefix=f"qac_sandbox_{problem_id}_") as tmp:
        tmp_path = Path(tmp)
        sandbox_prob = tmp_path / "problem"
        sandbox_sub = tmp_path / "submission"
        shutil.copytree(prob_dir / "tests", sandbox_prob / "tests")
        if (prob_dir / "files").is_dir():
            shutil.copytree(prob_dir / "files", sandbox_prob / "files")
        if (prob_dir / "task.json").is_file():
            shutil.copy2(prob_dir / "task.json", sandbox_prob / "task.json")
        shutil.copytree(repo_root / "qac", sandbox_prob / "qac")
        shutil.copytree(submission_dir, sandbox_sub)

        env = {
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
            "OMP_NUM_THREADS": "1",
            "OPENBLAS_NUM_THREADS": "1",
            "MKL_NUM_THREADS": "1",
        }
        cmd = [sys.executable, "-I", str(sandbox_prob / "tests" / "check.py"), str(sandbox_sub)]
        try:
            proc = subprocess.run(
                cmd,
                cwd=str(tmp_path),
                env=env,
                capture_output=True,
                text=True,
                timeout=timeout_s,
            )
        except subprocess.TimeoutExpired:
            return {"valid": False, "checker_error": True, "error": f"Checker timed out after {timeout_s}s"}

        stdout = proc.stdout.strip()
        stderr = proc.stderr.strip()
        verdict = None
        for line in reversed(stdout.splitlines()):
            line_s = line.strip()
            if line_s.startswith("{") and line_s.endswith("}"):
                try:
                    verdict = json.loads(line_s)
                    break
                except json.JSONDecodeError:
                    continue

        if verdict is None:
            return {
                "valid": False,
                "checker_error": True,
                "returncode": proc.returncode,
                "error": "Checker did not emit a JSON verdict line",
                "stdout": stdout[-1500:],
                "stderr": stderr[-1500:],
            }
        verdict["_raw_stdout"] = stdout[-2000:]
        verdict["_returncode"] = proc.returncode
        return verdict


def materialize_submission_from_issue(
    sections: dict[str, str],
    full_body: str,
    dest_dir: Path,
    *,
    repo_root: Path = REPO_ROOT,
) -> tuple[bool, str]:
    """Populate `dest_dir` from either a local/repo path in `Materials URL` or fenced blocks in the issue."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    materials = ""
    for key in ("materials url (repository or gist)", "materials", "materials url"):
        if key in sections:
            materials = sections[key].strip()
            break

    if materials and materials.lower() not in ("inline", "none", "n/a", "_no response_"):
        cand = Path(materials)
        if not cand.is_absolute():
            cand = (repo_root / materials).resolve()
        if cand.is_dir():
            sub_src = cand / "submission" if (cand / "submission").is_dir() else cand
            for item in sub_src.iterdir():
                if item.is_file():
                    shutil.copy2(item, dest_dir / item.name)
            return True, f"local:{materials}"

    inline_src = ""
    for key in ("inline submission payload (optional)", "inline submission payload"):
        if key in sections and sections[key].strip() and sections[key].strip() != "_No response_":
            inline_src = sections[key]
            break
    blocks = extract_inline_code_blocks(inline_src) or extract_inline_code_blocks(full_body)
    wrote = []
    for lang, code in blocks:
        code_s = code.strip()
        if not code_s:
            continue
        if lang in ("qasm", "openqasm") or "OPENQASM" in code_s[:64]:
            (dest_dir / "circuit.qasm").write_text(code_s + "\n", encoding="utf-8")
            wrote.append("circuit.qasm")
        elif lang == "json" or (code_s.startswith("{") and '"valid"' not in code_s):
            try:
                parsed = json.loads(code_s)
                if isinstance(parsed, dict) and "valid" in parsed and "score" in parsed and len(parsed) <= 7:
                    continue
                fname = "schedule.json" if "steps" in parsed and "initial_positions" in parsed else "submission.json"
                (dest_dir / fname).write_text(code_s + "\n", encoding="utf-8")
                wrote.append(fname)
            except json.JSONDecodeError:
                continue
    if wrote:
        return True, f"inline({', '.join(wrote)})"
    return False, "No submission files or valid inline ```qasm / ```json payload found in issue."


def process_issue_event(
    *,
    title: str,
    body: str,
    user: str = "contributor",
    issue_number: int = 0,
    comment_body: str = "",
    comment_user: str = "",
    repo_root: Path = REPO_ROOT,
) -> dict[str, Any]:
    """Process a GitHub Issue or Slash-Command Comment and return structured comment + labels."""
    if comment_body:
        c_strip = comment_body.strip()
        if c_strip.startswith("/claim"):
            return {
                "action": "claim",
                "add_labels": ["in-review"],
                "comment": (
                    f"Reviewer claim recorded for **@{comment_user or user}** (7-day review window). "
                    "Post `/review` followed by `Verdict: confirmed | minor | gap` on the next line when ready.\n"
                    "<!-- qac-intake:claim -->"
                ),
            }
        if c_strip.startswith("/review"):
            m_v = re.search(r"Verdict:\s*(confirmed|minor|gap)", c_strip, flags=re.IGNORECASE)
            verdict_word = m_v.group(1).lower() if m_v else "noted"
            lbl = {
                "confirmed": ["expert-reviewed"],
                "minor": ["needs-changes"],
                "gap": ["needs-changes"],
            }.get(verdict_word, ["needs-review"])
            return {
                "action": "review",
                "review_verdict": verdict_word,
                "add_labels": lbl,
                "comment": (
                    f"Recorded community review by **@{comment_user or user}** with verdict **`{verdict_word}`**.\n"
                    "<!-- qac-intake:review -->"
                ),
            }

    if title.strip().lower().startswith("[new problem]") or title.strip().lower().startswith("[newly posed problem]"):
        return {
            "action": "ack-problem",
            "add_labels": ["type:problem", "needs-review"],
            "comment": (
                "Thank you for proposing a new Quantum Computing Architecture problem to **QuantumArch Commons**.\n\n"
                "Next steps:\n"
                "1. Automated & maintainer triage checks that the hardware constraints, baseline record, and certificate verification rules are unambiguous and non-exploitable.\n"
                "2. Once accepted, the problem receives a permanent `QAC-XXX` identifier and deterministic `check.py` verifier.\n\n"
                "<sub>Automatic message from QuantumArch Commons intake.</sub>\n"
                "<!-- qac-intake:ack-problem -->"
            ),
        }

    if title.strip().lower().startswith("[challenge]"):
        return {
            "action": "ack-challenge",
            "add_labels": ["type:challenge", "needs-review"],
            "comment": (
                "Thank you for submitting a red-team challenge. Maintainers will run your exploit/evidence against the current checker in an isolated sandbox.\n\n"
                "<!-- qac-intake:ack-challenge -->"
            ),
        }

    problem_id = extract_problem_id(title, body)
    if not problem_id:
        return {
            "action": "needs-info",
            "add_labels": ["needs-info"],
            "comment": (
                "Could not identify a `QAC-XXX` problem ID in the issue title or body. "
                "Please include the problem ID (e.g. `[QAC-001] Solution: ...`).\n"
                "<!-- qac-intake:needs-id -->"
            ),
        }

    sections = parse_issue_sections(body)
    with tempfile.TemporaryDirectory(prefix="qac_issue_mat_") as tmp_sub:
        sub_path = Path(tmp_sub)
        ok_mat, source_desc = materialize_submission_from_issue(sections, body, sub_path, repo_root=repo_root)
        if not ok_mat:
            return {
                "action": "needs-info",
                "problem_id": problem_id,
                "add_labels": ["type:solution", "needs-info"],
                "comment": (
                    f"Thank you for submitting to **{problem_id}**. The intake bot could not extract a submission payload: "
                    f"{source_desc}\n\nPlease paste a fenced ```` ```qasm ```` or ```` ```json ```` block under **Inline Submission Payload** or provide a reachable repository path.\n"
                    "<!-- qac-intake:missing-payload -->"
                ),
            }

        verdict = run_isolated_checker(problem_id, sub_path, repo_root=repo_root)

    clean_verdict = {k: v for k, v in verdict.items() if not k.startswith("_")}
    verdict_json = json.dumps(clean_verdict, indent=2, ensure_ascii=False)

    if verdict.get("checker_error"):
        return {
            "action": "checker-error",
            "problem_id": problem_id,
            "verdict": clean_verdict,
            "add_labels": ["type:solution", "checker-error"],
            "comment": (
                f"**Automatic check of {problem_id}** (source: `{source_desc}`)\n\n"
                f"The checking program encountered an execution error:\n```json\n{verdict_json}\n```\n"
                "<!-- qac-intake:verdict -->"
            ),
        }

    labels = ["type:solution"]
    if verdict.get("valid"):
        labels.append("checker-passed")
        labels.append("needs-review")
        if verdict.get("beats_record"):
            labels.append("new-sota")
        traj = sections.get("ai trajectory link", sections.get("ai trajectory", "")).strip().lower()
        if verdict.get("level") == "A" and traj in ("", "not applicable", "none", "_no response_"):
            labels.append("needs-trace")
        headline = (
            "The checking program **accepted** the submission and confirmed a **NEW RECORD** over the baseline!"
            if verdict.get("beats_record")
            else "The checking program **accepted** the submission as physically valid and semantically exact."
        )
    else:
        labels.append("checker-failed")
        headline = "The checking program **rejected** the submission."

    comment = (
        f"**Automatic check of {problem_id}** (submitter: @{user}; source: `{source_desc}`)\n\n"
        f"{headline}\n\n"
        f"Verdict of `problems/{problem_id}/tests/check.py` (isolated fresh copy):\n"
        f"```json\n{verdict_json}\n```\n\n"
        "<sub>Automatic message from the QuantumArch Commons intake. Machine verification is step 1; "
        "record-breaking Grade A submissions also undergo trajectory & novelty review before permanent listing.</sub>\n"
        "<!-- qac-intake:verdict -->"
    )
    return {
        "action": "checked",
        "problem_id": problem_id,
        "verdict": clean_verdict,
        "add_labels": labels,
        "comment": comment,
    }


def record_accepted_contribution(
    *,
    issue_number: int,
    problem_id: str,
    solver: str,
    affiliation: str,
    verdict: dict[str, Any],
    summary: str,
    repo_root: Path = REPO_ROOT,
) -> None:
    """Update `problems/contributions.json` and `problems/index.json` when a solution is accepted."""
    idx_path = repo_root / "problems" / "index.json"
    contrib_path = repo_root / "problems" / "contributions.json"
    idx_data = json.loads(idx_path.read_text(encoding="utf-8"))
    contrib_data = json.loads(contrib_path.read_text(encoding="utf-8"))

    score = verdict["score"]
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    contrib_data["solutions"][str(issue_number)] = {
        "issue": issue_number,
        "problem": problem_id,
        "solver": solver,
        "affiliation": affiliation,
        "score": score,
        "level": verdict.get("level", "B"),
        "milestone": verdict.get("milestone"),
        "beats_record": bool(verdict.get("beats_record")),
        "summary": summary,
        "date": now_str,
        "verification": "Machine-verified",
    }

    for p in idx_data["problems"]:
        if p["id"] == problem_id:
            obj = p["objective"]
            cur = p["current_best"]
            improved = (score < cur) if obj == "minimize" else (score > cur)
            if improved:
                p["current_best"] = score
                p["current_holder"] = solver
                p["status"] = "partially_resolved"
            break

    contrib_path.write_text(json.dumps(contrib_data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    idx_path.write_text(json.dumps(idx_data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="QuantumArch Commons automated issue intake")
    ap.add_argument("--issue-file", help="Path to markdown file containing simulated GitHub issue")
    ap.add_argument("--title", default="", help="Issue title override")
    ap.add_argument("--from-env", action="store_true", help="Read ISSUE_* from GitHub Actions environment")
    ap.add_argument("--output-json", help="Write structured result JSON to file")
    ap.add_argument("--dry-run", action="store_true", help="Print result to stdout without mutating repo files")
    args = ap.parse_args(argv)

    if args.from_env:
        title = os.environ.get("ISSUE_TITLE", "")
        body = os.environ.get("ISSUE_BODY", "")
        user = os.environ.get("ISSUE_USER", "github-user")
        num = int(os.environ.get("ISSUE_NUMBER", "0") or 0)
        c_body = os.environ.get("COMMENT_BODY", "")
        c_user = os.environ.get("COMMENT_USER", "")
    elif args.issue_file:
        raw = Path(args.issue_file).read_text(encoding="utf-8")
        lines = raw.splitlines()
        if not args.title and lines and lines[0].startswith("# "):
            title = lines[0][2:].strip()
            body = "\n".join(lines[1:]).strip()
        else:
            title = args.title or "[QAC-001] Solution"
            body = raw
        user, num, c_body, c_user = "local-tester", 1, "", ""
    else:
        ap.error("Specify either --from-env or --issue-file")
        return 2

    res = process_issue_event(
        title=title,
        body=body,
        user=user,
        issue_number=num,
        comment_body=c_body,
        comment_user=c_user,
    )
    out_str = json.dumps(res, indent=2, ensure_ascii=False)
    if args.output_json:
        Path(args.output_json).write_text(out_str + "\n", encoding="utf-8")
    if args.dry_run or not args.output_json:
        print(out_str)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
