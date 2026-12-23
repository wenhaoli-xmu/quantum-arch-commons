"""Unified Full-Suite Benchmark Harness (`python3 -m qac.bench`).

Supports BOTH:
  1. Running any general-purpose solver/agent (`--solver baseline`, `--solver codesign`,
     or custom `module:callable`) across ALL 40 tasks (or `--lite` 20 tasks, or `--case QAC-XXX`)
     in isolated fresh-copy sandboxes!
  2. Computing standardized 0-100 leaderboard points (OpenPhysics-Bench convention:
     0 = invalid / below baseline, 20 = matches published baseline record, 50/75/100 = M1/M2/M3)
     and writing full JSON + Markdown evaluation tables (`results/`).
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import importlib
import json
from pathlib import Path
import tempfile
import time
from typing import Any, Callable

from qac.intake import REPO_ROOT, run_isolated_checker
from qac.solvers import baseline_solve_task, codesign_solve_task

SolverFn = Callable[[dict[str, Any], Path, Path], None]

BUILTIN_SOLVERS: dict[str, SolverFn] = {
    "baseline": baseline_solve_task,
    "codesign": codesign_solve_task,
}


def load_solver(spec: str) -> SolverFn:
    if spec in BUILTIN_SOLVERS:
        return BUILTIN_SOLVERS[spec]
    if ":" in spec:
        mod_name, fn_name = spec.split(":", 1)
        mod = importlib.import_module(mod_name)
        return getattr(mod, fn_name)
    raise ValueError(f"Unknown solver {spec!r}. Choose from {list(BUILTIN_SOLVERS)} or 'pkg.module:solve_fn'")


def compute_benchmark_points(task: dict[str, Any], verdict: dict[str, Any]) -> float:
    """Standardized 0-100 benchmark score modeled on OpenPhysics-Bench:
      - Invalid submission: 0.0
      - Worse than baseline record: >0 partial validity up to 10.0, or 0.0
      - Matches baseline record: 20.0 points
      - Piecewise linear interpolation through M1 (50 pts), M2 (75 pts), M3 (100 pts).
    """
    if not verdict.get("valid"):
        return 0.0
    score = float(verdict["score"])
    base = float(task["baseline_record"])
    obj = task["objective"]
    ms = sorted(
        [(m["id"], float(m["threshold"])) for m in task.get("milestones", [])],
        key=lambda x: x[0],
    )
    if len(ms) < 3:
        return 50.0 if verdict.get("beats_record") else 20.0

    t1, t2, t3 = ms[0][1], ms[1][1], ms[2][1]
    if obj == "minimize":
        if score > base + 1e-9:
            return round(max(0.0, 20.0 * (base / max(score, 1e-9))), 2)
        if abs(score - base) <= 1e-9:
            return 20.0
        knots = [(base, 20.0), (t1, 50.0), (t2, 75.0), (t3, 100.0)]
        if score <= t3:
            return 100.0
        for (x0, y0), (x1, y1) in zip(knots, knots[1:]):
            if x1 <= score <= x0:
                if abs(x0 - x1) < 1e-12:
                    return y1
                return round(y0 + (y1 - y0) * ((x0 - score) / (x0 - x1)), 2)
        return 20.0
    else:
        if score < base - 1e-9:
            return round(max(0.0, 20.0 * (score / max(base, 1e-9))), 2)
        if abs(score - base) <= 1e-9:
            return 20.0
        knots = [(base, 20.0), (t1, 50.0), (t2, 75.0), (t3, 100.0)]
        if score >= t3:
            return 100.0
        for (x0, y0), (x1, y1) in zip(knots, knots[1:]):
            if x0 <= score <= x1:
                if abs(x1 - x0) < 1e-12:
                    return y1
                return round(y0 + (y1 - y0) * ((score - x0) / (x1 - x0)), 2)
        return 20.0


def evaluate_solver_on_suite(
    solver_name: str,
    *,
    repo_root: Path = REPO_ROOT,
    lite_only: bool = False,
    case_id: str | None = None,
    use_saved_baselines: bool = False,
) -> dict[str, Any]:
    """Run `solver_name` across the selected benchmark tasks and verify every output via isolated `check.py`."""
    idx = json.loads((repo_root / "problems/index.json").read_text(encoding="utf-8"))
    tasks = idx["problems"]
    if case_id:
        tasks = [t for t in tasks if t["id"].upper() == case_id.upper()]
        if not tasks:
            raise ValueError(f"Task {case_id!r} not found in problems/index.json")
    elif lite_only:
        tasks = [t for t in tasks if t.get("in_lite")]

    solver_fn = None if use_saved_baselines else load_solver(solver_name)
    t_suite_start = time.perf_counter()
    rows: list[dict[str, Any]] = []

    for t in tasks:
        pid = t["id"]
        prob_dir = repo_root / "problems" / pid
        task_full = json.loads((prob_dir / "task.json").read_text(encoding="utf-8"))
        t0 = time.perf_counter()

        if use_saved_baselines:
            sub_folder = "optimized" if solver_name == "codesign" else "reference"
            saved_dir = prob_dir / "baselines" / sub_folder
            verdict = run_isolated_checker(pid, saved_dir, repo_root=repo_root)
            solve_ms = 0.0
        else:
            with tempfile.TemporaryDirectory(prefix=f"qac_bench_out_{pid}_") as tmp_out:
                out_path = Path(tmp_out)
                # Give solver a read-only copy of files/ + task.json (never tests/!)
                with tempfile.TemporaryDirectory(prefix=f"qac_bench_in_{pid}_") as tmp_in:
                    in_files = Path(tmp_in) / "files"
                    import shutil
                    shutil.copytree(prob_dir / "files", in_files)
                    t_s0 = time.perf_counter()
                    solver_fn(task_full, in_files, out_path)
                    solve_ms = (time.perf_counter() - t_s0) * 1000.0
                verdict = run_isolated_checker(pid, out_path, repo_root=repo_root)

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        pts = compute_benchmark_points(task_full, verdict)
        rows.append({
            "id": pid,
            "title": t["title"],
            "modality": t["modality"],
            "task_type": task_full["task_type"],
            "objective": t["objective"],
            "metric": t["metric_name"],
            "baseline_record": t["baseline_record"],
            "valid": bool(verdict.get("valid")),
            "score": verdict.get("score"),
            "beats_record": bool(verdict.get("beats_record")),
            "milestone": verdict.get("milestone"),
            "level": verdict.get("level"),
            "points": pts,
            "solve_ms": round(solve_ms, 2),
            "total_ms": round(elapsed_ms, 2),
            "error": verdict.get("error"),
        })

    total_s = time.perf_counter() - t_suite_start
    n = max(1, len(rows))
    valid_cnt = sum(1 for r in rows if r["valid"])
    beat_cnt = sum(1 for r in rows if r["beats_record"])
    mean_pts = round(sum(r["points"] for r in rows) / n, 2)

    by_track: dict[str, dict[str, Any]] = {}
    for mod in ("superconducting", "neutral_atom", "qec", "synthesis"):
        sub = [r for r in rows if r["modality"] == mod]
        if sub:
            by_track[mod] = {
                "tasks": len(sub),
                "valid": sum(1 for r in sub if r["valid"]),
                "beats_record": sum(1 for r in sub if r["beats_record"]),
                "mean_points": round(sum(r["points"] for r in sub) / len(sub), 2),
            }

    return {
        "solver": solver_name,
        "mode": "saved_baselines" if use_saved_baselines else "live_general_solver",
        "split": f"case:{case_id}" if case_id else ("Lite-20" if lite_only else f"Full-{len(rows)}"),
        "evaluated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "num_tasks": len(rows),
        "valid_count": valid_cnt,
        "pass_rate": round(valid_cnt / n, 4),
        "beats_baseline_count": beat_cnt,
        "beats_baseline_rate": round(beat_cnt / n, 4),
        "mean_points": mean_pts,
        "elapsed_seconds": round(total_s, 3),
        "by_track": by_track,
        "tasks": rows,
    }


def format_markdown_report(reports: list[dict[str, Any]]) -> str:
    lines = [
        "# QuantumArch-Bench Full-Suite Evaluation Report",
        "",
        f"Generated: `{reports[0]['evaluated_at']}` · Tasks evaluated per run: **`{reports[0]['num_tasks']}`** (`100%` isolated `python3 -I check.py` verification).",
        "",
        "## 1. Overall Solver Leaderboard (0–100 Points Scale)",
        "",
        "| Solver / Agent | Mode | Tasks | Valid Pass Rate | Beats VQS Baseline | Superconducting | Neutral-Atom | QEC | Chemistry/Biomed/Finance | **Mean Points** | Wall Time |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for rep in reports:
        bt = rep["by_track"]
        lines.append(
            f"| **`{rep['solver']}`** | `{rep['mode']}` | {rep['num_tasks']} | "
            f"{rep['valid_count']}/{rep['num_tasks']} ({rep['pass_rate']*100:.0f}%) | "
            f"{rep['beats_baseline_count']}/{rep['num_tasks']} ({rep['beats_baseline_rate']*100:.0f}%) | "
            f"{bt.get('superconducting', {}).get('mean_points', 0):.1f} | "
            f"{bt.get('neutral_atom', {}).get('mean_points', 0):.1f} | "
            f"{bt.get('qec', {}).get('mean_points', 0):.1f} | "
            f"{bt.get('synthesis', {}).get('mean_points', 0):.1f} | "
            f"**{rep['mean_points']:.2f}** | {rep['elapsed_seconds']:.2f}s |"
        )

    # Per-task side-by-side comparison table
    by_solver = {rep["solver"]: {r["id"]: r for r in rep["tasks"]} for rep in reports}
    primary = reports[-1]["tasks"]
    base_map = by_solver.get("baseline", {})

    lines += [
        "",
        "## 2. Per-Task Results Across All 40 VisualQuantumStudio Benchmarks",
        "",
        "| ID | Modality | Task Title | Metric (Dir) | Baseline Score | Co-Design Score | Milestone | Points | Status |",
        "|---|---|---|---|---:|---:|---|---:|---|",
    ]
    for r in primary:
        pid = r["id"]
        b_score = base_map.get(pid, {}).get("score", r["baseline_record"])
        dir_arrow = "↓" if r["objective"] == "minimize" else "↑"
        ms_str = r["milestone"] or "—"
        status_str = "NEW RECORD" if r["beats_record"] else ("VALID" if r["valid"] else "FAIL")
        lines.append(
            f"| `{pid}` | `{r['modality']}` | {r['title']} | `{r['metric']}` ({dir_arrow}) | "
            f"`{b_score}` | **`{r['score']}`** | `{ms_str}` | **{r['points']:.1f}** | {status_str} |"
        )
    lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="QuantumArch-Bench full-suite evaluator")
    ap.add_argument("--solver", default="all", help="'all', 'baseline', 'codesign', or 'module:solve_fn'")
    ap.add_argument("--lite", action="store_true", help="Evaluate only the Lite-20 subset")
    ap.add_argument("--case", help="Evaluate a single task ID (e.g. QAC-030)")
    ap.add_argument("--use-saved", action="store_true", help="Verify saved reference/optimized directories directly")
    ap.add_argument("--write-results", action="store_true", help="Write results/benchmark_report.json & BENCHMARK_RESULTS.md")
    ap.add_argument("--output-dir", help="Custom directory to write benchmark_report.json & BENCHMARK_RESULTS.md")
    args = ap.parse_args(argv)

    solvers = ["baseline", "codesign"] if args.solver == "all" else [args.solver]
    reports = []
    for s in solvers:
        rep = evaluate_solver_on_suite(
            s,
            lite_only=args.lite,
            case_id=args.case,
            use_saved_baselines=args.use_saved,
        )
        reports.append(rep)
        print(
            f"[{rep['solver']:10s} | {rep['split']}] valid={rep['valid_count']}/{rep['num_tasks']} "
            f"beats_baseline={rep['beats_baseline_count']}/{rep['num_tasks']} "
            f"mean_points={rep['mean_points']:.2f}/100 ({rep['elapsed_seconds']:.2f}s)"
        )

    if args.write_results or args.output_dir:
        res_dir = Path(args.output_dir) if args.output_dir else (REPO_ROOT / "results")
        res_dir.mkdir(parents=True, exist_ok=True)
        (res_dir / "benchmark_report.json").write_text(
            json.dumps({"reports": reports}, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        (res_dir / "BENCHMARK_RESULTS.md").write_text(format_markdown_report(reports), encoding="utf-8")
        print(f"Saved full evaluation report to {res_dir / 'BENCHMARK_RESULTS.md'}")

    return 0 if all(r["valid_count"] == r["num_tasks"] for r in reports) else 1


if __name__ == "__main__":
    raise SystemExit(main())
