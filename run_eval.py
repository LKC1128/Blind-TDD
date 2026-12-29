"""Unified evaluation runner for Single vs Blind-TDD Workflow vs Team."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from opencollab import OpenCollab
from opencollab.teams import declared_role_budgets
from opencollab.tools import builtin_tools
from pytest_runner import run_pytest
from workflows.blind_tdd import blind_tdd

LAB_ROOT = Path(__file__).resolve().parent
_VENV_BIN = str(Path(sys.executable).parent)
if os.environ.get("PATH", "").split(os.pathsep)[0] != _VENV_BIN:
    os.environ["PATH"] = _VENV_BIN + os.pathsep + os.environ.get("PATH", "")

SINGLE_PROMPT = """Read `SPEC.md` and the starter stub in `solution.py`.
Implement the full specification in `solution.py` using Python standard library only.
You may write and run tests with `pytest` to verify your implementation against every requirement and edge case in `SPEC.md`.
Do NOT modify `SPEC.md`. Keep your final response concise.
"""

TEAM_PROMPT = """Complete the Blind-TDD task for `SPEC.md` in this workspace.
Spawn `spec_tester` and `implementer` in parallel first so they work from `SPEC.md` independently,
then run `pytest -q test_spec.py` and arbitrate any failures (up to 2 rounds).
"""


def _load_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        values[k.strip()] = v.strip()
    return values


def _init_git_workspace(src_workspace: Path, dst_workspace: Path) -> None:
    shutil.copytree(src_workspace, dst_workspace)
    (dst_workspace / ".gitignore").write_text(
        "__pycache__/\n*.pyc\n*.pyo\n.pytest_cache/\n",
        encoding="utf-8",
    )
    subprocess.run(["git", "init", "-q"], cwd=dst_workspace, check=True)
    subprocess.run(["git", "config", "user.email", "eval@local"], cwd=dst_workspace, check=True)
    subprocess.run(["git", "config", "user.name", "BlindTDDEval"], cwd=dst_workspace, check=True)
    subprocess.run(["git", "add", "."], cwd=dst_workspace, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "initial task workspace"], cwd=dst_workspace, check=True)


def _run_conformance(submission: Path, suite: bytes, starter: bytes) -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="oc_conformance_") as tmp:
        directory = Path(tmp)
        test_file = "conformance_test.py"
        (directory / test_file).write_bytes(suite)
        solution = directory / "solution.py"
        solution.write_bytes(starter)
        plan = run_pytest(directory, test_file, collect_only=True)
        expected = set(plan.collected)
        outcomes: dict[str, str] = {}
        output = plan.output

        if plan.returncode is None:
            status = "suite_timeout"
        elif plan.returncode != 0 or not expected or len(expected) != len(plan.collected):
            status = "suite_error"
        elif not submission.is_file():
            status = "missing_solution"
            output += "\nThe run did not deliver a solution.py file.\n"
        else:
            shutil.copyfile(submission, solution)
            result = run_pytest(directory, test_file)
            outcomes = result.outcomes
            output = result.output
            if result.returncode is None:
                status = "timeout"
            elif (
                len(result.collected) != len(expected)
                or set(result.collected) != expected
                or result.outcomes.keys() - expected
            ):
                status = "incomplete"
                output += "\nCollected or reported cases differ from the official suite.\n"
            elif result.returncode == 0 and all(outcomes.get(case) == "passed" for case in expected):
                status = "passed"
            else:
                status = "failed"

    case_outcomes = [outcomes.get(case) for case in expected]
    passed = case_outcomes.count("passed")
    total = len(expected)
    return {
        "ok": status == "passed",
        "status": status,
        "passed": passed,
        "failed": case_outcomes.count("failed"),
        "errors": case_outcomes.count("error"),
        "skipped": case_outcomes.count("skipped"),
        "missing": case_outcomes.count(None),
        "total": total,
        "pass_rate": round(passed / total, 4) if total else 0.0,
        "output": output,
    }


async def run_once(args: argparse.Namespace) -> dict[str, Any]:
    task_root = LAB_ROOT / "tasks"
    task_dir = (task_root / args.task).resolve()
    if task_dir.parent != task_root or args.task != task_dir.name or not task_dir.is_dir():
        raise SystemExit(f"Unknown task: {args.task}")
    suite = (task_dir / "conformance_test.py").read_bytes()
    starter = (task_dir / "workspace" / "solution.py").read_bytes()

    role_budgets = {}
    if args.mode == "team":
        team_path = Path(getattr(args, "team_config", LAB_ROOT / "team.yaml")).expanduser().resolve()
        role_budgets = declared_role_budgets(str(team_path))

    env_values = _load_env_file(Path(args.env_file)) if args.env_file else {}
    provider = args.provider or env_values.get("OPENCOLLAB_PROVIDER", "openai")
    base_url = args.base_url or env_values.get("OPENCOLLAB_BASE_URL")
    model = args.model or env_values.get("OPENCOLLAB_MODEL")
    api_key = args.api_key or env_values.get("OPENCOLLAB_API_KEY")

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    run_id = args.run_id or f"{stamp}_{args.task}_{args.mode}"
    records = (LAB_ROOT / "records").resolve()
    record_dir = (records / run_id).resolve()
    if Path(run_id).is_absolute() or record_dir == records or not record_dir.is_relative_to(records):
        raise SystemExit(f"Invalid run ID: {run_id}")
    try:
        record_dir.mkdir(parents=True)
    except FileExistsError:
        raise SystemExit(f"Run ID already exists: {run_id}") from None
    artifacts_dir = record_dir / "artifacts"

    with tempfile.TemporaryDirectory(prefix=f"oc_{args.task}_") as tmp:
        workspace = Path(tmp) / "repo"
        _init_git_workspace(task_dir / "workspace", workspace)

        cfg: dict[str, Any] = {"llm_max_retries": 0, "temperature": float(env_values.get("OPENCOLLAB_TEMPERATURE", "0.2"))}
        if "OPENCOLLAB_MAX_OUTPUT_TOKENS" in env_values:
            cfg["max_output_tokens"] = int(env_values["OPENCOLLAB_MAX_OUTPUT_TOKENS"])
        if "OPENCOLLAB_REASONING_EFFORT" in env_values:
            cfg["reasoning_effort"] = env_values["OPENCOLLAB_REASONING_EFFORT"]
        oc = OpenCollab(
            workspace,
            provider=provider,
            base_url=base_url,
            model=model,
            api_key=api_key,
            config=cfg,
        )

        t0 = time.perf_counter()
        if args.mode == "single":
            res = await oc.agent(
                SINGLE_PROMPT,
                tools=builtin_tools("file_read", "file_write", "apply_patch", "bash", headless=False),
                budget=args.budget,
                max_steps=args.max_steps,
                timeout=args.timeout,
                artifacts=artifacts_dir,
                trace=True,
                run_id=run_id,
            )
        elif args.mode == "workflow":
            res = await oc.workflow(
                blind_tdd,
                {"max_rounds": args.max_rounds, "role_budget": args.role_budget},
                budget=args.budget,
                max_steps=args.max_steps,
                timeout=args.timeout,
                artifacts=artifacts_dir,
                trace=True,
                run_id=run_id,
            )
        elif args.mode == "team":
            res = await oc.team(
                TEAM_PROMPT.replace("Spawn ", "Use message_agent to assign tasks to the prebuilt roles ")
                if role_budgets else TEAM_PROMPT,
                config=team_path,
                budget=None if role_budgets else args.budget,
                prebuild_team=bool(role_budgets),
                max_steps=args.max_steps,
                timeout=args.timeout,
                artifacts=artifacts_dir,
                trace=True,
                use_worktrees=True,
                allow_unisolated_shell=True,
                run_id=run_id,
            )
        else:
            raise SystemExit(f"Unsupported mode: {args.mode}")
        elapsed = round(time.perf_counter() - t0, 2)

        # Save generated files for auditability
        for fname in ("solution.py", "test_spec.py"):
            src = workspace / fname
            if src.is_file() and not src.is_symlink():
                shutil.copy2(src, record_dir / fname)

        conformance = _run_conformance(record_dir / "solution.py", suite, starter)
        (record_dir / "conformance_output.txt").write_text(conformance["output"], encoding="utf-8")

    workflow_status = None
    if args.mode == "workflow" and isinstance(res.output, dict):
        workflow_status = res.output.get("status")
    summary = {
        "run_id": run_id,
        "task": args.task,
        "mode": args.mode,
        "model": oc.configuration["model"],
        "reasoning_effort": oc.configuration.get("reasoning_effort"),
        "budget": sum(role_budgets.values()) if role_budgets else args.budget,
        "status": res.status,
        "reason": res.reason,
        "error": None if res.error is None else f"{type(res.error).__name__}: {res.error}",
        "tokens": res.tokens,
        "duration_sec": elapsed,
        "workflow_status": workflow_status,
        "conformance_ok": conformance["ok"],
        "conformance_status": conformance["status"],
        "conformance_passed": conformance["passed"],
        "conformance_failed": conformance["failed"],
        "conformance_errors": conformance["errors"],
        "conformance_skipped": conformance["skipped"],
        "conformance_missing": conformance["missing"],
        "conformance_total": conformance["total"],
        "conformance_pass_rate": conformance["pass_rate"],
        "output": res.output,
        "record_dir": str(record_dir),
    }
    if args.mode == "team":
        summary.update(team_config=str(team_path), role_budgets=role_budgets,
                       prebuild_team=bool(role_budgets))
    (record_dir / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return summary


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["single", "workflow", "team"], required=True)
    parser.add_argument("--task", required=True)
    parser.add_argument("--env-file", default=str(LAB_ROOT / ".env.flashlite"))
    parser.add_argument("--provider", default=None)
    parser.add_argument("--base-url", default=None)
    parser.add_argument("--model", default=None)
    parser.add_argument("--api-key", default=None)
    parser.add_argument("--budget", type=int, default=120_000)
    parser.add_argument("--team-config", type=Path, default=LAB_ROOT / "team.yaml",
                        help="Team YAML. Declared role budgets replace the shared budget.")
    parser.add_argument("--role-budget", type=int, default=40_000)
    parser.add_argument("--max-steps", type=int, default=25)
    parser.add_argument("--max-rounds", type=int, default=2)
    parser.add_argument("--timeout", type=float, default=180.0)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    asyncio.run(run_once(args))


if __name__ == "__main__":
    main()
