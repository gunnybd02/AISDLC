"""orchestra, the parent's review and final route (docs/05b-orchestra-cloud.md part 3; utils/orchestra/review.py,
land.py). The parent reads no code: it checks each handed-back child by the project's CI and a rerun of its own
acceptance tests, merges it into its base when green (accept), or sends it back (limits.rounds at most); close ends the
plan as delivered when every child is merged or forgotten.

- check {name, timeoutMin?, path?}: fetch the child's branch, read its receipt, rerun its tests and the tests its
  change reaches, and name the features it touched with their ac (from the context folder path, else HARNESS_CONTEXT).
- accept {name}: a green check this round; open its pull request (nothing is merged).
- reject {name, why}: send it back: a send-back note on its branch, then spawn opens a fresh session of it.
- answer {name, text}: the reply to a child's question: an answer note on its branch, then a fresh session.
- forget {name, why}: drop a child that will not come back; its signed stop order is posted on its draft.
- read {name}: its receipt.
- close: every child merged or forgotten, its ledger copy in the store: the plan is delivered (no form 2), and the
  parent's plan-close copy is made; the hook does it by itself when it sees the last child copy (land.close_when_done).
- release {name, why}: give a child's session back to the user (utils/orchestra/cleanup.py).
- remove: one checklist the user ticks, then the archive_session call of each ticked child.
- digest: one line per child.
- doorbell: after a CI result woke the parent, each child's CI result, failed rules and new comments, read on GitHub,
  recorded, with its next step (utils/orchestra/doorbell.py). Through MCP that is all: the answer names the shell call
  (shell: true) that runs the autopilot, which takes the mechanical steps itself: a child that handed back is checked,
  then accepted when green or sent back with the check's reason; a handback with red CI is sent back
  (utils/orchestra/autopilot.py). Questions stay with the model.
- tidy {repos}: the old harness issues and drafts of the repositories in groups, one form, then exactly the groups the
  user ticked closed (utils/orchestra/backlog.py; many GitHub reads: run it from the shell door)."""
from __future__ import annotations

import os
from typing import Any, Callable

from harness.utils.context import layers, sync
from harness.utils.contracts import ActionContext, ActionError, McpAction, READ, WRITE, answered, session_of
from harness.utils.git.github import GitHubError
from harness.utils.git.run import GitError
from harness.utils.orchestra import autopilot, backlog, cleanup, doorbell, land, orders, proof, review
from harness.utils.orchestra.card import behaviour_id, card_of, gate_of, in_force, plan_units, unit_spec
from harness.utils.plan import home, tickets
from harness.utils.plan.item_checks import run_limits
from harness.utils.orchestra.fetch import FetchError

ACTIONS = [("orchestra.check", "Check"), ("orchestra.accept", "Accept"), ("orchestra.reject", "Reject"),
           ("orchestra.answer", "Answer"), ("orchestra.forget", "Forget"), ("orchestra.read", "Read"),
           ("orchestra.close", "Close"), ("orchestra.release", "Release"), ("orchestra.remove", "Remove"),
           ("orchestra.digest", "Digest"), ("orchestra.doorbell", "Doorbell"), ("orchestra.tidy", "Tidy")]
PARENT_ERRORS = (review.ReviewError, FetchError, GitError, GitHubError)  # the refusals of its steps, answered as the action's error
NAME = {"type": "string", "description": "the child's name, as its card names it"}
MINUTES = {"type": "integer", "description": "minutes each test run may take, 1 to 30 (default 10)"}


def store_folder(ctx: ActionContext) -> str:
    """The store's Drive folder id, "" when none is set.

    Args:
        ctx: the action's ports.

    Returns:
        The folder id, or "".
    """
    return str(ctx.ports["store"]() or "")


def units(ctx: ActionContext) -> dict[str, Any]:
    """The units by name: the declared ones and the repos of the plan in force in the calling session.

    Args:
        ctx: the action's ports.

    Returns:
        {name: {repo, path, verify, base}}.
    """
    return plan_units(in_force(ctx.ports["plans"], session_of(ctx)), ctx.ports["units"]())


