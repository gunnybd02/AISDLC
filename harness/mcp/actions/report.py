"""report: the pages the harness writes from its own data, with no model. mr_cost is the one call for the MR cost page of a
time range: it reads the rows (utils/ledger/costrange.py), fills the template (utils/report/page.py), writes the page and
its data, and answers the totals and the calls that publish it."""
from __future__ import annotations

import json
import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from harness.utils.contracts import WRITE, ActionContext, ActionError, McpAction
from harness.utils.git.github import GitHubError, repo_of
from harness.utils.ledger import costrange, costs
from harness.utils.ledger.db import LedgerError
from harness.utils.plan.home import origin_of
from harness.utils.git.facts import top
from harness.utils.orchestra import stories
from harness.utils.report import page, repostats, toolstats

ACTIONS = [("report.mr_cost", "MrCost"), ("report.children", "Children"), ("report.analyze", "Analyze")]
NAME = "mr_cost"


def utc_ms(dt: datetime) -> int:
    """A time as ms since the epoch; a time with no zone is UTC."""
    return int((dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).timestamp() * 1000)


def moment(text: str, last: bool) -> int:
    """A UTC day (2026-11-26) or an ISO time as ms. A day is its first ms, or its last ms when last is true: a `to` day
    takes its whole day.

    Raises:
        ActionError: the text is neither a day nor an ISO time.
    """
    text = text.strip()
    try:
        if len(text) == 10:
            start = datetime.strptime(text, "%Y-%m-%d").replace(tzinfo=timezone.utc)
            return utc_ms(start + timedelta(days=1)) - 1 if last else utc_ms(start)
        return utc_ms(datetime.fromisoformat(text.replace("Z", "+00:00")))
    except ValueError as e:
        raise ActionError(f"'{text}' is not a UTC day (2026-11-26) or an ISO time (2026-11-26T08:30:00Z)") from e


def window(args: dict[str, Any]) -> tuple[int, int]:
    """The range (start, end) in ms of from and to; none of them is all time.

    Raises:
        ActionError: a bad time, or from after to.
    """
    start = moment(str(args["from"]), False) if args.get("from") else 0
    end = moment(str(args["to"]), True) if args.get("to") else int(time.time() * 1000)
    if start > end:
        raise ActionError(f"the range is reversed: from {args.get('from')} is after to {args.get('to') or 'now'}")
    return start, end


def publish_calls(path: Path, title: str, slug: str) -> str:
    """The calls that publish a page. The page is sent as index.html only: the artifact's own assets/gate.js, the password
    gate the page loads, is never written here and a patch republish keeps it."""
    files = json.dumps([{"as": "index.html", "path": str(path)}])
    if slug:
        return ("Update the artifact (its own assets/gate.js stays, so the password gate guards the page):\n"
                f"1. mcp__claude-artifacts__get_artifact {json.dumps({'slug': slug})}\n"
                f"2. mcp__claude-artifacts__publish_files {{\"slug\": {json.dumps(slug)}, \"base_version\": "
                f"\"<the version get_artifact gave>\", \"files\": {files}}}")
    return ("Publish it as a new artifact:\n1. mcp__claude-artifacts__guide {\"topic\": \"pages\"}\n"
            f"2. mcp__claude-artifacts__publish_files {{\"title\": {json.dumps(title)}, \"files\": {files}}}\n"
            "That page has no password gate until its own assets/gate.js is added.")


def publish_words(path: Path, data: dict[str, Any], slug: str) -> str:
    """The answer of mr_cost: the totals and the calls that publish the page."""
    head = (f"{data['title']}: {data['count']} row(s), ${data['usd']:.4f} at list prices (parent ${data['parent_usd']:.4f}, "
            f"child ${data['child_usd']:.4f}), {data['from']} to {data['to']}.\nPage written to {path}, its data to "
            f"{path.with_suffix('.json')}.\n")
    return head + publish_calls(path, data["title"], slug)


