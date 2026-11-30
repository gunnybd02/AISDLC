"""Mode (plan 195): how the cards of a plan run, which the plan names in its item orchestra and form 1 shows.

- session: each card is a child session (create_session), the orchestra as it was before plan 195; the default of a
  plan with children that names no orchestra;
- own: each card is a subagent lane inside this session (utils/orchestra/lanes.py), started with orchestra.lane; the
  plan says how many lanes run at once (atOnce, 1 to 5: the user's choice per plan, by the speed and the workload the
  task needs), and each card names its lane's model."""
from __future__ import annotations

from typing import Any, Collection, Optional

SESSION, OWN = "session", "own"
MOST = 5  # lanes share one container: its disk, its processors and the parent's context
KEYS = ("mode", "atOnce")


def problems(value: Any, units: Collection[str] = ()) -> list[str]:
    """The problems of a plan's item orchestra.

    Args:
        value: the item as given.
        units: the declared units (not read).

    Returns:
        One problem per fault; [] for a good item.
    """
    if not isinstance(value, dict):
        return ["orchestra is {mode: session or own, atOnce: 1 to 5}"]
    out = [f"orchestra names no {k}: only mode and atOnce" for k in value if k not in KEYS]
    if value.get("mode") not in (SESSION, OWN):
        out.append("orchestra.mode is session (child sessions) or own (subagent lanes in this session)")
    at = value.get("atOnce")
    if at is not None and (isinstance(at, bool) or not isinstance(at, int) or not 1 <= at <= MOST):
        out.append(f"orchestra.atOnce is the lanes that run at once, 1 to {MOST}")
    return out


def of(items: Optional[dict[str, Any]]) -> str:
    """The mode of a plan.

    Args:
        items: the plan's items, or None.

    Returns:
        own or session (the default).
    """
    value = (items or {}).get("orchestra")
    return OWN if isinstance(value, dict) and value.get("mode") == OWN else SESSION


def at_once(items: Optional[dict[str, Any]], default: int) -> int:
    """How many lanes of a plan in mode own may run at once.

    Args:
        items: the plan's items, or None.
        default: the orchestra's limit when the plan names none (limits.children).

    Returns:
        The plan's atOnce, else the default.
    """
    value = (items or {}).get("orchestra")
    at = value.get("atOnce") if isinstance(value, dict) else None
    return at if isinstance(at, int) and not isinstance(at, bool) and 1 <= at <= MOST else default


def form_line(items: dict[str, Any]) -> list[str]:
    """The form's line of the item orchestra, when the plan names it.

    Args:
        items: the plan's items.

    Returns:
        ["Orchestra: own, N lanes at once (subagents in this session)"] or ["Orchestra: session (child sessions)"];
        [] when the plan names no orchestra.
    """
    value = items.get("orchestra")
    if not isinstance(value, dict):
        return []
    if of(items) == OWN:
        at = value.get("atOnce")
        many = f", {at} lane{'s' if at != 1 else ''} at once" if isinstance(at, int) else ""
        return [f"Orchestra: own{many} (subagent lanes in this session)"]
    return ["Orchestra: session (child sessions)"]


def refusal(items: Optional[dict[str, Any]], door: str) -> str:
    """Why a door of the other mode is refused for a plan.

    Args:
        items: the plan's items.
        door: spawn (a child session's door) or lane (a lane's door).

    Returns:
        The refusal; "" when the door fits the plan's mode.
    """
    plan = (items or {}).get("id", "")
    if door == "spawn" and of(items) == OWN:
        return (f"plan {plan} runs its cards as subagent lanes (orchestra own): start each with "
                "run('orchestra', 'lane', {name}), not spawn")
    if door == "lane" and of(items) != OWN:
        return (f"plan {plan} runs its cards as child sessions (orchestra session): start each with "
                "run('orchestra', 'spawn', {name}); a lane needs a plan with orchestra {mode: own}")
    return ""
