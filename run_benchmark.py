"""Batch benchmark runner and Markdown report generator for Blind-TDD experiments."""

from __future__ import annotations

import argparse
import json
import statistics
import subprocess
import sys
import tempfile
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

LAB_ROOT = Path(__file__).resolve().parent
ALL_TASKS = ("semver_range", "cron_next", "mini_sql", "mini_merge3", "pkg_solver")
ALL_MODES = ("single", "workflow", "team")


def _fmt_mean_std(values: list[float], digits: int = 1) -> str:
    if not values:
        return "-"
    mean = statistics.mean(values)
    if len(values) == 1:
        return f"{mean:.{digits}f}"
    std = statistics.stdev(values)
    return f"{mean:.{digits}f} ± {std:.{digits}f}"


def _workflow_status(row: dict[str, Any]) -> str | None:
    output = row.get("output")
    if row["mode"] != "workflow":
        return None
    status = row.get("workflow_status") or (output.get("status") if isinstance(output, dict) else None)
    return status if isinstance(status, str) else None


def _workflow_success(mode: str, rows: list[dict[str, Any]]) -> str:
    if mode != "workflow":
        return "-"
    completed = sum(row.get("status") == "completed" and _workflow_status(row) == "ok" for row in rows)
    return f"{completed}/{len(rows)}"


def _build_markdown(exp_id: str, meta: dict[str, Any], rows: list[dict[str, Any]]) -> str:
    lines = [
        f"# Benchmark Results: `{exp_id}`",
        "",
        f"- **Model**: `{meta['model']}` (`reasoning_effort={meta.get('reasoning_effort')}`)",
        f"- **Budget**: `{meta['budget']}` (role_budget=`{meta['role_budget']}`, timeout=`{meta['timeout']}s`)",
        f"- **Tasks**: {', '.join(meta['tasks'])}",
        f"- **Modes**: {', '.join(meta['modes'])} (runs per cell: `{meta['runs']}`)",
        "",
        "## Per-Task Summary",
        "",
        "| Task | Mode | Runs | Conformance Full-Pass | Workflow Success | Avg Case Pass Rate | Avg Tokens | Avg Duration (s) |",
        "| :--- | :--- | ---: | :--- | :--- | ---: | ---: | ---: |",
    ]
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        grouped[(r["task"], r["mode"])].append(r)

    for task in meta["tasks"]:
        for mode in meta["modes"]:
            cell = grouped.get((task, mode), [])
            if not cell:
                continue
            full_pass = sum(1 for c in cell if c.get("conformance_ok"))
            rates = [float(c.get("conformance_pass_rate", 0.0)) * 100.0 for c in cell]
            toks = [float(c.get("tokens", 0)) for c in cell]
            secs = [float(c.get("duration_sec", 0.0)) for c in cell]
            lines.append(
                f"| `{task}` | `{mode}` | {len(cell)} | {full_pass}/{len(cell)} | {_workflow_success(mode, cell)} | "
                f"{_fmt_mean_std(rates, 1)}% | {_fmt_mean_std(toks, 0)} | {_fmt_mean_std(secs, 1)} |"
            )

    lines.extend([
        "",
        "## Aggregate by Mode",
        "",
        "| Mode | Total Runs | Conformance Full-Pass Rate | Workflow Success | Mean Case Pass Rate | Mean Tokens | Mean Duration (s) |",
        "| :--- | ---: | :--- | :--- | ---: | ---: | ---: |",
    ])
    for mode in meta["modes"]:
        mrows = [r for r in rows if r["mode"] == mode]
        if not mrows:
            continue
        fp = sum(1 for c in mrows if c.get("conformance_ok"))
        rates = [float(c.get("conformance_pass_rate", 0.0)) * 100.0 for c in mrows]
        toks = [float(c.get("tokens", 0)) for c in mrows]
        secs = [float(c.get("duration_sec", 0.0)) for c in mrows]
        lines.append(
            f"| `{mode}` | {len(mrows)} | {fp}/{len(mrows)} ({100.0 * fp / len(mrows):.1f}%) | "
            f"{_workflow_success(mode, mrows)} | "
            f"{statistics.mean(rates):.1f}% | {statistics.mean(toks):.0f} | {statistics.mean(secs):.1f} |"
        )

    lines.extend([
        "",
        "## Individual Runs",
        "",
        "| Run ID | Task | Mode | Runner Status | Workflow Status | Conformance | Tokens | Duration (s) | Note |",
        "| :--- | :--- | :--- | :--- | :--- | :--- | ---: | ---: | :--- |",
    ])
    for r in rows:
        conf = f"{r.get('conformance_passed', 0)}/{r.get('conformance_total', 0)}"
        if r.get("conformance_status") and not r.get("conformance_ok"):
            conf += f" ({r['conformance_status']})"
        note = " ".join(str(r.get("reason") or "").split())[-120:].replace("|", r"\|")
        output = r.get("output")
        if r["mode"] == "workflow" and isinstance(output, dict) and isinstance(output.get("rounds"), list):
            note = ", ".join(filter(None, (note, f"rounds={len(output['rounds'])}")))
        lines.append(
            f"| `{r['run_id']}` | `{r['task']}` | `{r['mode']}` | `{r.get('status')}` | "
            f"{_workflow_status(r) or '-'} | {conf} | {r.get('tokens', 0)} | {r.get('duration_sec', 0.0)} | {note} |"
        )
    return "\n".join(lines) + "\n"