class MrCost(McpAction):
    """report.mr_cost: the MR cost page of a UTC time range, written in one call (utils/ledger/costrange.py)."""
    block, name, effect = "report", "mr_cost", WRITE
    summary = ("Write the MR cost page of a UTC time range from the template, and its data, in one call, with no plan: "
               "from and to are UTC days (2026-11-26; to takes its whole day) or ISO times, none of them is all time, a "
               "reversed range is refused. Reads the repository's merged pull requests from GitHub first (kept once each; "
               "repo: owner/name, else the origin of into); memory true reads, read only, the memory ledger.join made "
               "from Drive copies instead. Answers the totals and the calls that publish the page (slug: an artifact to "
               "update, never kept in a file); copies: {plan/child: {tokens, toolCalls}} gives a child's usage once")
    args_schema = {"type": "object", "properties": {
        "from": {"type": "string"}, "to": {"type": "string"}, "memory": {"type": "boolean"}, "slug": {"type": "string"},
        "into": {"type": "string"}, "repo": {"type": "string"}, "copies": {"type": "object"}}, "required": []}
    needs = ("ledger", "github")

    def run(self, ctx: ActionContext, args: dict[str, Any]) -> str:
        """Check the range, read GitHub's merged pull requests (not with memory true), collect the rows, write the page and
        its data into .harness-export/report/ of into (else the working folder) and answer the totals and publish calls.
        ActionError for a bad or reversed range, an into that is no folder, no ledger, or memory true with no memory."""
        start, end = window(args)
        into = Path(str(args.get("into") or os.getcwd()))
        if not into.is_dir():
            raise ActionError(f"into is a folder of this session's working folder; {into} is not a folder")
        port = ctx.ports["ledger"]
        if not port.path.is_file():
            raise ActionError("there is no ledger yet: nothing to report")
        memory = bool(args.get("memory"))
        kept: list[str] = []
        imported: list[str] = []
        problem = ""
        if not memory:  # GitHub's merged pull requests come first; the memory is read as it is
            kept = costs.keep_copies(port, args.get("copies"))
            try:
                repo = str(args.get("repo") or "").strip() or repo_of(origin_of(str(into)))
                imported = costs.import_merged(port, repo, ctx.ports["github"])
            except GitHubError as e:
                problem = f"GitHub's merged pull requests were not read ({e}); the page has the ledger's."
        try:
            data = costrange.collect(port, start, end, memory=memory)
            path = page.write(NAME, data, into)
        except (LedgerError, page.PageError) as e:
            raise ActionError(str(e)) from e
        given = args.get("copies")
        lost = [str(k) for k in (given if isinstance(given, dict) else []) if not memory and costs.copy_key(port, k) is None]
        return (publish_words(path, data, str(args.get("slug") or ""))
                + (f"\nMerged pull requests kept from GitHub: {', '.join('#' + n for n in imported)}." if imported else "")
                + (f"\n{problem}" if problem else "")
                + (f"\nCopies kept for: {', '.join(kept)}." if kept else "")
                + (f"\nNot kept (name the plan, like 97/name): {', '.join(lost)}." if lost else ""))


