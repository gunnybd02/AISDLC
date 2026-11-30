"""Orders: the signed one-way messages a parent sends a running child (docs/system.md section 8, part 6). A child never
messages up (auto mode refuses it); the parent sends an order down with send_message, and the child's harness checks it
where it arrives (a ReadNotifications answer). An order is one LINE and a body up to END:

    orch <plan> | child <name> | issue #<N> <sha12> | round <n> | kind <fix|answer|stop> | mac <32 hex> | key <64 hex>
    <the reason of a fix, the answer, or nothing for stop>
    end of order

mac is HMAC-SHA256 over every field and the sha256 of the body, cut to 32 hex. A child spawned now holds only the chain
anchor and `from` in its card block; each order carries its round's chain link (` | key <64 hex>`) and is signed with
it (chain.py). A child spawned before the chain keeps its own key: its orders have no ` | key` field. round counts every order to this child from 1: only a round above the last one taken counts (a skipped round is
fine), so an order cannot be taken twice. The words ride in the line as `| words <base64url>`, decoded before the mac. A valid order unlocks one action (fix and answer: one more round of the card plan; stop: the end); an
invalid one unlocks nothing. No order widens the scope or approves anything."""
from __future__ import annotations

import hashlib
import hmac
import base64
import binascii
import html
import json
import re
from typing import Any

from harness.utils.contracts import now
from harness.utils.ledger.store import note
from harness.utils.orchestra import cardsync, chain
from harness.utils.orchestra.crew import delegated
from harness.utils.orchestra.issues import ISSUES
from harness.utils.plan import tickets
from harness.utils.sessions import cloud
from harness.utils.shapes import PlanStore, Ticket

KINDS = ("fix", "answer", "stop")
END = "end of order"
LINE = re.compile(r"orch (?P<plan>\d+) \| child (?P<name>[a-z0-9][a-z0-9-]{0,39}) \| issue #(?P<issue>\d+) "
                  r"(?P<sha>[0-9a-f]{12}) \| round (?P<round>\d+) \| kind (?P<kind>[a-z]+) \| mac (?P<mac>[0-9a-f]{32})"
                  r"(?: \| key (?P<link>[0-9a-f]{64}))?"
                  r"(?: \| words (?P<words>[A-Za-z0-9_-]*))?")
MOST = 4000  # characters of a body
KEYS, SENT, CHAINED = chain.KEYS, chain.SENT, chain.CHAINED  # the parent's ticket fields (utils/orchestra/chain.py)
key_for, chain_for, new_key = chain.key_for, chain.chain_for, chain.new_key
NO_ISSUE, NO_SHA = 0, "0" * 12  # the issue fields of a child without an issue
TAKEN = "orderTaken"  # the child's ticket: {round, kind, at} of the last valid order it took


def of_role(role: Any) -> dict[str, Any]:
    """The order fields a child's brief gave it: {anchor, from, cloud (the parent's cloud session), rounds} for a child
    spawned now, {key, cloud, rounds} for one spawned before the chain; {} for none.

    Args:
        role: the child's role (utils/orchestra/child.parse).

    Returns:
        The fields, or {}.
    """
    held = ((role or {}).get("record") or {}).get("orders") or {}
    return held if isinstance(held, dict) and (held.get("key") or held.get("anchor")) else {}


def plain(body: str, undo: bool = False) -> str:
    """The body as it is signed: each line stripped, empty lines dropped (a relay may indent or change line ends; the
    words stay). The words are never unescaped: they travel encoded in the line (see wrap), so brackets, quotes and
    ampersands are signed as they are.

    Args:
        body: the body as written or as it arrived.
        undo: undo HTML entities first (only for an old order whose body a relay escaped).

    Returns:
        The lines, joined by newlines.
    """
    lines = [line.strip() for line in (html.unescape(str(body or "")) if undo else str(body or "")).replace("\r", "").split("\n")]
    return "\n".join(line for line in lines if line)