def reach_of(path: str) -> Callable[[str, list[str]], tuple[list[str], list[str]]]:
    """What a child's change reaches, for review.check: the tests, and the features it touched with their ac, from the
    code of the check's checkout and the map of its repository (utils/context/layers.check_impact).

    Args:
        path: the context folder ("" for the HARNESS_CONTEXT setting).

    Returns:
        reach(the unit's folder in the checkout, the changed files) -> (tests, lines).
    """
    return lambda root, files: layers.check_impact(path, home.origin_of(root), root, files)


def accept_and_sync(ctx: ActionContext, sid: str, name: str, path: str) -> str:
    """Accept a child (utils/orchestra/land.accept), then sync the map of its repository at the merge commit with the
    child's AC behaviours; the merge stands whatever the sync does.

    Args:
        ctx: the action's ports.
        sid: the parent's session.
        name: the child.
        path: the context folder ("" for the HARNESS_CONTEXT setting).

    Returns:
        land.accept's answer, then one line about the map when there is a map or the sync failed.
    """
    port, units_ = ctx.ports["plans"], units(ctx)
    said = land.accept(port, sid, name, units_, ctx.ports["github"])
    try:
        ticket, card, entry = review.child_of(port, sid, name, live=False)
        spec = unit_spec(card, units_)
        clone = home.clone_of(str(spec.get("repo") or ""))
        sha = str((entry.get(land.MERGED) or {}).get("sha") or "")
        if not clone or not sha:
            return said
        number = tickets.number(ticket)
        kept = proof.held(ticket, name)  # the tests that proved each AC, from the check
        given = [{"id": behaviour_id(number, name, n), "what": text, "why": f"{card.get('goal', '')} [from p{number}.{name}]",
                  "tests": sorted(kept.get(f"AC{n}") or {})} for n, text in enumerate(card.get("ac") or [], 1)]
        line = sync.after_merge(path, str(spec.get("repo") or ""), clone, sha, f"p{number}.{name}", given,
                                str(spec.get("base") or "main"))
    except (review.ReviewError, GitError, OSError, ValueError) as e:
        line = f"Map sync failed after the merge (the merge stands): {str(e)[:200]}"
    return f"{said}\n{line}" if line else said


class Check(McpAction):
    """orchestra.check: a handed-back child checked by its receipt and a rerun of its tests."""
    block, name, effect = "orchestra", "check", WRITE
    summary = ("Check a child that handed back: read its handback comment (the receipt), fetch its branch, count its "
               "AC behaviours, rerun its tests and the tests its change reaches with its unit's command, name the "
               "features it touched; green lets accept go")
    args_schema = {"type": "object", "properties": {"name": NAME, "timeoutMin": MINUTES, "path": {
        "type": "string", "description": "the context folder whose map names the features touched; else the "
                                         "HARNESS_CONTEXT setting"}}, "required": ["name"]}
    needs = ("plans", "session", "units", "verify_command", "github")

    def run(self, ctx: ActionContext, args: dict[str, Any]) -> str:
        """Check the child (utils/orchestra/review.check, with what its change reaches: reach_of) and keep the result
        on its crew entry."""
        sid = session_of(ctx)
        return answered(PARENT_ERRORS, lambda: review.check(ctx.ports["plans"], sid, args["name"], units(ctx),
                                               list(ctx.ports["verify_command"]()), ctx.ports["github"],
                                               args.get("timeoutMin", 10), reach_of(str(args.get("path") or ""))))


class Accept(McpAction):
    """orchestra.accept: merge the child's pull request at the commit the check tested."""
    block, name, effect = "orchestra", "accept", WRITE
    summary = ("Accept a child whose check is green this round: merge its pull request into its base at the tested "
               "commit, then the stop order")
    args_schema = {"type": "object", "properties": {"name": NAME, "path": {
        "type": "string", "description": "the context folder whose map follows the merge; else the HARNESS_CONTEXT "
                                         "setting"}}, "required": ["name"]}
    needs = ("plans", "session", "units", "github")

    def run(self, ctx: ActionContext, args: dict[str, Any]) -> str:
        """Merge the child's pull request (utils/orchestra/land.accept), then sync the map (accept_and_sync)."""
        sid = session_of(ctx)
        return answered(PARENT_ERRORS, lambda: accept_and_sync(ctx, sid, args["name"], str(args.get("path") or "")))


