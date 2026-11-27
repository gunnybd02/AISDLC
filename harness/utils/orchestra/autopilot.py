"""Autopilot: what the doorbell does by itself after it read the children's drafts (utils/orchestra/doorbell.py). The
user approved the plan with its children, and accept already merges a green child with no form; so every mechanical
step is the harness's, not the model's:

- a child that handed back, CI green or none: check it; green is accepted (merged), and the answer gives the stop
  order to send; not green is sent back with the check's own lines as the reason;
- a child that handed back with CI red: sent back, naming the failed checks;
- a question, CI running, no handback: nothing here (the doorbell's own line says to answer or wait).

This module only decides (steps, green, why_of); the doorbell action (mcp/actions/orchestra_parent.py) runs check,
accept and reject, since harness code that posts and merges lives there."""
from __future__ import annotations

import os
import re
from pathlib import Path

CHECK, CI_RED = "check", "ci-red"  # the steps the autopilot takes by itself


def anchor_path() -> str:
    """The real path of anchor.py that runs this harness: the home is HARNESS_HOME, else the .claude folder beside the
    code (as entry/cli.py resolves it); anchor.py sits beside that home's folder.

    Returns:
        The path, in posix form.
    """
    code = Path(__file__).resolve().parents[3]  # the code folder that holds harness/
    beside = code / ".claude"
    home = Path(os.environ.get("HARNESS_HOME") or (beside if beside.is_dir() else code))
    return (home.resolve().parent / "anchor.py").as_posix()


SHELL_CALL = f"python3 \"{anchor_path()}\" cli tool run orchestra doorbell '{{\"shell\": true}}'"  # the one owner of it:
# the doorbell's line, its check-ins and the started answer all name this command (built from the real anchor path)
LINE = re.compile(r"^(?P<name>[a-z0-9][a-z0-9-]*) \(draft #\d+\): (?P<step>.*)$")
RED_CI = re.compile(r"^CI is RED on \w+: (?P<failed>.*)\. Send it back")
MOST = 800  # characters of a reason the child is sent back with


def steps(rung: str) -> list[tuple[str, str]]:
    """The children the autopilot acts on, from the doorbell's answer (doorbell.ring: one line per child).

    Args:
        rung: the doorbell's answer.

    Returns:
        [(name, CHECK or CI_RED)], in the order of the answer; a child to answer or to wait for is not in it.
    """
    out = []
    for line in rung.splitlines():
        found = LINE.match(line)
        if not found:
            continue
        name, step = found["name"], found["step"]
        if f"run('orchestra', 'check', {{name: '{name}'}})" in step:
            out.append((name, CHECK))
        elif RED_CI.match(step):
            out.append((name, CI_RED))
    return out


def through_shell() -> str:
    """The line of the MCP door: the autopilot checks and accepts from the shell, not through MCP (a check runs the
    child's tests, past the MCP limit), with the call that runs it.

    Returns:
        One sentence with SHELL_CALL.
    """
    return ("The autopilot's checks and accepts run from the shell, not through MCP (a check runs the child's tests, "
            f"past the MCP limit): run `{SHELL_CALL}`.")


def failed_of(rung: str, name: str) -> str:
    """The failed checks the doorbell named for a child whose CI is red.

    Args:
        rung: the doorbell's answer.
        name: the child.

    Returns:
        The failed checks as the doorbell wrote them; "" when its line names none.
    """
    for line in rung.splitlines():
        found = LINE.match(line)
        red = RED_CI.match(found["step"]) if found and found["name"] == name else None
        if red:
            return red["failed"]
    return ""


def green(checked: str, name: str) -> bool:
    """Whether a check's answer (review.check) is green.

    Args:
        checked: the check's answer.
        name: the child.

    Returns:
        True when its first line says green.
    """
    return checked.startswith(f"Check of {name}: Green")


def why_of(checked: str) -> str:
    """The reason a child is sent back with after a check that is not green: the check's own lines (what is missing,
    red, changed or uncommitted), cut to MOST characters.

    Args:
        checked: the check's answer.

    Returns:
        One line for the child.
    """
    lines = [" ".join(line.split()) for line in checked.splitlines()[1:] if line.strip()]
    text = "The parent's check of your handback is not green: " + "; ".join(lines)
    return text if len(text) <= MOST else text[:MOST - 3] + "..."


def gate_stop(name: str) -> str:
    """What the autopilot says for a green child whose card touches a gate: it accepts nothing.

    Args:
        name: the child.

    Returns:
        One sentence for the parent.
    """
    return (f"{name} touches a gate: read its code, then run('orchestra', 'accept', {{name: '{name}'}}). "
            "The autopilot does not accept it.")


def why_red(failed: str) -> str:
    """The reason a child is sent back with when the project's CI is red on its handback.

    Args:
        failed: the failed checks (failed_of).

    Returns:
        One line for the child.
    """
    return (f"The project's CI is red on your handback commit: {failed or 'see the checks of your pull request'}. "
            "Fix it, then hand back again.")[:MOST]
