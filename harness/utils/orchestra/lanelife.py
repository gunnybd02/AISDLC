"""The life of a lane, from its start to its end; its key, binding and routing are utils/orchestra/lanes.py.

- folder_for, make_folder, role, open_lane: orchestra.lane makes the lane's own clone, its ticket (the child role,
  with the lane's folder) and its crew entry, running from then on and counted against the plan's lanes at once;
- order: an order to a lane (fix, answer, stop) is taken in its ticket at once (it shares the parent's ledger) and
  sent with SendMessage, which wakes a lane that ended; a stop to a lane that ended sends nothing;
- end_plan, finish: the lane's card plan ends delivered at its merge, abandoned at the parent's close when it was
  forgotten, and the close removes each lane's clone."""
from __future__ import annotations

import json
import re
import shutil
import sqlite3
import time
from pathlib import Path
from typing import Any

from harness.utils.git.facts import top
from harness.utils.git.run import GitError, git
from harness.utils.orchestra import crew
from harness.utils.orchestra.brief import branch
from harness.utils.orchestra.card import HOME_SPEC, behaviour_id
from harness.utils.orchestra.lanes import agent_of, is_lane, key, opened
from harness.utils.plan import tickets
from harness.utils.shapes import Card, ChildRole, PlanStore

FOLDER = "lanes"  # beside the clones of the session: <work>/lanes/p<plan>-<name>
ORDER_WORDS = {"fix": "Your handback was sent back: {body} Fix it in your folder, verify, step_done, push and hand back "
                      "again.",
               "answer": "The orchestrator's answer to your question: {body} Go on with your card.",
               "stop": "Stop now: the orchestrator ended your lane. Change nothing more and end."}
FORGOTTEN = ("{name} forgotten: its card is not built. The close ends its card plan abandoned and removes its clone; a "
             "lane has no cloud session to archive.")  # review.forget's words for a lane


def folder_for(work: str, plan: int, name: str) -> Path:
    """The lane's own folder: <work>/lanes/p<plan>-<name>, where work is the session's working folder, or the folder
    beside the clone it stands in, so a lane's clone is never inside another clone.

    Args:
        work: the session's working folder.
        plan: the parent plan's number.
        name: the lane's name.

    Returns:
        The folder (it may not exist yet).
    """
    inside = top(work)
    base = Path(inside).parent if inside else Path(work)
    return base / FOLDER / f"p{plan}-{name}"


def make_folder(clone: str, folder: Path) -> str:
    """Make the lane's own clone: a local clone of the unit's clone, its origin set to that clone's own origin (in the
    cloud, the session's proxy that holds its login), so the lane's branch and pushes go where the clone's go; a folder
    that is a clone already is kept.

    Args:
        clone: the unit's clone in this session.
        folder: the lane's folder.

    Returns:
        "made" or "kept".

    Raises:
        GitError: git cannot read the clone's origin, clone, or set the origin.
    """
    if (folder / ".git").exists():
        return "kept"
    origin = str(git(clone, "remote", "get-url", "origin")).strip()
    folder.parent.mkdir(parents=True, exist_ok=True)
    git(str(folder.parent), "clone", "-q", "--local", clone, str(folder), timeout=600)
    git(str(folder), "remote", "set-url", "origin", origin)
    return "made"


def role(plan: int, draft: str, card: Card, parent: str, unit: dict[str, Any], pr: dict[str, Any],
         folder: str) -> ChildRole:
    """The child role a lane's ticket holds, as a child's brief would give it, with the lane's folder.

    Args:
        plan: the parent plan's number.
        draft: the parent plan's desk id.
        card: the lane's card.
        parent: the parent's session id.
        unit: the unit's spec (card.unit_spec).
        pr: the lane's draft pull request {repo, number, url}, {} for none.
        folder: the lane's own clone.

    Returns:
        The ChildRole: record holds the draft, watched (a lane needs no watch: its report comes back to the parent).
    """
    name = card["name"]
    spec = {**HOME_SPEC, **{k: v for k, v in unit.items() if k in HOME_SPEC}}
    return {"name": name, "plan": plan, "draft": draft, "parent": parent, "branch": branch(plan, name),
            "card": dict(card), "unit": spec, "start": "", "record": {**({"pr": dict(pr)} if pr else {}), "watched": True},
            "behaviours": [behaviour_id(plan, name, n) for n in range(1, len(card.get("ac", [])) + 1)],
            "lane": {"folder": folder}}