def _read_run_summary(
    proc: subprocess.CompletedProcess[str], summary_path: Path, run_id: str, task: str, mode: str,
) -> dict[str, Any]:
    if proc.returncode == 0:
        try:
            row = json.loads(summary_path.read_text(encoding="utf-8"))
            if not isinstance(row, dict) or (
                row.get("run_id"), row.get("task"), row.get("mode")
            ) != (run_id, task, mode):
                raise ValueError("summary identifies a different run")
            return row
        except (OSError, ValueError) as exc:
            reason = f"Cannot read run summary: {exc}"
    else:
        reason = f"Runner exit code {proc.returncode}: {(proc.stderr or proc.stdout)[-300:].strip()}"
    return {
        "run_id": run_id,
        "task": task,
        "mode": mode,
        "status": "runner_error",
        "reason": reason,
        "tokens": 0,
        "duration_sec": 0.0,
        "conformance_ok": False,
        "conformance_status": "not_run",
        "conformance_passed": 0,
        "conformance_total": 0,
        "conformance_pass_rate": 0.0,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--exp-id", default=None)
    parser.add_argument("--tasks", default="all", help="Comma-separated task names or 'all'")
    parser.add_argument("--modes", default="single,workflow", help="Comma-separated modes")
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--env-file", default=str(LAB_ROOT / ".env.flashlite"))
    parser.add_argument("--budget", type=int, default=200_000)
    parser.add_argument("--role-budget", type=int, default=80_000)
    parser.add_argument("--max-steps", type=int, default=25)
    parser.add_argument("--max-rounds", type=int, default=2)
    parser.add_argument("--timeout", type=float, default=240.0)
    args = parser.parse_args()

    tasks = list(ALL_TASKS) if args.tasks == "all" else [t.strip() for t in args.tasks.split(",") if t.strip()]
    modes = [m.strip() for m in args.modes.split(",") if m.strip()]
    task_root = LAB_ROOT / "tasks"
    if not tasks or len(tasks) != len(set(tasks)) or any(
        Path(task).name != task or task in {".", ".."} or not (task_root / task).is_dir() for task in tasks
    ):
        parser.error("--tasks must select distinct task directories")
    if not modes or set(modes) - set(ALL_MODES) or len(modes) != len(set(modes)):
        parser.error("--modes must select distinct known modes")
    if args.runs < 1:
        parser.error("--runs must be at least 1")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    exp_id = args.exp_id or f"exp_{stamp}"
    records = (LAB_ROOT / "records").resolve()
    exp_dir = (records / exp_id).resolve()
    if Path(exp_id).is_absolute() or exp_dir == records or not exp_dir.is_relative_to(records):
        parser.error("--exp-id must identify a directory under records")
    try:
        exp_dir.mkdir(parents=True)
    except FileExistsError:
        exp_dir = Path(tempfile.mkdtemp(prefix=f"{exp_dir.name}_", dir=exp_dir.parent))
    actual_exp_id = exp_dir.relative_to(records).as_posix()
    if actual_exp_id != exp_id:
        print(f"[benchmark] saving this attempt as {actual_exp_id}", flush=True)
    exp_id = actual_exp_id

    rows: list[dict[str, Any]] = []
    meta: dict[str, Any] = {
        "exp_id": exp_id,
        "tasks": tasks,
        "modes": modes,
        "runs": args.runs,
        "env_file": args.env_file,
        "budget": args.budget,
        "role_budget": args.role_budget,
        "timeout": args.timeout,
        "model": None,
        "reasoning_effort": None,
    }

    for task in tasks:
        for mode in modes:
            for r_idx in range(1, args.runs + 1):
                run_id = f"{exp_id}/{task}__{mode}__r{r_idx}"
                print(f"[benchmark] running {run_id} ...", flush=True)
                cmd = [
                    sys.executable,
                    str(LAB_ROOT / "run_eval.py"),
                    "--mode", mode,
                    "--task", task,
                    "--env-file", args.env_file,
                    "--budget", str(args.budget),
                    "--role-budget", str(args.role_budget),
                    "--max-steps", str(args.max_steps),
                    "--max-rounds", str(args.max_rounds),
                    "--timeout", str(args.timeout),
                    "--run-id", run_id,
                ]
                proc = subprocess.run(cmd, cwd=LAB_ROOT, capture_output=True, text=True)
                summary_path = LAB_ROOT / "records" / run_id / "summary.json"
                row = _read_run_summary(proc, summary_path, run_id, task, mode)
                if meta["model"] is None and row.get("model"):
                    meta["model"] = row["model"]
                    meta["reasoning_effort"] = row.get("reasoning_effort")
                rows.append(row)
                print(
                    f"  -> status={row.get('status')} workflow={_workflow_status(row) or '-'} "
                    f"conf={row.get('conformance_passed')}/{row.get('conformance_total')} ({row.get('conformance_status')}) "
                    f"tokens={row.get('tokens')} sec={row.get('duration_sec')}",
                    flush=True,
                )
                # Persist incremental results after every single run
                reports = {
                    "results.json": json.dumps({"meta": meta, "runs": rows}, ensure_ascii=False, indent=2),
                    "results.md": _build_markdown(exp_id, meta, rows),
                }
                for filename, content in reports.items():
                    pending = exp_dir / f".{filename}.tmp"
                    pending.write_text(content, encoding="utf-8")
                    pending.replace(exp_dir / filename)

    print(f"\nDone. Report saved to {exp_dir / 'results.md'}", flush=True)


if __name__ == "__main__":
    main()
