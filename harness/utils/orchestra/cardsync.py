"""Cardsync: a card change the user approves (a revision of the delegated plan) reaches a child that started.

- The parent's crew entry keeps the card the child holds (CrewEntry.card, written when the child starts, spawned
  again, or takes an order that carries a card). changed() names the children whose card in the plan in force differs.
- tickets (issues.open_issues) updates the issue and the ticket row of each changed card, so a new spawn registers.
- An answer or fix order to such a running child carries the new card (payload): one line, CARD_TAG and JSON, inside
  the order's body, so the order's mac covers it. The child's harness takes it only from a valid order (arrived), then
  revised() gives its new role and reopen() opens its revised card plan by the grant: a file only the new card names
  may be edited. An order with a wrong mac is refused as a whole: the role and the card plan stay as they were.
- A child marked fresh stays in changed(): reject and answer mark it before they make the order, and its running
  session takes the order with the card. A fresh session spawn opens gets the card in force and its entry holds it."""
from __future__ import annotations

import hashlib
import json
from typing import Any, Optional

from harness.utils.orchestra import child, crew, locked
from harness.utils.orchestra.card import behaviour_id
from harness.utils.plan import tickets
from harness.utils.shapes import Card, ChildRole, PlanStore, Ticket

CARD_TAG = "card-sync "  # a line of an order's body: this tag, then the JSON of the payload


