"""The watchers of the hook's act, declared in one place: each a function of utils and the shape of its call, in the
order they run. The runner loops the tables; a new watcher is a row here, never a line in the runner. The order is
kept on purpose: a watcher may read what one before it wrote (storeplans.seen before index.seen and follow.seen)."""
from __future__ import annotations

from collections.abc import Callable
from typing import Any

from harness.utils.contracts import Event
from harness.utils.forge import merges, sessions
from harness.utils.gateway import release
from harness.utils.git import asks
from harness.utils.ledger import childcost, layout, store, storeplans
from harness.utils.orchestra import backlog, cleanup, crew, doorbell, draft, orders, register, synced
from harness.utils.plan import approval, closing, life, ship
from harness.utils.sessions import follow, index, registry
from harness.utils.shapes import Facts, PlanStore

ANSWERS = "answers"  # fn(port, answers): the answers of a form
SESSION_ANSWERS = "session answers"  # fn(port, session, answers)
EVENT = "event"  # fn(port, event): the hook call itself
DELIVERY = "delivery"  # fn(port, session, the commit, the plan in force)

CALLS: dict[str, Callable[[Callable[..., list[str]], PlanStore, Event, Facts], list[str]]] = {
    ANSWERS: lambda fn, port, event, facts: fn(port, facts.get("answers") or {}),
    SESSION_ANSWERS: lambda fn, port, event, facts: fn(port, event.session, facts.get("answers") or {}),
    EVENT: lambda fn, port, event, facts: fn(port, event),
    DELIVERY: lambda fn, port, event, facts: fn(port, event.session, facts.get("git_commit"), facts.get("plan")),
}

PROMPT = (
    (doorbell.rung, EVENT),  # a CI result woke a parent: the doorbell reads it
    (orders.arrived, EVENT),  # an order in a child's prompt
)

AFTER = (
    (approval.approvals, SESSION_ANSWERS),  # the user's Approve of a plan
    (asks.accepts, ANSWERS),  # the user's word on a command the rules ask about
    (closing.close_answers, SESSION_ANSWERS),  # the close form
    (life.accepts, ANSWERS),  # the user allows dropping plans
    (ship.mr_accepts, ANSWERS),  # the user confirms a merge request
    (merges.accepts, ANSWERS),  # the user allows one merge
    (merges.used, EVENT),  # a merge ran: its pass is used
    (sessions.accepts, ANSWERS),  # the user allows one costly session
    (sessions.used, EVENT),  # a session opened: its pass is used
    (childcost.keep, EVENT),  # a child's whole session as the platform records it
    (registry.keep, EVENT),  # the platform's answers about sessions: the registry
    (crew.autostart, EVENT),  # the child spawn's call opened runs from the answer
    (orders.sent_seen, EVENT),  # a parent sent a child its signed order
    (orders.arrived, EVENT),  # a child read its notifications: an order may be in them
    (release.accepts, ANSWERS),  # the user allows publishing a release
    (cleanup.removal_accepts, ANSWERS),  # a remove checklist the user ticked
    (backlog.tidy_accepts, ANSWERS),  # a tidy form the user ticked
    (synced.waiver_accepts, ANSWERS),  # a child closed without its copy
    (synced.seen, EVENT),  # a Drive answer shows copies of this session's orchestra run
    (storeplans.seen, EVENT),  # a store search shows plan folders and copies
    (closing.delivery, DELIVERY),  # a commit of the plan in deliver
    (store.uploaded, EVENT),  # a Drive tool answered with a copy of the ledger
    (layout.placed, EVENT),  # a Drive tool showed a folder of the project tree the harness asked for
    (index.seen, EVENT),  # the sessions index's next move, once
    (follow.seen, EVENT),  # a load's next move after a store search, once
    (register.ticket_seen, EVENT),  # a child's ticket, checked now and not kept
    (draft.watch_seen, EVENT),  # the parent watches a child's draft pull request
    (doorbell.rung, EVENT),  # a GitHub notification read: the doorbell reads the CI result
)


def run(table: tuple[tuple[Callable[..., list[str]], str], ...], port: Any, event: Event, facts: Facts) -> list[str]:
    """The notes of every watcher of the table, in its order."""
    notes: list[str] = []
    for fn, shape in table:
        notes += CALLS[shape](fn, port, event, facts)
    return notes
