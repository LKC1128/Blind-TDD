"""Spec-driven Blind-TDD workflow with physical worktree isolation."""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path
from typing import Any

from opencollab import workflow
from opencollab.tools import builtin_tools
from opencollab.workflows import WorkflowContext
from pytest_runner import PytestRun, run_pytest

MAX_ARBITRATION_ROUNDS = 2

ARBITER_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["action", "rationale", "impl_instructions", "test_instructions"],
    "properties": {
        "action": {"type": "string", "enum": ["FIX_IMPL", "FIX_TEST", "FIX_BOTH"]},
        "rationale": {"type": "string"},
        "impl_instructions": {"type": "string"},
        "test_instructions": {"type": "string"},
    },
    "additionalProperties": False,
}

SPEC_TESTER_BLIND_PROMPT = """You are the Blind Spec Tester working in an isolated workspace.
Read `SPEC.md` carefully and write a comprehensive pytest test suite in `test_spec.py`
that tests `solution.py` strictly against every requirement, edge case, and error condition in `SPEC.md`.

Rules:
- Import target symbols from `solution` (e.g. `from solution import ...`).
- Do NOT modify `solution.py` or `SPEC.md`.
- Keep tests deterministic, fast, concise (~120-220 lines using @pytest.mark.parametrize so they fit in a single write), and pure pytest (stdlib + pytest only).
- Check the generated imports and Python syntax before handing off `test_spec.py`.
- Keep your final reply brief (list the main edge cases covered).
"""

IMPLEMENTER_BLIND_PROMPT = """You are the Blind Implementer working in an isolated workspace.
Read `SPEC.md` and the starter stub in `solution.py`, then implement the full module in `solution.py`
using Python standard library only.

Rules:
- Satisfy every requirement, edge case, and exception rule in `SPEC.md`.
- Do NOT create or modify `test_spec.py` or `SPEC.md`.
- Check the Python syntax before handing off `solution.py`.
- Keep your final reply brief (summarize key design choices).
"""

ARBITER_PROMPT = """You are the Spec Arbiter. Both `solution.py` and `test_spec.py` were authored independently from `SPEC.md`,
and running `pytest -q test_spec.py` produced failures.

Pytest output:
```
{pytest_output}
```

Inspect `SPEC.md`, `solution.py`, and `test_spec.py` using `file_read`.
For each failure, determine strictly from `SPEC.md` whether:
- `solution.py` violates `SPEC.md` -> `FIX_IMPL`
- `test_spec.py` misinterprets `SPEC.md` -> `FIX_TEST`
- Both have bugs -> `FIX_BOTH`

Provide concrete, minimal, actionable instructions for the responsible role(s).
When submitting your structured output, use the exact required keys:
`action`, `rationale`, `impl_instructions`, `test_instructions` (use `""` for an unused instruction field).
Do NOT edit any files yourself.
"""

FIX_IMPL_PROMPT = """You are the Implementer. The Spec Arbiter reviewed test failures against `SPEC.md`.

Arbiter rationale:
{rationale}

Instructions for `solution.py`:
{instructions}

Pytest output:
```
{pytest_output}
```

Update `solution.py` to fix the issues without breaking other requirements in `SPEC.md`.
Do NOT modify `test_spec.py` or `SPEC.md`. Run `pytest -q test_spec.py` to check your fix.
"""

FIX_TEST_PROMPT = """You are the Spec Tester. The Spec Arbiter found that one or more tests in `test_spec.py`
disagree with `SPEC.md`.

Arbiter rationale:
{rationale}

Instructions for `test_spec.py`:
{instructions}

Pytest output:
```
{pytest_output}
```

Update ONLY the erroneous test(s) in `test_spec.py` so they strictly match `SPEC.md`.
Do NOT modify `solution.py` or `SPEC.md`.
"""


def _run_pytest(workspace: Path, timeout: float) -> PytestRun:
    with tempfile.TemporaryDirectory(prefix="oc_blind_tests_") as tmp:
        directory = Path(tmp)
        for filename in ("solution.py", "test_spec.py"):
            src = workspace / filename
            if not src.is_file() or src.is_symlink():
                return PytestRun(1, [], {}, f"Missing regular file: {filename}")
            shutil.copyfile(src, directory / filename)
        return run_pytest(directory, "test_spec.py", timeout=timeout)