def digest(card: Card) -> str:
    """The sha256 of a card as canonical JSON: what tells that a card changed.

    Args:
        card: a card.

    Returns:
        The hex digest.
    """
    return hashlib.sha256(json.dumps(card, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
                          .encode("utf-8")).hexdigest()


def changed(ticket: Optional[Ticket]) -> dict[str, Card]:
    """The started children whose card in the plan in force is not the card they hold.

    Args:
        ticket: the parent's ticket.

    Returns:
        {name: the new card}; {} when no delegated plan is in force. A child that ended or has no kept card (it started
        before cardsync) is left out. A child marked fresh (reject and answer mark it before the order is made) is
        kept in: its running session still takes the order, and spawn gives a fresh session the card in force.
    """
    plan = crew.delegated(ticket)
    if plan is None:
        return {}
    held = (ticket or {}).get("crew") or {}
    return {c["name"]: c for c in plan["children"]
            if (e := held.get(c["name"]) or {}).get("card") and e.get("state") not in crew.ENDED
            and e["card"] != c}


def stale(ticket: Optional[Ticket], name: str) -> str:
    """Why an order to a child may not go yet: its card changed and its issue still holds the old card.

    Args:
        ticket: the parent's ticket.
        name: the child's name.

    Returns:
        The sentence; "" when the card did not change or its issue is updated.
    """
    from harness.utils.orchestra.issues import ISSUES
    card = changed(ticket).get(name)
    issue = (((ticket or {}).get(ISSUES) or {}).get("children") or {}).get(name)
    if card is None or not issue or issue.get("card") == digest(card):  # no issue: the plan has no tickets to update
        return ""
    return (f"the card of {name} changed in the approved revision and its issue is not updated yet: run('orchestra', "
            "'tickets', {}) first (it updates the issue and the ticket row), then send the order again")


def payload(ticket: Optional[Ticket], name: str) -> str:
    """The line an order to a running child carries when its card changed: the new card, its issue and ticket file,
    and the hashes of its locked tests.

    Args:
        ticket: the parent's ticket.
        name: the child's name.

    Returns:
        CARD_TAG and the JSON; "" when its card did not change.
    """
    from harness.utils.orchestra.issues import ISSUES
    card = changed(ticket).get(name)
    if card is None:
        return ""
    held = (ticket or {}).get(ISSUES) or {}
    issue, file = (held.get("children") or {}).get(name) or {}, (held.get("files") or {}).get(name) or {}
    body = {"card": card, "issue": {k: issue.get(k) for k in ("repo", "number", "url", "sha")},
            "ticket": {k: file.get(k) for k in ("title", "sha256")},
            "locks": {p: h for p, h in locked.locked_files(ticket).items() if p in card.get("acTests", [])}}
    return CARD_TAG + json.dumps(body, sort_keys=True, ensure_ascii=False)


def carried(body: str) -> dict[str, Any]:
    """The payload an order's body carries.

    Args:
        body: the order's body.

    Returns:
        The payload; {} when the body carries none; {"bad": True} when its line is no JSON object with a card.
    """
    for line in str(body or "").split("\n"):
        if line.startswith(CARD_TAG):
            try:
                found = json.loads(line[len(CARD_TAG):])
            except ValueError:
                return {"bad": True}
            return found if isinstance(found, dict) and isinstance(found.get("card"), dict) else {"bad": True}
    return {}


def words(body: str) -> str:
    """The body of an order without its card line: what the child is told in words.

    Args:
        body: the order's body.

    Returns:
        The other lines, joined by newlines.
    """
    return "\n".join(x for x in str(body or "").split("\n") if not x.startswith(CARD_TAG))


def issue_of(body: str, number: int, sha: str) -> tuple[int, str]:
    """The issue number and sha an order names: the new issue's when its body carries a card, else the child's own.

    Args:
        body: the order's body.
        number, sha: the issue the child holds.

    Returns:
        (number, sha).
    """
    at = carried(body).get("issue") or {}
    return int(at.get("number") or number), str(at.get("sha") or sha)


def problem(role: ChildRole, body: str) -> str:
    """Why the card an order's body carries cannot be this child's new card; "" when it can, or none is carried.

    Args:
        role: the child's role.
        body: the order's body.

    Returns:
        The reason, or "".
    """
    found = carried(body)
    card = found.get("card") or {}
    if not found:
        return ""
    if found.get("bad") or not isinstance(found.get("issue"), dict):
        return "the card it carries is not in the form of a card update"
    if card.get("name") != role["name"]:
        return f"the card it carries is for {card.get('name')}, not {role['name']}"
    if not card.get("goal") or not card.get("ac") or not card.get("change"):
        return "the card it carries has no goal, criteria or change paths"
    return ""


def revised(role: ChildRole, found: dict[str, Any]) -> ChildRole:
    """The role of the child with the card an order carried: its card, behaviours, issue, ticket file and locks.

    Args:
        role: the child's role.
        found: the payload of a valid order (carried).

    Returns:
        The new role; role itself is not changed.
    """
    card, record = found["card"], dict(role.get("record") or {})
    record["issue"] = {**(record.get("issue") or {}), **{k: v for k, v in found["issue"].items() if v is not None}}
    if found.get("ticket"):
        record["ticket"] = found["ticket"]
    if found.get("locks"):
        record["locks"] = found["locks"]
    else:
        record.pop("locks", None)
    return {**role, "card": card, "record": record,
            "behaviours": [behaviour_id(role["plan"], role["name"], n) for n in range(1, len(card["ac"]) + 1)]}


def apply(fresh: Ticket, order: dict[str, Any]) -> tuple[Ticket, Optional[ChildRole]]:
    """The child's ticket after a valid order: a fix or answer that carries a card makes it the child's card.

    Args:
        fresh: the child's ticket.
        order: a valid order (orders.parse).

    Returns:
        (the ticket, not saved; the new role, or None when the order carries no card or is a stop).
    """
    found = carried(order["body"])
    if not found or order["kind"] == "stop":
        return fresh, None
    role = revised(fresh["child"], found)
    return {**fresh, "child": role}, role


def reopen(port: PlanStore, sid: str, role: ChildRole) -> str:
    """Open the child's revised card plan, approved by the grant of the parent plan (no form), in place of its card
    plan: the files only the new card names may now be edited.

    Args:
        port: the ledger port.
        sid: the child's session.
        role: the child's new role (revised).

    Returns:
        One line for the model; "" when no card plan is in force (take makes it from the new role).
    """
    held = tickets.approved_plan(port.ticket(sid))
    if not held:
        return ""
    plan_id, _, _ = port.present(child.card_plan(role, held["root"]), plan_id=held["plan_id"], sid=sid)
    number = port.approve(sid, port.revision(plan_id),
                          by=f"grant of plan {role['plan']} ({role['parent']}), revised card")
    return (f"Your card changed in a revision the user approved: your card plan {plan_id} is open again (plan "
            f"{number}), approved by the grant. Files: {', '.join(role['card']['change'])}. Behaviours: "
            f"{', '.join(role['behaviours'])}.")


def sent(ticket: Ticket, name: str, found: dict[str, Any]) -> Ticket:
    """The parent's ticket after an order that carried a card was sent: the child holds that card now.

    Args:
        ticket: the parent's ticket.
        name: the child's name.
        found: the payload of the order (carried).

    Returns:
        A new ticket body (not saved).
    """
    entry = (ticket.get("crew") or {}).get(name)
    if not entry or not found.get("card"):
        return ticket
    return {**ticket, "crew": {**ticket["crew"], name: {**entry, "card": found["card"]}}}