def with_order(done: str, ctx: ActionContext, name: str, kind: str, body: str) -> str:
    """The answer of reject or answer, and then the signed order that tells the running child (utils/orchestra/orders.py).

    Args:
        done: the answer of the step (the comment is posted).
        ctx: the action's context.
        name: the child's name.
        kind: fix or answer.
        body: the reason or the answer.

    Returns:
        done, then the order's call when the child takes orders.
    """
    entry = ((ctx.ports["plans"].ticket(session_of(ctx)) or {}).get("crew") or {}).get(name) or {}
    url = (entry.get("fresh") or {}).get("url")  # the comment of the same words on the child's draft
    order = orders.give(ctx.ports["plans"], session_of(ctx), name, kind, f"{body} (the comment: {url})" if url else body,
                        ctx.ports["github"])
    soon = f"\n{doorbell.later()}" if doorbell.no_ci(ctx.ports["plans"], session_of(ctx), name) else ""
    if not order:
        return done + soon
    note, cut, _ = done.partition("; nothing is sent to the child")  # review.fresh_session's words for a fresh session
    return (f"{note}.\n{order}" if cut else f"{done}\n{order}") + soon


class Reject(McpAction):
    """orchestra.reject: send a child back, one round of limits.rounds."""
    block, name, effect = "orchestra", "reject", WRITE
    summary = ("Send a child back with why (limits.rounds at most): a comment on its draft and a signed order for its "
               "running session (or spawn opens a fresh one)")
    args_schema = {"type": "object", "properties": {"name": NAME, "why": {"type": "string"}},
                   "required": ["name", "why"]}
    needs = ("plans", "session", "limits", "github")

    def run(self, ctx: ActionContext, args: dict[str, Any]) -> str:
        """Post the send-back comment and keep the round (utils/orchestra/review.reject)."""
        sid = session_of(ctx)
        rounds = run_limits(in_force(ctx.ports["plans"], sid), ctx.ports["limits"]())["rounds"]
        return answered(PARENT_ERRORS, lambda: with_order(review.reject(
            ctx.ports["plans"], sid, args["name"], args["why"], rounds, ctx.ports["github"]), ctx, args["name"], "fix",
            args["why"]))


class Answer(McpAction):
    """orchestra.answer: the reply to a child's question."""
    block, name, effect = "orchestra", "answer", WRITE
    summary = ("Answer a child's question: a comment on its draft and a signed order for its running session (or "
               "spawn opens a fresh one)")
    args_schema = {"type": "object", "properties": {"name": NAME, "text": {"type": "string"}},
                   "required": ["name", "text"]}
    needs = ("plans", "session", "github")

    def run(self, ctx: ActionContext, args: dict[str, Any]) -> str:
        """Post the answer comment (utils/orchestra/review.answer)."""
        sid = session_of(ctx)
        return answered(PARENT_ERRORS, lambda: with_order(review.answer(
            ctx.ports["plans"], sid, args["name"], args["text"], ctx.ports["github"]), ctx, args["name"], "answer",
            args["text"]))


class Forget(McpAction):
    """orchestra.forget: drop a child that will not come back."""
    block, name, effect = "orchestra", "forget", WRITE
    summary = ("Drop a child that will not come back, with why: its stop order is posted on its draft; its card may "
               "be spawned again")
    args_schema = {"type": "object", "properties": {"name": NAME, "why": {"type": "string"}},
                   "required": ["name", "why"]}
    needs = ("plans", "session", "github")

    def run(self, ctx: ActionContext, args: dict[str, Any]) -> str:
        """Forget the child and tell it to stop (utils/orchestra/review.forget)."""
        sid = session_of(ctx)
        return answered(PARENT_ERRORS, lambda: review.forget(ctx.ports["plans"], sid, args["name"], args["why"],
                                                             ctx.ports["github"]))