@workflow(
    name="blind-tdd",
    description="Spec-driven Blind-TDD with parallel worktree isolation and arbiter convergence.",
    phases=("blind_parallel", "merge_and_test", "arbitrate_and_converge"),
)
async def blind_tdd(ctx: WorkflowContext, args: dict[str, Any]) -> dict[str, Any]:
    max_rounds = int(args.get("max_rounds", MAX_ARBITRATION_ROUNDS))
    role_budget = int(args.get("role_budget", 12_000))
    if not ctx.workspace_root:
        return {"status": "error", "error": "workspace_root is not set"}
    workspace = Path(ctx.workspace_root)
    solution = workspace / "solution.py"
    test_spec = workspace / "test_spec.py"
    starter = solution.read_bytes()

    # File tools are scoped to the candidate worktree. Local shell access is not.
    await ctx.phase("blind_parallel")
    impl_run, spec_run = await ctx.parallel(
        [
            lambda: ctx.candidate_agent(
                IMPLEMENTER_BLIND_PROMPT,
                label="implementer_blind",
                tools=builtin_tools("file_read", "file_write", "apply_patch"),
                budget=role_budget,
            ),
            lambda: ctx.candidate_agent(
                SPEC_TESTER_BLIND_PROMPT,
                label="spec_tester_blind",
                tools=builtin_tools("file_read", "file_write", "apply_patch"),
                budget=role_budget,
            ),
        ]
    )

    # Phase 2: Adopt both isolated artifacts into the shared workspace
    await ctx.phase("merge_and_test")
    if impl_run.effective_diff.strip():
        await ctx.adopt_candidate(impl_run, preserve_paths=("test_spec.py", "SPEC.md"))
    if spec_run.effective_diff.strip():
        await ctx.adopt_candidate(spec_run, preserve_paths=("solution.py", "SPEC.md"))

    has_solution = solution.is_file() and not solution.is_symlink() and solution.read_bytes() != starter
    has_tests = test_spec.is_file() and not test_spec.is_symlink()
    if not has_solution or not has_tests:
        return {
            "status": "incomplete",
            "has_solution": has_solution,
            "has_tests": has_tests,
            "tokens_spent": ctx.tokens_spent(),
        }

    result = _run_pytest(workspace, min(60, ctx.seconds_left()))
    initial_ok = result.all_passed
    await ctx.log(f"Initial merged pytest ok={initial_ok}")

    # Phase 3: Arbitrate & converge if needed
    await ctx.phase("arbitrate_and_converge")
    rounds: list[dict[str, Any]] = []
    current_ok = initial_ok

    for round_no in range(1, max_rounds + 1):
        if current_ok or result.returncode is None:
            break
        pytest_output = result.output[-4000:]
        verdict = await ctx.agent(
            ARBITER_PROMPT.format(pytest_output=pytest_output),
            schema=ARBITER_SCHEMA,
            label=f"arbiter_r{round_no}",
            tools=builtin_tools("file_read", "grep"),
            budget=role_budget,
        )
        if not isinstance(verdict, dict):
            rounds.append({"round": round_no, "action": "NO_VERDICT", "pytest_ok": False})
            break

        action = verdict["action"]
        rationale = verdict["rationale"]
        await ctx.log(f"Round {round_no} arbiter action={action}")

        if action in {"FIX_IMPL", "FIX_BOTH"}:
            await ctx.agent(
                FIX_IMPL_PROMPT.format(
                    rationale=rationale,
                    instructions=verdict["impl_instructions"],
                    pytest_output=pytest_output,
                ),
                label=f"implementer_r{round_no}",
                tools=builtin_tools("file_read", "file_write", "apply_patch", "bash", headless=False),
                budget=role_budget,
            )
        if action in {"FIX_TEST", "FIX_BOTH"}:
            await ctx.agent(
                FIX_TEST_PROMPT.format(
                    rationale=rationale,
                    instructions=verdict["test_instructions"],
                    pytest_output=pytest_output,
                ),
                label=f"spec_tester_r{round_no}",
                tools=builtin_tools("file_read", "file_write", "apply_patch", "bash", headless=False),
                budget=role_budget,
            )

        result = _run_pytest(workspace, min(60, ctx.seconds_left()))
        current_ok = result.all_passed
        rounds.append(
            {
                "round": round_no,
                "action": action,
                "rationale": rationale[:300],
                "pytest_ok": current_ok,
            }
        )

    status = "ok" if current_ok else "unconverged"
    if result.returncode is None:
        status = "test_timeout"
    return {
        "status": status,
        "blind_isolated": True,
        "initial_pytest_ok": initial_ok,
        "final_pytest_ok": current_ok,
        "rounds": rounds,
        "impl_diff_chars": len(impl_run.effective_diff),
        "spec_diff_chars": len(spec_run.effective_diff),
        "tokens_spent": ctx.tokens_spent(),
    }
