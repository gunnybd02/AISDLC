"""The lane brief: the prompt of the Agent call that starts a lane, a subagent of the parent session that works
one card of a plan in mode orchestra own (utils/orchestra/lanes.py). It is the lane's whole guide: its card, folder,
branch and AC ids, the loop through the harness's code tool, and what it never does. The hook knows the Agent call of a
lane by the brief's first words (HEAD)."""
from __future__ import annotations

import json
import re
from typing import Any, Optional

from harness.utils.shapes import Card

HEAD = 'You are lane "{name}" of plan {plan}'
FIRST = re.compile(r'^You are lane "(?P<name>[a-z0-9][a-z0-9-]{0,39})" of plan (?P<plan>\d+)')


def brief(plan: int, card: Card, folder: str, branch: str, behaviours: list[str], repo: str = "",
          features: list[str] | None = None) -> str:
    """The brief of one lane.

    Args:
        plan: the parent plan's number.
        card: the lane's card.
        folder: the lane's own clone, where it works.
        branch: its branch (orch/p<plan>/<name>).
        behaviours: the behaviour id of each AC, in order.
        repo: the repository its folder is a clone of, for the words.
        features: the lines of the features the card names, both layers (utils/context/layers.brief_lines, which the
            lane action gives: orchestra imports no context); None or [] for none (no such part).

    Returns:
        The prompt.
    """
    name = card["name"]
    acs = [f"- AC{n} ({bid}): {a}" for n, (bid, a) in enumerate(zip(behaviours, card.get("ac", [])), 1)]
    tests = ", ".join(card.get("tests") or []) or "none named: write your own"
    return "\n".join([
        HEAD.format(name=name, plan=plan) + " (orchestra own): a subagent of this session that works one card. Nobody "
        "answers you: you work only through the harness's one MCP tool, mcp__harness__code, and the harness knows your "
        "calls once you take your card.",
        "",
        f"Goal: {card.get('goal', '')}",
        "Acceptance criteria (each needs a test you write and register):", *acs,
        f"Files you change: {', '.join(card.get('change') or [])}. Tests: {tests}; any test file of the unit is yours.",
        f"Your folder: {folder}" + (f" (a clone of {repo})" if repo else "") + f", on branch {branch}. Work only "
        "there; give every file by its full path in that folder.",
        *(["", *features] if features else []),
        "",
        'How to call: a step written run("block", "action", {args}) is this script for mcp__harness__code: '
        "from hx import <block>_<read or write>; print(<group>.<action>(**args)), with that group in groups (an action "
        "that changes something is in <block>_write, the others in <block>_read; code(block=\"<block>\") lists them).",
        "",
        "Steps:",
        f'1. mcp__harness__code with groups ["orchestra_write"] and this script: from hx import orchestra_write; '
        f"print(orchestra_write.take(lane={json.dumps(name)})). Your card plan opens in your folder. Its answer names "
        "your card plan's id.",
        "2. Write the tests of each AC, then the code.",
        '3. Register each AC\'s test: run("plan", "test_add", {"file": "<path from your folder>", "behavior": '
        '"<the AC\'s id>", "what": "AC<n>: <what it proves>"}).',
        '4. run("verify", "run", {"plan": "<your card plan\'s id>"}) until it is green: it is the only way you run '
        "tests, and it leaves no bytecode behind. A long suite runs in a process of its own: when the answer says it "
        "runs, call it again about a minute later, changing no file meanwhile, until it says passed or failed.",
        '5. run("plan", "step_done", {"message": "<one line: what changed>"}), then run("orchestra", "push", {}).',
        '6. Last: run("orchestra", "handback", {"changed": [...], "checked": [...], "notChecked": [...], '
        '"risks": [...], "testsChanged": []}). Then end with one line: handed back.',
        'A question outside your card: run("orchestra", "question", {"question": "..."}), then end. The orchestrator '
        "answers with a message, and you go on from it.",
        'A file you made outside your card (a refusal names it, such as a .pyc): run("plan", "undo", {"files": '
        '["<its path>"]}) deletes it.',
        "",
        "Never: AskUserQuestion; the harness's CLI in the shell (python3 .../anchor.py cli ...); running tests by hand "
        "(python3 -m unittest, pytest, a test file run as a script); git merge, pull, rebase or a push of any other "
        "branch; a file outside your folder; a commit by hand (step_done commits).",
    ])


def parse(text: Any) -> Optional[dict[str, Any]]:
    """The lane a prompt starts, when it is a lane's brief.

    Args:
        text: a prompt.

    Returns:
        {name, plan}; None for any other prompt.
    """
    m = FIRST.match(str(text or "").lstrip())
    return {"name": m.group("name"), "plan": int(m.group("plan"))} if m else None
