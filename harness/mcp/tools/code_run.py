"""execute: run one script of the code tool in a child process (code_worker.py) and answer each call it makes. The script
cannot reach a port: every call is a line to this parent, which answers it through `call` (the server's own path, with its
judge), in order. The child is killed at its time limit; its output is bounded; a refusal stops the script, even if it
swallows the refusal: no call is made after one. The child gets no environment but PATH."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

WORKER = Path(__file__).with_name("code_worker.py")
SECONDS = 20  # the time a script may run
LIMIT = 16000  # the characters a script may print
MAX_LINE = 4 * 1024 * 1024  # the longest line the child may write
STOPPED = "the script met a refusal and is stopped: no call is made after one"


class Denied(Exception):
    """A call the rules or the server refuse; the script gets it as hx.Refused, with this reason."""


class Failed(Exception):
    """A call that ran and answered an error; the script gets its message alone, as an exception it may catch."""


@dataclass
class Outcome:
    """How a script ended: status (done, error, timeout, refused), what it printed, its error, whether the output was
    cut at the limit, the calls it made by group, and the refusals it met as (group, function, why)."""
    status: str = "done"
    output: str = ""
    error: str = ""
    cut: bool = False
    calls: dict[str, int] = field(default_factory=dict)
    refused: list[tuple[str, str, str]] = field(default_factory=list)


def reply(message: dict[str, Any], out: Outcome, call: Callable[[str, str, dict[str, Any]], str]) -> dict[str, Any]:
    """The answer to one call of the script, and the record of it in out.

    Args:
        message: the child's line: {"call": [group, function], "args": {...}}.
        out: the outcome being built.
        call: the server's function for a call; it raises Denied for a refusal.

    Returns:
        {"ok": text}, {"refused": why} or {"error": line}.
    """
    group, name = message["call"]
    if out.refused:
        return {"refused": STOPPED}
    out.calls[group] = out.calls.get(group, 0) + 1
    try:
        return {"ok": str(call(group, name, message.get("args") or {}))}
    except Denied as e:
        out.refused.append((group, name, str(e)))
        return {"refused": str(e)}
    except Failed as e:
        return {"error": str(e)}
    except Exception as e:
        return {"error": f"{type(e).__name__}: {e}"}


def write(proc: subprocess.Popen, message: dict[str, Any]) -> None:
    """Send one line to the child."""
    proc.stdin.write(json.dumps(message) + "\n")
    proc.stdin.flush()


def execute(code: str, library: dict[str, list[str]], call: Callable[[str, str, dict[str, Any]], str],
            seconds: int = SECONDS, limit: int = LIMIT) -> Outcome:
    """Run a script and answer its calls until it ends.

    Args:
        code: the script.
        library: the groups it may import and the functions of each (what hx holds in the child).
        call: the server's function for one call (group, function, arguments) -> text; Denied refuses it.
        seconds: the time the script may run before it is killed.
        limit: the characters it may print.

    Returns:
        The Outcome.
    """
    out = Outcome()
    proc = subprocess.Popen([sys.executable, "-I", str(WORKER)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, text=True, encoding="utf-8",
                            env={"PATH": os.environ.get("PATH", "")})
    late = threading.Event()
    timer = threading.Timer(seconds, lambda: (late.set(), proc.kill()))
    timer.start()
    last: dict[str, Any] = {}
    try:
        write(proc, {"code": code, "library": library, "seconds": seconds, "limit": limit})
        while True:
            line = proc.stdout.readline(MAX_LINE)
            if not line:
                break
            message = json.loads(line)
            if "call" not in message:
                last = message
                break
            write(proc, reply(message, out, call))
    except (BrokenPipeError, ValueError, OSError):
        pass
    finally:
        timer.cancel()
        proc.kill()
        proc.wait()
    out.output, out.cut = str(last.get("done", last.get("output", ""))), bool(last.get("cut"))
    if late.is_set():
        out.status, out.error = "timeout", f"the script ran past {seconds} seconds"
    elif out.refused:
        out.status = "refused"
    elif "error" in last:
        out.status, out.error = "error", str(last["error"])
    elif "done" not in last:
        out.status, out.error = "error", "the script's process ended without an answer (a memory or time limit?)"
    return out