def open_lane(con: sqlite3.Connection, parent: str, lane_role: ChildRole, cap: int, model: str) -> str:
    """Start a lane: its crew entry running in the parent's ticket (counted against the lanes at once), and its own
    ticket holding its role. A lane that runs already keeps both; a lane opened again for its same plan keeps its
    ticket and its first agent. A key whose ticket holds another plan's role (a card name an earlier plan of the
    session used) gets a fresh ticket and an opening (lanes.opened), so the earlier agent no longer holds it.

    Args:
        con: the connection of the transaction.
        parent: the parent's session id.
        lane_role: the lane's role (role).
        cap: the lanes that may run at once.
        model: the model id of its card.

    Returns:
        The lane's key.

    Raises:
        ValueError: the reason it may not start (crew.room: not a card, started, too many running).
    """
    name, lane = lane_role["name"], key(parent, lane_role["name"])
    entry = (tickets.latest(con, parent) or {}).get("crew", {}).get(name) or {}
    if entry.get("sid") != lane or entry.get("state") in crew.ENDED:
        crew.start(con, parent, name, lane, cap, model)
        fresh = tickets.latest(con, parent)
        team = dict(fresh.get("crew") or {})
        team[name] = {**team[name], "lane": dict(lane_role["lane"])}
        tickets.save(con, {**fresh, "crew": team})
    child = (tickets.latest(con, lane) or {}).get("child") or {}
    if not child or child.get("draft") != lane_role.get("draft"):
        opened(con, parent, lane, str(lane_role.get("draft") or ""), int(time.time() * 1000))
        tickets.save(con, {**tickets.blank(lane), "child": lane_role})
    return lane


def order(port: PlanStore, parent: str, name: str, kind: str, body: str = "") -> str:
    """An order to a lane (fix, answer or stop): taken in its ticket at once (the lane shares the parent's ledger, so no
    signed message is needed and it waits for none), and the words to send it with SendMessage.

    Args:
        port: the ledger port.
        parent: the parent's session id.
        name: the lane's name.
        kind: fix, answer or stop.
        body: the reason or the answer.

    Returns:
        The sentence with the SendMessage call to make; for a stop to a lane that ended already (it handed back or
        asked, and took no order since, or its crew entry ended), the sentence that no message is sent.
    """
    from harness.utils.orchestra.orders import TAKEN, wait_of  # orders reaches this module from give: no load import
    lane = key(parent, name)
    entry = ((port.ticket(parent) or {}).get("crew") or {}).get(name) or {}
    ended = wait_of(port.ticket(lane)) in ("waiting", "stopped") or entry.get("state") in crew.ENDED

    def change(con: sqlite3.Connection, rec: Any) -> None:
        held = tickets.latest(con, lane) or tickets.blank(lane)
        last = int((held.get(TAKEN) or {}).get("round", 0))
        tickets.save(con, {**held, TAKEN: {"round": last + 1, "kind": kind, "at": int(time.time() * 1000)}})
    port.write(change)
    if kind == "stop" and ended:
        return (f"The stop of lane {name} is taken in its ticket. The lane ended already (it handed back or asked), so "
                "no message is sent: a SendMessage would only wake it again.")
    words = ORDER_WORDS[kind].format(body=" ".join(str(body or "").split()))
    agent = agent_of(port, lane)
    call = json.dumps({"to": agent or "<the lane's agent id>", "message": words}, ensure_ascii=False)
    stop = " If its task still runs, end it with TaskStop." if kind == "stop" else ""
    return (f"The order to lane {name} ({kind}) is taken in its ticket. Send it the words with SendMessage: {call}."
            f"{stop}")


