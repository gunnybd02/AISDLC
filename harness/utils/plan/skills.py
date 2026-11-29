"""Skills: the one table of the skills each kind of work needs (docs repos-design.md part 2), and the refusal when a
session has not loaded them in its current epoch (a compaction or a clear starts a new one, so they are read again).

- every plan needs `work`; a plan in the harness's own repository also `harness-dev`; a plan with children also
  `orchestrate`;
- only plan_present and a child's take read the table; no other action or tool is refused by it;
- a load counts from any route the ledger keeps (the guide tool, the shell's guide, the Skill tool, a Read of its
  SKILL.md): ledger/activity.loaded."""
from __future__ import annotations

from typing import Any

from harness.utils.ledger import activity
from harness.utils.shapes import PlanStore

TABLE: dict[str, tuple[str, ...]] = {
    "plan": ("work",),  # every plan
    "harness": ("harness-dev",),  # a plan, or a card, that works in the harness's own repository
    "children": ("orchestrate",),  # a plan with children
}


def needed(harness: bool = False, children: bool = False) -> list[str]:
    """The skills a piece of work needs, from the table: every work's, the harness's when the work is in the harness's
    own repository, the orchestrator's when the plan has children (a child's take passes children=False).

    Args:
        harness: whether the work is in the harness's own repository.
        children: whether the plan has children to orchestrate.

    Returns:
        The skill names, in the table's order, each once.
    """
    on = {"plan": True, "harness": harness, "children": children}
    return list(dict.fromkeys(s for k, v in TABLE.items() if on[k] for s in v))


def loaded(port: PlanStore, sid: str) -> set[str]:
    """The skills the session loaded in its current epoch.

    Args:
        port: the ledger port.
        sid: the session id.

    Returns:
        The skill names; an empty set when the session has no ledger yet.
    """
    return port.read(lambda con: activity.loaded(con, sid)) or set()


def guide_call(name: str) -> str:
    """The call that loads a skill.

    Args:
        name: the skill.

    Returns:
        The guide call as text.
    """
    return f'guide("{name}", "skills")'


def refusal(port: PlanStore, sid: str, skills: list[str], what: str) -> str:
    """Why work may not start: the skills of the table that the session has not loaded in this epoch.

    Args:
        port: the ledger port.
        sid: the session id.
        skills: the skills the work needs (needed()).
        what: what the session is about to do, for the message ("present a plan", "take its card").

    Returns:
        The refusal naming each guide call; "" when every skill is loaded.
    """
    seen: Any = loaded(port, sid)
    missing = [s for s in skills if s not in seen]
    if not missing:
        return ""
    calls = ", ".join(guide_call(s) for s in missing)
    return (f"read the skills of this work before you {what}: call {calls} (a skill read in an earlier context no "
            "longer counts: a compaction starts a new epoch), then call this again")
