"""Offline reproducer. Run with the Python interpreter of an editable OpenCollab checkout."""
import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

import difflib
import subprocess
from opencollab.application.scheduler import Scheduler
from opencollab.domain.scheduler import SessionControlBlock
from opencollab.domain.session import SessionPhase, SessionState


async def reproduce(source: Path):
    solution = source / "solution.py"
    solution.write_text("answer = None\n")
    child = source / "child"
    child.mkdir()
    candidate = child / "solution.py"

    async def get_diff():
        return "".join(difflib.unified_diff(
            solution.read_text().splitlines(True), candidate.read_text().splitlines(True),
            "a/solution.py", "b/solution.py",
        ))

    async def adopt(patch):
        subprocess.run(["git", "apply", "-"], input=patch, text=True, cwd=source, check=True)

    pool = SimpleNamespace(adopt=adopt)
    scheduler = Scheduler(session_factory=object(), worktree_pool=pool, event_sink=object())
    env = SimpleNamespace(workspace=child, get_diff=get_diff)
    scheduler._sessions[1] = SimpleNamespace(env=env)
    scheduler._turn_started_at[0] = 1.0
    for aid, parent, name, tool in [(0, None, "arbiter", "adopt_agent"), (1, 0, "implementer", "file_write")]:
        agent = SimpleNamespace(name=name, tools=[SimpleNamespace(name=tool)])
        state = SessionState(messages=[])
        state.set_phase(SessionPhase.DONE if aid else SessionPhase.EXECUTING_TOOLS)
        scheduler.table.add(SessionControlBlock(aid, parent, agent, state))
    candidate.write_text("answer = 42\n")
    assert solution.read_text() == "answer = None\n"
    await scheduler._append_worktree_diff(env, "done", aid=1, role="implementer")
    print("implementer phase=done tool=file_write captured=", 1 in scheduler._completed_coder_diffs)
    print(await scheduler.adopt_agent(0, 1))
    assert solution.read_text() == "answer = 42\n"
    print("PASS: delivery workspace solution.py contains answer = 42")


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        asyncio.run(reproduce(Path(tmp)))