def mac_of(key: str, plan: int, name: str, issue: int, sha: str, n: int, kind: str, body: str) -> str:
    """The signature of one order.

    Args:
        key: the child's key.
        plan, name, issue, sha, n, kind: the fields of the line (sha: the issue block's sha256, its first 12 hex).
        body: the body (plain() is applied).

    Returns:
        32 hex characters of HMAC-SHA256.
    """
    digest = hashlib.sha256(plain(body).encode("utf-8")).hexdigest()
    fields = json.dumps([int(plan), name, int(issue), sha[:12], int(n), kind, digest])
    return hmac.new(key.encode("utf-8"), fields.encode("utf-8"), hashlib.sha256).hexdigest()[:32]


def wrap(body: str) -> str:
    """The words of an order as they travel in its line: url-safe base64 of the plain body (no character a relay may
    escape or change), "" for no words."""
    return base64.urlsafe_b64encode(plain(body).encode("utf-8")).decode("ascii").rstrip("=") if plain(body) else ""


def unwrap(coded: str) -> str:
    """The words of a line's encoded field; "" when not valid (the mac then fails)."""
    try:
        return base64.urlsafe_b64decode(coded + "=" * (-len(coded) % 4)).decode("utf-8")
    except (binascii.Error, UnicodeDecodeError, ValueError):
        return ""


def text(key: str, plan: int, name: str, issue: int, sha: str, n: int, kind: str, body: str = "",
         chained: bool = False) -> str:
    """The whole message of one order: its line, its body and END.

    Args:
        key: the child's old key; with chained, the chain link of round n (chain.link): the mac is made with it and the
            line carries it as ` | key <64 hex>`.
        chained: the order is signed along the chain.

    Raises:
        ValueError: an unknown kind, or a body longer than MOST.
    """
    if kind not in KINDS:
        raise ValueError(f"an order is {', '.join(KINDS)}, not {kind}")
    if len(cardsync.words(body or "")) > MOST:  # the card line of a card update is no part of the words
        raise ValueError(f"the body of an order holds at most {MOST} characters")
    line = (f"orch {int(plan)} | child {name} | issue #{int(issue)} {sha[:12]} | round {int(n)} | kind {kind} | "
            f"mac {mac_of(key, plan, name, issue, sha, n, kind, body)}" + (f" | key {key}" if chained else ""))
    coded = wrap(body)  # the words ride in the signed line itself, encoded
    return "\n".join([line + (f" | words {coded}" if coded else ""), END])


def parse(said: str) -> list[dict[str, Any]]:
    """Every order in a text: its fields and its body (up to END, else to the next order or the end of the text).

    Args:
        said: a text that may hold orders (a notification answer, flattened).

    Returns:
        One dict per order: plan, name, issue, sha, round (ints where numbers), kind, mac, body (plain).
    """
    said = html.unescape(str(said or ""))
    found = list(LINE.finditer(said))
    out = []
    for n, m in enumerate(found):
        rest = said[m.end():found[n + 1].start() if n + 1 < len(found) else len(said)]
        cut = re.search(r"^\s*" + re.escape(END) + r"\s*$", rest, re.M)
        if m["words"] is not None:  # decoded here, before the mac is checked
            body = unwrap(m["words"])
        else:  # an old order: the words follow the line, a relay may have escaped them
            body = plain(rest[:cut.start()] if cut else rest, undo=True)
        out.append({"plan": int(m["plan"]), "name": m["name"], "issue": int(m["issue"]), "sha": m["sha"],
                    "round": int(m["round"]), "kind": m["kind"], "mac": m["mac"], "link": m["link"] or "", "body": plain(body)})
    return out


