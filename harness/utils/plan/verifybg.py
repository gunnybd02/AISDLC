"""verifybg: a verify through the MCP door that never holds the server. The run is the CLI's verify door for the
session whose plan it is, started as a process of its own: it keeps the same receipt in the ledger, which step_done
reads. The call waits WAIT seconds, so a short suite still answers at once; a longer one answers that it runs, and the
next call answers running, or the result once the run has ended and its receipt holds the files as they are now. A
file changed since the start stops the run and starts a new one; a run that ended with no receipt starts again, its
log's last lines said."""
from __future__ import annotations

import json
import os
import re
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Callable, Optional

from harness.utils.plan.verify import MAX_TIMEOUT, blobs
from harness.utils.shapes import ApprovedPlan, PlanStore

WAIT = 15  # seconds a call waits for its run: a few calls in a row stay inside the MCP door's 60 seconds
POLL = 0.5
MAX_FAILS = 10  # the FAIL:/ERROR: lines a red answer names
FAIL_LINE = re.compile(r"^(FAIL|ERROR): ")
ERROR_LINE = re.compile(r"^[\w.]*(Error|Exception)\b")
CLI = Path(__file__).resolve().parents[2] / "entry" / "cli.py"  # the CLI of this code (a release, or the work tree)
RUNS: dict[str, subprocess.Popen] = {}  # the runs this process started, by plan id: polled, so none is left a zombie
State = dict[str, Any]  # {pid, started, files, log, sid}


def home_of(port: PlanStore) -> Path:
    """The home (.claude folder) of a ledger port: its ledger is <home>/state/harness.db."""
    return Path(getattr(port, "path")).parent.parent


def state_file(port: PlanStore, plan_id: str) -> Path:
    """Where the run of a plan is remembered, in the home's state folder."""
    return home_of(port) / "state" / "verify-runs" / f"{plan_id}.json"