def end_plan(port: PlanStore, lane: str, reason: str) -> bool:
    """End a lane's card plan: delivered at its merge, abandoned when the parent's plan closes without it.

    Args:
        port: the ledger port.
        lane: the lane's key (any other session id ends nothing).
        reason: delivered or abandoned.

    Returns:
        True when an open card plan was ended.
    """
    held = port.ticket(lane) if is_lane(lane) else None
    if not held or not tickets.approved_plan(held):
        return False
    port.close_plan(lane, held, reason, [f"the lane's card plan ends {reason} with the parent's "
                                         f"{'accept' if reason == 'delivered' else 'close'}"])
    return True


def finish(port: PlanStore, ticket: Any) -> list[str]:
    """At the close of a plan in mode own: each lane's card plan still open ends abandoned (it was forgotten), and each
    lane's own clone is removed (its work is merged or forgotten, and its branch is on origin).

    Args:
        port: the ledger port.
        ticket: the parent's ticket.

    Returns:
        One line per lane ended or folder removed.
    """
    out = []
    for name, entry in ((ticket or {}).get("crew") or {}).items():
        if not is_lane(str(entry.get("sid") or "")):
            continue
        if end_plan(port, entry["sid"], "abandoned"):
            out.append(f"The card plan of lane {name} ends abandoned.")
        folder = str((entry.get("lane") or {}).get("folder") or "")
        if folder and Path(folder, ".git").exists() and Path(folder).parent.name == FOLDER:
            shutil.rmtree(folder, ignore_errors=True)
            out.append(f"The clone of lane {name} ({folder}) is removed.")
    return out + sweep(port, ticket)


def open_numbers(port: PlanStore) -> set[int]:
    """The numbers of the plans in force in any session.

    Args:
        port: the ledger port.

    Returns:
        Each open plan's number (tickets.number).
    """
    rows = port.rows("SELECT body FROM pl_tickets t WHERE seq = (SELECT MAX(seq) FROM pl_tickets WHERE sid = t.sid)")
    bodies = [json.loads(r["body"]) for r in rows]
    return {tickets.number(b) for b in bodies if tickets.approved_plan(b)}


def unsafe(folder: Path) -> str:
    """Why a lane clone may not be removed: a change, an unpushed commit or no upstream.

    Args:
        folder: the clone.

    Returns:
        The reason, or "" when it is clean and pushed.
    """
    try:
        if str(git(folder, "status", "--porcelain")).strip():
            return "it has a change"
        try:
            git(folder, "rev-parse", "--abbrev-ref", "@{upstream}")
        except GitError:
            return "its branch has no upstream"
        if int(str(git(folder, "rev-list", "--count", "@{upstream}..HEAD")).strip() or 0):
            return "it has a commit not pushed"
    except (GitError, ValueError) as e:
        return f"git cannot tell: {e}"
    return ""


def sweep(port: PlanStore, ticket: Any) -> list[str]:
    """Remove the lane folders left by older closed plans: a folder p<plan>-<name> in the lanes folder of this plan's lanes
    whose plan is not open and not this one, when clean and pushed. A folder with a change, an unpushed commit or no
    upstream is kept and named with why; a folder of an open plan, or not named p<plan>-<name>, is untouched.

    Args:
        port: the ledger port.
        ticket: the parent's ticket (its lanes' folders say where the lanes folder is).

    Returns:
        One line per folder removed or kept with its reason.
    """
    roots = {Path(str((e.get("lane") or {}).get("folder"))).parent
             for e in ((ticket or {}).get("crew") or {}).values() if (e.get("lane") or {}).get("folder")}
    roots = {r for r in roots if r.name == FOLDER and r.is_dir()}
    if not roots:
        return []
    skip = open_numbers(port) | {tickets.number(ticket)}
    closed = {int(r["plan_no"]) for r in port.rows("SELECT DISTINCT plan_no FROM pl_plan_closures")}
    out = []
    for root in sorted(roots):
        for child in sorted(root.iterdir()):
            found = re.fullmatch(r"p(\d+)-.+", child.name)
            if (not found or int(found.group(1)) in skip or int(found.group(1)) not in closed
                    or not (child / ".git").exists()):
                continue
            why = unsafe(child)
            if not why:
                shutil.rmtree(child, ignore_errors=True)
                why = "it could not be removed" if child.exists() else ""
            if why:
                out.append(f"The clone {child} of an older plan is kept: {why}.")
            else:
                out.append(f"The clone {child} of an older closed plan is removed.")
    return out