class Read(McpAction):
    """orchestra.read: a child's receipt, from its handback comment."""
    block, name, effect = "orchestra", "read", READ
    summary = "Read a child's receipt from its handback comment on its draft"
    args_schema = {"type": "object", "properties": {"name": NAME}, "required": ["name"]}
    needs = ("plans", "session", "github")

    def run(self, ctx: ActionContext, args: dict[str, Any]) -> str:
        """The child's receipt (utils/orchestra/review.read)."""
        sid = session_of(ctx)
        return answered(PARENT_ERRORS, lambda: review.read(ctx.ports["plans"], sid, args["name"], ctx.ports["github"]))


class Close(McpAction):
    """orchestra.close: the end of the delegated plan."""
    block, name, effect = "orchestra", "close", WRITE
    summary = ("When every child is merged (accept merges it) or forgotten and its ledger copy is in the store: close "
               "the delegated plan delivered, make your own plan-close copy, and give its upload call and each child's "
               "archive call (the hook closes it by itself when it sees the last child copy); each forgotten child's "
               "issue and draft are closed, and with nothing delivered the control pull request")
    args_schema = {"type": "object", "properties": {}}
    needs = ("plans", "session", "store", "github")

    def run(self, ctx: ActionContext, args: dict[str, Any]) -> str:
        """End the plan (utils/orchestra/land.close); the parent's plan-close copy is made in the working folder."""
        sid = session_of(ctx)
        return answered(PARENT_ERRORS, lambda: land.close(ctx.ports["plans"], sid, store_folder(ctx), os.getcwd(),
                                                          ctx.ports["github"]))


class Release(McpAction):
    """orchestra.release: a child's session given back to the user."""
    block, name, effect = "orchestra", "release", WRITE
    summary = "Give a child's session back to the user, with why; it leaves the crew and keeps its own work"
    args_schema = {"type": "object", "properties": {"name": NAME, "why": {"type": "string"}},
                   "required": ["name", "why"]}
    needs = ("plans", "session")

    def run(self, ctx: ActionContext, args: dict[str, Any]) -> str:
        """Release the child (utils/orchestra/cleanup.release)."""
        sid = session_of(ctx)
        return answered(PARENT_ERRORS, lambda: cleanup.release(ctx.ports["plans"], sid, args["name"], args["why"]))


class Remove(McpAction):
    """orchestra.remove: the user's checklist of child sessions to archive, then the archive calls."""
    block, name, effect = "orchestra", "remove", WRITE
    summary = ("Archive finished child sessions: the first call gives one checklist to ask the user; after the "
               "user ticks, the next call removes exactly those and gives each archive_session call")
    args_schema = {"type": "object", "properties": {}}
    needs = ("plans", "session", "store")

    def run(self, ctx: ActionContext, args: dict[str, Any]) -> str:
        """The checklist, or the removal of the ticked children (utils/orchestra/cleanup.remove)."""
        sid = session_of(ctx)
        return answered(PARENT_ERRORS, lambda: cleanup.remove(ctx.ports["plans"], sid, store_folder(ctx)))


class Digest(McpAction):
    """orchestra.digest: one line per child."""
    block, name, effect = "orchestra", "digest", READ
    summary = "One line per child: state, rounds, session, branch, last check, pull request, merged"
    args_schema = {"type": "object", "properties": {}}
    needs = ("plans", "session")

    def run(self, ctx: ActionContext, args: dict[str, Any]) -> str:
        """The digest of the session's delegated plan (utils/orchestra/cleanup.digest)."""
        return cleanup.digest(ctx.ports["plans"], session_of(ctx))


SHELL = {"type": "boolean", "description": "true only when the shell door runs it (the call the answer names): the "
                                           "autopilot then checks and accepts; through MCP it only reads and records"}