def state_of(port: PlanStore, plan_id: str) -> Optional[State]:
    """The last run started for a plan; None when none was, or its file cannot be read."""
    try:
        data = json.loads(state_file(port, plan_id).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def start(port: PlanStore, plan_id: str, sid: str, full: bool, files: dict[str, Optional[str]],
          words: Optional[list[str]] = None) -> State:
    """Start the CLI's verify for the session's plan as a process of its own, its output in a log beside its state.

    Args:
        port: the ledger port (its home is the CLI's).
        plan_id: the plan verified.
        sid: the session whose plan in force it is.
        full: run every test module.
        files: the plan's files as they are now (verify.blobs).
        words: a test command given to the door ([] or None: the plan's own).

    Returns:
        The run's state, also written to its state file.
    """
    file = state_file(port, plan_id)
    file.parent.mkdir(parents=True, exist_ok=True)
    log = file.with_suffix(".log")
    argv = [sys.executable, str(CLI), "verify", "--session", sid, "--timeout", str(MAX_TIMEOUT)]
    argv += (["--full"] if full else []) + (["--", *words] if words else [])
    with log.open("w", encoding="utf-8") as out:
        proc = subprocess.Popen(argv, stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                env={**os.environ, "HARNESS_HOME": str(home_of(port))}, start_new_session=True)
    RUNS[plan_id] = proc
    state = {"pid": proc.pid, "started": time.time(), "files": files, "log": str(log), "sid": sid}
    file.write_text(json.dumps(state), encoding="utf-8")
    return state


def alive(plan_id: str, state: State) -> bool:
    """Whether the run is still going: polled when this process started it, else asked of the system by its pid."""
    proc = RUNS.get(plan_id)
    if proc is not None and proc.pid == state.get("pid"):
        return proc.poll() is None
    try:
        os.kill(int(state.get("pid") or 0), 0)
    except (OSError, ValueError):
        return False
    return bool(state.get("pid"))


def stop(plan_id: str, state: State) -> None:
    """End a run whose files changed under it (it could only end red): its whole process group, the CLI and the
    tests it runs, where the system has groups; else the CLI alone."""
    proc, pid = RUNS.pop(plan_id, None), int(state.get("pid") or 0)
    killpg = getattr(os, "killpg", None)
    try:
        if killpg and pid:
            killpg(pid, signal.SIGTERM)
        elif proc is not None:
            proc.terminate()
        if proc is not None and proc.pid == pid:
            proc.wait(timeout=10)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        pass


def tail(state: State, lines: int = 5) -> list[str]:
    """The last lines of a run's log."""
    try:
        return Path(state["log"]).read_text(encoding="utf-8", errors="replace").strip().splitlines()[-lines:]
    except (OSError, KeyError):
        return []


def result(port: PlanStore, plan: ApprovedPlan, files: dict[str, Optional[str]]) -> Optional[bool]:
    """The plan's newest receipt when it holds these files: True green, False red; None for no such receipt."""
    receipt = port.receipt(plan)
    return bool(receipt["ok"]) if receipt and receipt.get("files") == files else None


def failing(state: State) -> list[str]:
    """The FAIL: and ERROR: lines of a run's log (at most MAX_FAILS), each with the first error line after it."""
    try:
        lines = Path(state["log"]).read_text(encoding="utf-8", errors="replace").splitlines()
    except (OSError, KeyError):
        return []
    found: list[str] = []
    count = 0
    for i, line in enumerate(lines):
        if not FAIL_LINE.match(line):
            continue
        if count >= MAX_FAILS:
            break
        count += 1
        found.append(line.strip())
        for after in lines[i + 1:]:
            if FAIL_LINE.match(after):
                break
            if ERROR_LINE.match(after):
                found.append("    " + after.strip())
                break
    return found


def said(ok: bool, plan_id: str, state: State) -> str:
    """The answer of a run that ended with its receipt, in the words of the waiting door: red names the failing
    tests (FAIL:/ERROR: lines with their first error line), then the log's last lines."""
    return f"verify passed for plan {plan_id}." if ok else "\n".join([f"verify failed for plan {plan_id}.",
                                                                       *failing(state), *tail(state)])


def answer(port: PlanStore, plan_id: str, sid: str, full: bool = False, words: Optional[list[str]] = None,
           wait: Optional[float] = None, starter: Optional[Callable[..., State]] = None,
           files_of: Optional[Callable[[ApprovedPlan], dict[str, Optional[str]]]] = None) -> str:
    """The MCP door's verify: the result of the run on the files as they are, or that it runs, or that it started.

    Args:
        port: the ledger port.
        plan_id: the desk id of the plan verified.
        sid: the session calling, used when the plan's revision names no session; the plan must be the plan in
            force of the session that owns it.
        full: run every test module.
        words: a test command given to the door ([] or None: the plan's own).
        wait: the seconds this call waits for a run (None: WAIT).
        starter: what starts a run (None: start).
        files_of: the plan's files as they are (None: verify.blobs).

    Returns:
        "verify passed/failed for plan <id>." with the log's last lines when red, or that the run goes on and when to
        call again.

    Raises:
        ValueError: no approved plan has that id, or it is not the plan in force of its session.
    """
    plan = port.approved_plan(plan_id)
    if plan is None:
        raise ValueError(f"no approved plan {plan_id} waits for delivery")
    sid = str((port.revision(plan_id) or {}).get("sid") or sid)  # the CLI verifies the plan in force of its owner
    mine = port.approved(sid) if sid else None
    if mine is None or mine.get("id") != plan.get("id"):
        raise ValueError(f"plan {plan_id} is not the plan in force of its session: verify the plan in force")
    plan, starter = {**plan, "grants": port.grants(plan)}, starter or start
    files, note = (files_of or blobs)(plan), ""
    state = state_of(port, plan_id)
    going = bool(state) and alive(plan_id, state)
    if going and state["files"] != files:
        stop(plan_id, state)
        going, note = False, "A file changed since the last run started: it was stopped and a new one started. "
    if not going:
        done = result(port, plan, files)
        if done is not None and state and state.get("files") == files:
            return said(done, plan_id, state)  # the last run ended on these very files
        if state and state.get("files") == files:  # it ended on these files with no receipt
            note = f"The last run ended with no receipt ({' / '.join(tail(state, 2)) or 'no output'}): started again. "
        state = starter(port, plan_id, sid, full, files, words)
    end = time.monotonic() + (WAIT if wait is None else wait)
    while time.monotonic() < end and alive(plan_id, state):
        time.sleep(POLL)
    if not alive(plan_id, state):
        done = result(port, plan, files)
        if done is not None:
            return said(done, plan_id, state)
        return (f"{note}verify ended with no receipt for plan {plan_id}: {' / '.join(tail(state, 3)) or 'no output'}. "
                f'Call run("verify", "run", {{"plan": "{plan_id}"}}) again to start it anew.')
    return (f"{note}verify runs for plan {plan_id} in its own process ({int(time.time() - state['started'])} s so "
            f'far): call run("verify", "run", {{"plan": "{plan_id}"}}) again in about a minute; it answers passed '
            "or failed once the run has ended. Change no file meanwhile: a change starts the run again.")