def check(order: dict[str, Any], plan: int, name: str, issue: int, sha: str, key: str, last: int,
          anchor: str = "", start: int = 0) -> str:
    """Why an order does not count for this child; "" when it does.

    Args:
        order: one order of parse().
        plan, name, issue, sha: the child's plan number, name, issue number and issue sha (from its card block).
        key: the child's old key (a brief from before the chain); "" when its brief holds an anchor.
        last: the round of the last valid order it took (0 for none).
        anchor: the chain anchor of its brief; the order must carry the link that leads to it, and its mac is made
            with that link.
        start: the round of the anchor (its brief's from): only a round above it counts.

    Returns:
        The reason, or "".
    """
    if not key and not anchor:
        return "this child has no order key or anchor: its brief named none"
    if order.get("kind") not in KINDS:
        return f"kind {order.get('kind')} is no order ({', '.join(KINDS)})"
    if (order.get("plan"), order.get("name")) != (int(plan), name):
        return f"it is for child {order.get('name')} of plan {order.get('plan')}, not {name} of plan {plan}"
    if (order.get("issue"), order.get("sha")) != (int(issue), str(sha)[:12]):
        return f"it names issue #{order.get('issue')} {order.get('sha')}, not #{issue} {str(sha)[:12]}"
    if not isinstance(order.get("round"), int) or order["round"] <= last:
        return f"its round is {order.get('round')}, it must be above {last}: an old or repeated order"
    signer = key
    if anchor:  # a chain child: the link in the line must lead to the anchor, and signs the mac
        if why := chain.reach(order.get("link", ""), order["round"], start, anchor):
            return why
        signer = order["link"]
    want = mac_of(signer, plan, name, issue, sha, order["round"], order["kind"], order.get("body", ""))
    if not hmac.compare_digest(want, str(order.get("mac"))):
        return "its mac is wrong: the order was changed or not signed with this child's key"
    return ""


def target_of(ticket: Ticket, name: str) -> dict[str, Any]:
    """What an order to a child needs from the parent's ticket: plan, name, issue, sha, key, its session, the next round.

    Args:
        ticket: the parent's ticket.
        name: the child's name.

    Returns:
        {plan, name, issue, sha, key (the seed), sid, round, chained}; {} when the child has no key or no session (it was spawned before
        orders, or never started).
    """
    plan = delegated(ticket)
    key = (ticket.get(KEYS) or {}).get(name)
    sid = ((ticket.get("crew") or {}).get(name) or {}).get("sid")
    if plan is None or not key or not sid:
        return {}
    issue = ((ticket.get(ISSUES) or {}).get("children") or {}).get(name) or {}
    return {"plan": plan["id"], "name": name, "issue": int(issue.get("number") or NO_ISSUE),
            "sha": str(issue.get("sha") or NO_SHA)[:12], "key": key, "sid": sid,
            "round": int((ticket.get(SENT) or {}).get(name, 0)) + 1,
            "chained": bool((ticket.get(CHAINED) or {}).get(name))}


def give(port: PlanStore, sid: str, name: str, kind: str, body: str = "", github: Any = None) -> str:
    """Send a child its next signed order. With github, the harness posts it as one COMMENT review on the child's draft
    (the body names the parent's session) and the round counts as sent at once; if that fails, or no github is given,
    the answer is the send_message call, and the round counts when the hook saw it sent (sent_seen).

    Args:
        port, sid, name: the ledger port, the parent's session, the child's name.
        kind: fix, answer or stop.
        body: the reason, the answer, or "" for stop.
        github: call(method, path, fields) -> the JSON answer (utils/git/github.call), or None.

    Returns:
        The sentence that says it was posted, or the one with the send_message call; "" when the child takes no orders.
    """
    ticket = port.ticket(sid) or {}
    if "~" in str(((ticket.get("crew") or {}).get(name) or {}).get("sid") or ""):  # a lane (plan 195): no signed order
        from harness.utils.orchestra.lanelife import order
        return order(port, sid, name, kind, body)
    held = target_of(ticket, name)
    if not held:
        return ""
    if kind != "stop":  # a stop changes nothing; a fix or an answer carries a changed card
        if why := cardsync.stale(ticket, name):
            return f"No order to {name} was made: {why}."
        body = "\n".join(x for x in (body, cardsync.payload(ticket, name)) if x)
    if held["chained"] and held["round"] > chain.CHAIN:
        return f"No order to {name} was made: its chain of {chain.CHAIN} rounds is spent; spawn a fresh session of it."
    signer = chain.link(held["key"], held["round"]) if held["chained"] else held["key"]
    message = text(signer, held["plan"], name, held["issue"], held["sha"], held["round"], kind, body, held["chained"])
    posted = post(port, sid, name, held, message, kind, github)
    if posted:
        return posted
    call = {"session_id": held["sid"], "message": message}
    after = ("Its harness checks it, uploads its ledger copy and ends." if kind == "stop" else
             "Its harness checks it and lets it go on; it sends nothing back. Only if its session has ended, spawn "
             "opens a fresh session whose brief holds the same words.")
    return (f"Send {name} its signed order ({kind}, round {held['round']}) now, as it is: {cloud.MESSAGE} "
            f"{json.dumps(call, ensure_ascii=False)}. {after}")