class Doorbell(McpAction):
    """orchestra.doorbell: what a CI result that woke the parent means for each child, and the autopilot's steps."""
    block, name, effect = "orchestra", "doorbell", WRITE
    summary = ("After a GitHub event or a check-in woke you: each child's CI result, failed rules and new comments, "
               "read on GitHub by the harness and recorded, with its next step; the autopilot's checks and accepts "
               "run from the shell (the call the answer gives), not through MCP; you send the order it gives, and "
               "answer questions")
    args_schema = {"type": "object", "properties": {"shell": SHELL}}
    needs = ("plans", "session", "github", "units", "verify_command", "limits")

    def run(self, ctx: ActionContext, args: dict[str, Any]) -> str:
        """Read and record each child's draft (utils/orchestra/doorbell.ring). Through MCP that is all: the answer names
        the shell call that runs the autopilot. From the shell (shell: true) the autopilot then takes each child's steps
        (utils/orchestra/autopilot.steps), one child's refusal never stopping another's."""
        sid = session_of(ctx)
        rung = answered(PARENT_ERRORS, lambda: doorbell.ring(ctx.ports["plans"], sid, ctx.ports["github"]))
        if not args.get("shell"):
            return "\n".join([rung, autopilot.through_shell()])
        done = [self.drive(ctx, sid, name, step, rung) for name, step in autopilot.steps(rung)]
        return "\n".join([rung] + done)

    @staticmethod
    def drive(ctx: ActionContext, sid: str, name: str, step: str, rung: str) -> str:
        """One autopilot step: check, then accept or send back; or send back for red CI.

        Args:
            ctx: the action's ports.
            sid: the parent's session.
            name: the child.
            step: autopilot.CHECK or autopilot.CI_RED.
            rung: the doorbell's answer (the failed checks of red CI).

        Returns:
            What the autopilot did, and the order or the archive call the model sends next; or why it stopped.
        """
        port, github = ctx.ports["plans"], ctx.ports["github"]
        rounds = run_limits(in_force(port, sid), ctx.ports["limits"]())["rounds"]
        try:
            if step == autopilot.CI_RED:
                why = autopilot.why_red(autopilot.failed_of(rung, name))
                sent = review.reject(port, sid, name, why, rounds, github)
                return f"Autopilot: {name} sent back for red CI. " + with_order(sent, ctx, name, "fix", why)
            checked = review.check(port, sid, name, units(ctx), list(ctx.ports["verify_command"]()), github, 10,
                                   reach_of(""))  # the context folder of the HARNESS_CONTEXT setting
        except PARENT_ERRORS as e:
            return f"Autopilot: {name} not checked yet: {e} Ring the doorbell again soon: {doorbell.later()}"
        try:
            if autopilot.green(checked, name):
                if gate_of(card_of(in_force(port, sid), name)):
                    return f"Autopilot: {checked}\n" + autopilot.gate_stop(name)
                return f"Autopilot: {checked}\n" + accept_and_sync(ctx, sid, name, "")  # path: HARNESS_CONTEXT
            why = autopilot.why_of(checked)
            return f"Autopilot: {checked}\n" + with_order(review.reject(port, sid, name, why, rounds, github), ctx,
                                                          name, "fix", why)
        except PARENT_ERRORS as e:
            return f"Autopilot: {checked}\nIt stopped there for {name}: {e} Tell the user."


class Tidy(McpAction):
    """orchestra.tidy: the old harness issues and drafts, closed by the groups the user ticks."""
    block, name, effect = "orchestra", "tidy", WRITE
    summary = ("List the old harness issues and drafts of the repositories (repos: [owner/name]) in groups (issues of "
               "merged children, of unmerged children, drafts quiet a day; plans open here are left whole) and answer "
               "one form; after the user's ticks, the next call closes exactly the ticked groups (many GitHub reads: "
               "run it from the shell door)")
    args_schema = {"type": "object", "properties": {"repos": {"type": "array", "items": {"type": "string"}}},
                   "required": ["repos"]}
    needs = ("plans", "session", "github")

    def run(self, ctx: ActionContext, args: dict[str, Any]) -> str:
        """The form to ask, or what the ticked groups closed (utils/orchestra/backlog.run)."""
        return answered(PARENT_ERRORS, lambda: backlog.run(ctx.ports["plans"], session_of(ctx), ctx.ports["github"],
                                                           list(args.get("repos") or [])))
