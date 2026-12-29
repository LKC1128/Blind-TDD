"""Run pytest with repository-owned configuration and structured case results."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path


@dataclass
class PytestRun:
    returncode: int | None
    collected: list[str]
    outcomes: dict[str, str]
    output: str

    @property
    def all_passed(self) -> bool:
        return (
            self.returncode == 0
            and len(self.collected) == len(self.outcomes) > 0
            and all(self.outcomes.get(case) == "passed" for case in self.collected)
        )


def run_pytest(
    directory: Path, test_file: str, *, timeout: float = 60, collect_only: bool = False,
) -> PytestRun:
    """Run the named test module in a fresh directory staged by the caller."""
    config = directory / "pytest.ini"
    config.write_text("[pytest]\n", encoding="utf-8")
    report_path = directory / "pytest-results.json"
    report_path.unlink(missing_ok=True)
    command = [
        sys.executable, "-I", "-B", str(Path(__file__).resolve()), str(report_path),
        "-c", str(config), "--noconftest", "-p", "no:cacheprovider", "--tb=short",
    ]
    command += ["--collect-only", "-q"] if collect_only else ["-v"]
    command.append(test_file)

    try:
        proc = subprocess.run(
            command,
            cwd=directory,
            env={"PATH": os.defpath, "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1"},
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:
        stdout = (exc.stdout or b"").decode("utf-8", errors="replace")
        stderr = (exc.stderr or b"").decode("utf-8", errors="replace")
        return PytestRun(None, [], {}, f"{stdout}\n{stderr}\nPytest timed out after {timeout:g}s.\n")

    output = proc.stdout + "\n" + proc.stderr
    try:
        report = json.loads(report_path.read_text(encoding="utf-8"))
        return PytestRun(proc.returncode, report["collected"], report["outcomes"], output)
    except (OSError, ValueError, KeyError, TypeError):
        return PytestRun(proc.returncode, [], {}, output + "\nPytest could not produce a case report.\n")


def _run_child() -> None:
    import pytest

    class CaseReport:
        def __init__(self) -> None:
            self.collected: list[str] = []
            self.outcomes: dict[str, str] = {}

        def pytest_collection_finish(self, session: pytest.Session) -> None:
            self.collected = [item.nodeid for item in session.items]

        def pytest_runtest_logreport(self, report: pytest.TestReport) -> None:
            if report.failed and report.when != "call":
                self.outcomes[report.nodeid] = "error"
            elif report.skipped or hasattr(report, "wasxfail"):
                if self.outcomes.get(report.nodeid) not in {"failed", "error"}:
                    self.outcomes[report.nodeid] = "skipped"
            elif report.when == "call":
                self.outcomes[report.nodeid] = report.outcome

    report_path = Path(sys.argv[1])
    sys.path.insert(0, os.getcwd())
    report = CaseReport()
    returncode = pytest.main(sys.argv[2:], plugins=[report])
    report_path.write_text(json.dumps(vars(report)), encoding="utf-8")
    raise SystemExit(returncode)


if __name__ == "__main__":
    _run_child()