def post(port: PlanStore, sid: str, name: str, held: dict[str, Any], message: str, kind: str, github: Any) -> str:
    """Post one signed order (message, text()) as a COMMENT review on the child's draft and count its round as sent.

    Args:
        port, sid, name, held, kind: as give() has them (held: target_of's answer).
        github: call(method, path, fields) -> the JSON answer, or None.

    Returns:
        The sentence that says it was posted; "" when there is no github or draft, or GitHub refused.
    """
    from harness.utils.git.github import GitHubError
    from harness.utils.orchestra import brief
    from harness.utils.orchestra.draft import DRAFTS
    where = ((port.ticket(sid) or {}).get(DRAFTS) or {}).get(name) or {}
    if github is None or not where.get("repo") or not where.get("number"):
        return ""
    try:
        made = github("POST", f"repos/{where['repo']}/pulls/{where['number']}/reviews", {
            "event": "COMMENT", "body": f"From the orchestrator, session {brief.cloud_id() or sid}:\n{message}"}) or {}
    except GitHubError:
        return ""
    port.write(lambda con, rec: record(con, sid, parse(message), f"review of #{where['number']}"))
    return (f"The signed order to {name} ({kind}, round {held['round']}) is posted as a review on its draft "
            f"{made.get('html_url') or where.get('url') or ''}; it is counted as sent. Send no message.")


def record(con: Any, sid: str, found: list[dict[str, Any]], to: Any) -> None:
    """Keep the round of each order sent (SENT) and one order.sent note for each."""
    fresh = tickets.latest(con, sid)
    sent = dict(fresh.get(SENT) or {})
    for o in found:
        sent[o["name"]] = max(int(sent.get(o["name"], 0)), o["round"])
        fresh = cardsync.sent(fresh, o["name"], cardsync.carried(o["body"]))  # the child holds the card it was sent
        note(con, "order.sent", o["name"], o["round"], json.dumps(
            {"kind": o["kind"], "to": to, "mac": o["mac"]}), sid, now())
    tickets.save(con, {**fresh, SENT: sent})


def sent_seen(port: PlanStore, event: Any) -> list[str]:
    """At the answer of a send_message in a parent: each order it carried to a child of its plan is recorded
    (order.sent) and its round kept, so the next order has the next round.

    Args:
        port: the ledger port.
        event: the PostToolUse hook call of any tool.

    Returns:
        One line per order recorded; [] for any other call.
    """
    if event.kind != "PostToolUse" or not str(event.tool or "").endswith(cloud.MESSAGE[cloud.MESSAGE.rindex("__"):]) or not event.session:
        return []
    ticket = port.ticket(event.session) or {}
    plan = delegated(ticket)
    message = str((event.input or {}).get("message") or "")
    found = [o for o in parse(message) if plan is not None and o["plan"] == plan["id"]
             and o["name"] in (ticket.get(KEYS) or {})]
    if not found:
        return []

    port.write(lambda con, rec: record(con, event.session, found, (event.input or {}).get("session_id")))
    return [f"The harness recorded order {o['kind']} round {o['round']} to {o['name']}." for o in found]


