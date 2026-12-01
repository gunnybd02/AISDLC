"""PlanState: the gears' view of the world (the approved plan of the event's session, the harness's own state folder,
and the git facts through GitView), and bases, the protected base branches of a plan. ports.py imports PlanState back,
so `from harness.assemble.engine.ports import PlanState` keeps working."""
from __future__ import annotations

import json
from collections.abc import Iterable
from pathlib import Path
from typing import Optional

from harness.assemble.engine.git_view import GitView
from harness.utils.contracts import Event, Port
from harness.utils.git.branches import DEFAULT_PROTECTED
from harness.utils.forge import fill, merges
from harness.utils.ledger import copies, origin, store, writes
from harness.utils.orchestra import child, orders
from harness.utils.plan import stop
from harness.utils.sessions import index
from harness.utils.shell.after import writes_after
from harness.utils.shapes import ApprovedPlan, Facts, PlanStore, Ticket


def bases(plan: Optional[ApprovedPlan]) -> list[str]:
    """The base branches of a plan's repos: protected for as long as the plan is in force.

    Args:
        plan: the plan in force, or None.

    Returns:
        Each repo's base (main when it names none); [] for no plan or no repos.
    """
    repos = plan.get("repos") if plan and isinstance(plan.get("repos"), dict) else {}
    return sorted({str(spec.get("base") or "main") for spec in repos.values() if isinstance(spec, dict)})


def kept_call(port: PlanStore, sid: str, tool: str, given: dict) -> bool:
    """Whether the harness kept this whole call for the session (a row fill.call of that tool and session)."""
    text = json.dumps(given, ensure_ascii=False, sort_keys=True)
    return bool(sid) and bool(port.rows("SELECT 1 AS x FROM pl_notes WHERE kind = ? AND target = ? AND sid = ? AND "
                                        "text = ? LIMIT 1", (fill.KEPT, fill.tool_of(tool), sid, text)))


def children_of(ticket: Optional[Ticket]) -> set[str]:
    """The session ids of the children of the ticket's delegated plan: each crew entry's session and its earlier ones."""
    found: set[str] = set()
    for entry in ((ticket or {}).get("crew") or {}).values():
        found |= {s for s in [entry.get("sid"), *(entry.get("sessions") or [])] if isinstance(s, str) and s}
    return found


class PlanState(Port):
    """The gears' view of the world: the approved plan, the harness's own state folder, and the git facts (GitView)."""

    def __init__(self, port: PlanStore, protected: Iterable[str] = DEFAULT_PROTECTED,
                 banned: Iterable[str] = ()) -> None:
        """Keep the ledger port, the git facts of the home and the banned words.

        Args:
            port: the ledger port (LedgerPort).
            protected: the protected branch names or patterns.
            banned: the words commit and merge request text never hold.
        """
        self.port, self.banned = port, tuple(banned)
        self.git = GitView(Path(port.path).parent.parent, protected, port)

    def read(self, event: Event) -> Facts:
        """The facts of the event's session: plan (ApprovedPlan or None), state_dir, git_view (GitView), stop_owed
        (plan -> code files no green verify saw, but those another writer changed), stop_foreign (plan -> those),
        stop_outside (plan -> files the session changed that the plan does not name), banned, store_owed (() -> the
        unsaved work of the store), store_copy (() -> the turn-end copy made and its upload call), child_role
        (() -> the session's ChildRole when it is a child of a delegated plan, else None), merge_pass (code -> whether
        the user's pass for that merge is unused: utils/forge/merges.py), session_pass (the same for a session on a
        model other than Sonnet: utils/forge/sessions.py), child_wait (() -> "", "waiting" or "stopped":
        utils/orchestra/orders.wait_of), turn_origins (() -> the origin words of the session's newest turn:
        utils/ledger/origin.py), kept_call ((tool, input) -> whether the harness kept that call for the session:
        utils/forge/fill.py), plan_children (() -> the session ids of the children of its delegated plan); after a shell line checked
        after it ran (auto mode), after_writes (the files it changed) and after_unseen (repositories it could not
        read again)."""
        plan = self.port.approved(event.session)
        looked: list[tuple[list[str], str]] = []  # the backup of this turn's end, looked at once (plan 219)

        def backup() -> tuple[list[str], str]:
            """The turn-end backup (copies.due: it may make the copy and send it), looked at once per event."""
            if not looked:
                looked.append(copies.due(self.port, event.session, event.cwd))
            return looked[0]
        facts = {"plan": plan, "state_dir": str(self.port.path.parent).replace("\\", "/"),
                 "git_view": self.git.plus(bases(plan)), "banned": self.banned,
                 "stop_owed": lambda plan: stop.owed(self.port, plan, self.port.written(event.session)),
                 "stop_foreign": lambda plan: stop.foreign(self.port, plan, self.port.written(event.session)),
                 "stop_outside": lambda plan: stop.outside(plan, self.port.written(event.session)),
                 "store_owed": lambda: (backup()[0] + index.owed(self.port, event.session))
                 if store.folder() else [],  # plan 214: the sessions index's next move holds a turn's end once
                 "store_copy": lambda: "\n".join(w for w in (  # plan 219: at the user's pace, the harness's own
                     backup()[1], index.held(self.port, event.session)) if w),  # upload first, the model's call else
                 "child_role": lambda: child.role_of(self.port.ticket(event.session)) if event.session else None,
                 "merge_pass": lambda code: merges.held(self.port, code),
                 "session_pass": lambda code: merges.held(self.port, code),  # the one reader of a one-use pass
                 "child_wait": lambda: orders.wait_of(self.port.ticket(event.session)) if event.session else "",
                 "turn_origins": lambda: origin.of_turn(self.port, event.session) if event.session else [],
                 "kept_call": lambda tool, given: kept_call(self.port, event.session, tool, given),
                 "plan_children": lambda: children_of(self.port.ticket(event.session))}
        if event.kind == "PostToolUse" and event.call and event.tool in writes.SHELLS:
            shots = self.port.read(lambda con: writes.before_of(con, event.call))
            if shots is not None:
                facts["after_writes"], facts["after_unseen"] = writes_after(shots)
        return facts