class Children(McpAction):
    """report.children: the page of one plan's children, one row each with its story (utils/orchestra/stories.py)."""
    block, name, effect = "report", "children", WRITE
    summary = ("Write the page of one plan's children from the template, and its data, into .harness-export/report/ of the "
               "working folder: one row per child (name, model, last state, rounds, UTC times, working minutes, USD) and its "
               "story rows in order. plan is the parent plan's number; a plan with no children is refused. Answers the totals "
               "(children, USD, working minutes) and the calls that publish the page (slug: an artifact to update, never kept in a file).")
    args_schema = {"type": "object", "properties": {
        "plan": {"type": "integer"}, "slug": {"type": "string"}, "into": {"type": "string"}}, "required": ["plan"]}
    needs = ("ledger",)

    def run(self, ctx: ActionContext, args: dict[str, Any]) -> str:
        """Read the plan's story, its working time and cost (writes nothing in the ledger), write the page and its data into
        into (else the working folder) and answer the totals and the publish calls. ActionError for a plan number that is
        no number, a plan with no children, an into that is no folder, or no ledger."""
        try:
            plan = int(args["plan"])
        except (KeyError, TypeError, ValueError) as e:
            raise ActionError("plan must be the parent plan's number, like 136") from e
        into = Path(str(args.get("into") or os.getcwd()))
        if not into.is_dir():
            raise ActionError(f"into is a folder of this session's working folder; {into} is not a folder")
        port = ctx.ports["ledger"]
        if not port.path.is_file():
            raise ActionError("there is no ledger yet: nothing to report")
        try:
            data = stories.collect(port, plan)
        except LedgerError as e:
            raise ActionError(str(e)) from e
        if not data["children"]:
            raise ActionError(f"plan {plan} has no children: nothing to report")
        try:
            path = page.write("children", data, into)
        except page.PageError as e:
            raise ActionError(str(e)) from e
        head = (f"{data['title']}: {data['count']} child(ren), ${data['usd']:.4f} at list prices, "
                f"{data['minutes']} working minute(s).\nPage written to {path}, its data to {path.with_suffix('.json')}.\n")
        return head + publish_calls(path, data["title"], str(args.get("slug") or ""))


class Analyze(McpAction):
    """report.analyze: every number of a report in one call (plan 227): the history and the tool calls."""
    block, name, effect = "report", "analyze", WRITE
    summary = ("Every number of a report in one call, with no plan: from main's merges (repo: a clone, else the harness's "
               "own; branch, default main) the files and commits per PR and per plan, the file roles, the most touched "
               "files and the median per week; from the ledger and the memory (load the Drive copies first) the tool "
               "calls per session, tool and day with refused and asked counts. skipPlans, skipPrs and skipPaths leave "
               "live tests and probes out. A shallow clone is deepened first; one JSON is written into "
               ".harness-export/report/ of into")
    args_schema = {"type": "object", "properties": {
        "repo": {"type": "string"}, "branch": {"type": "string"}, "skipPlans": {"type": "array"},
        "skipPrs": {"type": "array"}, "skipPaths": {"type": "array"}, "into": {"type": "string"},
        "sessions": {"type": "integer"}}, "required": []}
    needs = ("ledger",)

    def run(self, ctx: ActionContext, args: dict[str, Any]) -> str:
        """Read the history (utils/report/repostats.py) and the tool calls (utils/report/toolstats.py), write both as one
        JSON and answer them as tables. ActionError for a repo that is no clone, an into that is no folder, a skip that
        is no number, or a history that cannot be read."""
        port = ctx.ports["ledger"]
        repo = top(str(args["repo"])) if args.get("repo") else top(str(port.path))
        if not repo:
            raise ActionError(f"repo is a clone's folder; {args.get('repo') or port.path} is in no repository")
        into = Path(str(args.get("into") or os.getcwd()))
        if not into.is_dir():
            raise ActionError(f"into is a folder of this session's working folder; {into} is not a folder")
        try:
            plans = [int(p) for p in args.get("skipPlans") or []]
            prs = [int(p) for p in args.get("skipPrs") or []]
        except (TypeError, ValueError) as e:
            raise ActionError("skipPlans and skipPrs are lists of numbers") from e
        branch = str(args.get("branch") or "main")
        try:
            history = repostats.analyze(repo, branch, plans, prs, [str(p) for p in args.get("skipPaths") or []])
        except ValueError as e:
            raise ActionError(str(e)) from e
        tools = toolstats.analyze(port, int(args.get("sessions") or toolstats.TOP))
        folder = into / ".harness-export" / "report"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / "analyze.json"
        path.write_text(json.dumps({"repo": repo, "branch": branch, "history": history, "tools": tools}, indent=1),
                        encoding="utf-8")
        return "\n".join([f"## History of {branch} in {repo}", *repostats.text(history), "", "## Tool calls",
                          *toolstats.text(tools), "", f"All of it as JSON: {path}"])