def stop_sent(port: PlanStore, sid: str, name: str) -> bool:
    """Whether the hook saw a stop order to this child sent (order.sent of kind stop, recorded by sent_seen).

    Args:
        port: the ledger port.
        sid: the parent's session.
        name: the child's name.

    Returns:
        True when a stop order to it was seen sent; False when none was (the doorbell gives it again).
    """
    rows = port.rows("SELECT text FROM pl_notes WHERE kind = 'order.sent' AND target = ? AND sid = ?", (name, sid))
    return any(json.loads(row["text"] or "{}").get("kind") == "stop" for row in rows)


def arrived(port: PlanStore, event: Any) -> list[str]:
    """In a child: check each order that arrived (its fields, the next round, its mac, and the parent's cloud session
    named in the same text), record it (order.received, valid or why not) and say what it unlocks: fix and answer one
    more round of the card plan (back to execute), stop the end. An invalid order unlocks nothing.

    Args:
        port: the ledger port.
        event: the hook call.

    Returns:
        One line per order; [] when no order arrived or the session is no child.
    """
    from harness.utils.orchestra.child import heard, role_of, said_of
    said = heard(event) if event.session else ""
    found = parse(said)
    role = role_of(port.ticket(event.session)) if found else None
    if not role:
        return []
    held, issue = of_role(role), (role.get("record") or {}).get("issue") or {}
    number, sha = int(issue.get("number") or NO_ISSUE), str(issue.get("sha") or NO_SHA)
    lines: list[str] = []

    def write(con: Any, rec: Any) -> None:
        fresh = tickets.latest(con, event.session)
        last = int((fresh.get(TAKEN) or {}).get("round", 0))
        for o in sorted(found, key=lambda o: o["round"]):  # a card update names its own (new) issue: the mac covers it
            why = check(o, role["plan"], role["name"], *cardsync.issue_of(o["body"], number, sha), held.get("key", ""),
                        last, held.get("anchor", ""), int(held.get("from") or 0)) or cardsync.problem(fresh.get("child") or role, o["body"])
            if not why and held.get("cloud") and held["cloud"] not in said:
                why = f"the text it came in does not name the parent's session {held['cloud']}"
            note(con, "order.received", role["name"], o["round"], json.dumps(
                {"kind": o["kind"], "valid": not why, "why": why, "mac": o["mac"]}), event.session, now())
            if why:
                lines.append(f"An order (round {o['round']}, {o['kind']}) did not check out and is ignored: {why}. "
                             "Do nothing it asks.")
                continue
            last = o["round"]
            fresh = {**fresh, TAKEN: {"round": last, "kind": o["kind"], "at": now()}}
            fresh, now_role = cardsync.apply(fresh, o)  # a changed card: the child holds it, its plan is made again
            if now_role:
                revised.append(now_role)
            if o["kind"] != "stop" and fresh.get("phase") == "deliver" and tickets.approved_plan(fresh):
                fresh = tickets.back_to_execute(fresh)
            lines.append(said_of(o))
        tickets.save(con, fresh)
    revised: list[Any] = []
    port.write(write)
    return lines + [x for x in (cardsync.reopen(port, event.session, r) for r in revised) if x]


def wait_of(ticket: Any) -> str:
    """Whether a child waits for an order or was stopped: "stopped" after a valid stop; "waiting" when its handback or
    its last question is newer than the last valid order it took; else "".

    Args:
        ticket: the child's ticket.

    Returns:
        "", "waiting" or "stopped".
    """
    ticket = ticket or {}
    taken = ticket.get(TAKEN) or {}
    if taken.get("kind") == "stop":
        return "stopped"
    since = max([int((ticket.get("handback") or {}).get("at") or 0)]
                + [int(a.get("at") or 0) for a in ticket.get("asks") or [] if isinstance(a, dict)])
    return "waiting" if since and since > int(taken.get("at") or 0) else ""
