"""Chain: the one-way sha256 chain that signs the orders of a child (docs/system.md section 8, part 6).

The parent keeps a seed per child. The chain is h0 = sha256(seed), h(i) = sha256 of h(i-1), up to h(CHAIN), the
ANCHOR. The link of round n is h(CHAIN - n): hashing it n times gives the anchor. The child's brief holds the anchor
and a start round (`from`) and nothing else: it can check a link (hash it n - from times, compare with the anchor) but
it cannot make the next one, because that needs a step backwards along the hash. A fresh session of a child gets the
link of the last round sent as its anchor and that round as `from`, so no older order counts."""
from __future__ import annotations

import hashlib
import re
import secrets
from typing import Any

from harness.utils.plan import tickets
from harness.utils.shapes import PlanStore

KEYS = "orderKeys"  # the parent's ticket: {child name: its seed}, made at its first spawn and kept
SENT = "ordersSent"  # the parent's ticket: {child name: the round of the last order the hook saw sent}
CHAINED = "orderChained"  # the parent's ticket: {child name: True} for a child whose brief holds a chain anchor
CHAIN = 64  # the rounds one child's chain holds: the links of rounds 1 to CHAIN
HEX64 = re.compile(r"[0-9a-f]{64}")


def step(link: str) -> str:
    """The next link towards the anchor: sha256 of the 32 bytes the 64 hex characters name."""
    return hashlib.sha256(bytes.fromhex(link)).hexdigest()


def top(seed: str) -> str:
    """The first link h0 of the chain of a seed."""
    return hashlib.sha256(str(seed).encode("utf-8")).hexdigest()


def link(seed: str, n: int) -> str:
    """The link of round n: sha256 applied CHAIN - n times to h0 (round 0 is the anchor).

    Raises:
        ValueError: n is not from 0 to CHAIN.
    """
    if not isinstance(n, int) or not 0 <= n <= CHAIN:
        raise ValueError(f"the chain holds rounds 0 to {CHAIN}, not {n}")
    held = top(seed)
    for _ in range(CHAIN - n):
        held = step(held)
    return held


def anchor_at(seed: str, last: int) -> str:
    """The anchor a child gets when the last round sent is `last`: the link of that round (0: the chain's own anchor)."""
    return link(seed, min(max(int(last), 0), CHAIN))


def reach(held: str, n: int, start: int, anchor: str) -> str:
    """Why a link is not the link of round n for a child whose anchor stands at round `start`; "" when it is.

    Args:
        held: the link an order carries.
        n: the round of the order.
        start: the round of the anchor (the brief's from).
        anchor: the child's anchor.

    Returns:
        The reason, or "".
    """
    if not isinstance(n, int) or n <= start:
        return f"its round is {n}, it must be above {start}: an old order"
    if n > CHAIN:
        return f"its round is {n}: the chain holds {CHAIN} rounds"
    if not isinstance(held, str) or not HEX64.fullmatch(held):
        return "it carries no chain link ( | key <64 hex>) in its line"
    walked = held
    for _ in range(n - start):
        walked = step(walked)
    if walked != anchor:
        return (f"its chain link does not lead to the anchor in {n - start} sha256 steps: it is not the link of round "
                f"{n}, so it was not signed by the parent")
    return ""


def new_key() -> str:
    """A fresh seed for one child: 32 hex characters from the system's random source."""
    return secrets.token_hex(16)


def key_for(port: PlanStore, sid: str, name: str) -> str:
    """The seed (the order key) of a child: made at its first spawn and kept in the parent's ticket, so a fresh session
    of the same child gets the same chain. The child's brief never holds it.

    Args:
        port: the ledger port.
        sid: the parent's session.
        name: the child's name.

    Returns:
        The seed: 32 hex characters from the system's random source.
    """
    def write(con: Any, rec: Any) -> str:
        ticket = tickets.latest(con, sid) or {}
        held = dict(ticket.get(KEYS) or {})
        if not held.get(name):
            held[name] = new_key()
            tickets.save(con, {**ticket, KEYS: held})
        return held[name]
    return port.write(write)


def chain_for(port: PlanStore, sid: str, name: str) -> tuple[str, int]:
    """The anchor and the start round for the brief of a child (a first or a fresh session): the link of the last round
    sent to it, and that round. The child is marked as chained: its orders are signed along the chain from now on.

    Args:
        port: the ledger port.
        sid: the parent's session.
        name: the child's name.

    Returns:
        (anchor, from).
    """
    seed = key_for(port, sid, name)

    def write(con: Any, rec: Any) -> int:
        ticket = tickets.latest(con, sid) or {}
        tickets.save(con, {**ticket, CHAINED: {**(ticket.get(CHAINED) or {}), name: True}})
        return min(int((ticket.get(SENT) or {}).get(name, 0)), CHAIN)
    last = port.write(write)
    return anchor_at(seed, last), last
