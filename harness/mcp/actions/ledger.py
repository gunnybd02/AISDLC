"""ledger: the one way the model reads the harness's data. The shell, Read, Grep and Glob never open state/
(read.state); a query here is one read-only SELECT, and the transcript tables (tx_*) stay out of it. export makes a
whole copy for a store outside the machine (utils/ledger/export.py) and says the one Drive call that uploads it: the
harness cannot call Drive itself, the model does."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from harness.utils.contracts import READ, WRITE, ActionContext, ActionError, McpAction
from harness.utils.git.github import GitHubError, repo_of
from harness.utils.ledger import copies, costpage, costs, store
from harness.utils.plan.home import origin_of
from harness.utils.ledger.export import FOLDER_ID
from harness.utils.plan.life import settle
from harness.utils.ledger.db import LedgerError, query
from harness.utils.ledger.join import join, memory_of

ACTIONS = [("ledger.db_query", "DbQuery"), ("ledger.join", "Join"), ("ledger.plans_settle", "PlansSettle"), ("ledger.export", "Export"),
           ("ledger.store_status", "StoreStatus"), ("ledger.usage_backfill", "UsageBackfill"),
           ("ledger.annotate", "Annotate"), ("ledger.chain_check", "ChainCheck"), ("ledger.cost_report", "CostReport")]
STORE_NOTE = ("\nStore: run('ledger', 'export', {reason: 'push'}) and upload the copy as its answer says "
              "(guide('store', 'skills')).")


def store_note(ctx: ActionContext) -> str:
    """What the answer of a push or a merge request adds when a store folder is set: the ledger's copy is due.

    Args:
        ctx: the action's ports, with store (store() -> the store folder's id, or "" when none is set).

    Returns:
        STORE_NOTE (on a new line) when a store folder is set, else "".
    """
    return STORE_NOTE if ctx.ports["store"]() else ""


class DbQuery(McpAction):
    """ledger.db_query: one read-only SELECT on the ledger, or on the memory the copies were joined into."""
    block, name, effect = "ledger", "db_query", READ
    summary = ("Read the ledger (or, with memory true, the memory joined from ledger copies): one SELECT, read only, at "
               "most 200 rows; writes, PRAGMA and the tx_* tables are refused")
    args_schema = {"type": "object", "properties": {"sql": {"type": "string"}, "memory": {"type": "boolean"}},
                   "required": ["sql"]}
    needs = ("ledger",)

    def run(self, ctx: ActionContext, args: dict[str, Any]) -> str:
        """Run one read-only SELECT on the ledger or the memory; answer its rows as tab-separated lines under the
        column names, with a note when rows were cut. ActionError for a query refused."""
        path = memory_of(ctx.ports["ledger"].path) if args.get("memory") else ctx.ports["ledger"].path
        if args.get("memory") and not path.is_file():
            raise ActionError("there is no memory yet: join ledger copies first with run('ledger', 'join', {files})")
        try:
            columns, rows, cut = query(path, args["sql"])
        except LedgerError as e:
            raise ActionError(str(e)) from e
        lines = ["\t".join(columns)] + ["\t".join("" if v is None else str(v) for v in row) for row in rows]
        return "\n".join(lines + (["(more rows: narrow the query)"] if cut else []))


class Join(McpAction):
    """ledger.join: one memory from ledger copies (utils/ledger/join.py)."""
    block, name, effect = "ledger", "join", WRITE
    summary = ("Join ledger copies (.db or .db.gz, as downloaded from the store's db/ folder) into one memory beside "
               "the ledger, each row once; read it with db_query and memory true")
    args_schema = {"type": "object", "properties": {"files": {"type": "array", "items": {"type": "string"}}},
                   "required": ["files"]}
    needs = ("ledger",)

    def run(self, ctx: ActionContext, args: dict[str, Any]) -> str:
        """One line per copy: rows taken, clashes, joined already, or why it was refused."""
        files = [str(f) for f in args.get("files") or [] if str(f).strip()]
        if not files:
            raise ActionError("name the copies to join: files, their paths on this machine")
        try:
            return "\n".join(join(ctx.ports["ledger"].path, files))
        except LedgerError as e:
            raise ActionError(str(e)) from e


class PlansSettle(McpAction):
    """ledger.plans_settle: the open desk plans, settled by their proof."""
    block, name, effect = "ledger", "plans_settle", WRITE
    summary = ("List the open desk plans and what proves their end; write: true ends the proven ones; drop: [plans] "
               "ends unproven plans of sessions that no longer run, after the user's Yes in a form")
    args_schema = {"type": "object", "properties": {"write": {"type": "boolean"}, "drop": {"type": "array"}},
                   "required": []}
    needs = ("plans",)

    def run(self, ctx: ActionContext, args: dict[str, Any]) -> str:
        """List the open desk plans and their proof, and end the proven ones (write) or drop unproven ones of dead
        sessions (drop) (utils/plan/life.settle); answer the list and what was done."""
        return settle(ctx.ports["plans"], bool(args.get("write")), args.get("drop"))


class UsageBackfill(McpAction):
    """ledger.usage_backfill: the token usage the transcripts hold and the ledger lacks."""
    block, name, effect = "ledger", "usage_backfill", WRITE
    summary = ("Report the token usage the transcripts on this machine hold and the ledger lacks; write: true records it "
               "once and seeds the list prices when there are none (the harness records usage by itself at each end "
               "of a turn; this is for sessions from before)")
    args_schema = {"type": "object", "properties": {"write": {"type": "boolean"}}, "required": []}
    needs = ("plans",)

    def run(self, ctx: ActionContext, args: dict[str, Any]) -> str:
        """Answer what the transcripts hold that the ledger lacks, and record it when write is true."""
        return ctx.ports["plans"].usage_backfill(bool(args.get("write")))


class Annotate(McpAction):
    """ledger.annotate: one judgment of the model about a span, a turn, a session or a plan."""
    block, name, effect = "ledger", "annotate", WRITE
    summary = ("Keep one judgment of a review: unit (span, turn, session or plan), ref (which one), name and identifier "
               "(the review it belongs to), with a label, a score and a one-line explanation; the row is marked as the "
               "model's and no gate reads it")
    args_schema = {"type": "object", "properties": {
        "unit": {"type": "string"}, "ref": {"type": "string"}, "name": {"type": "string"},
        "identifier": {"type": "string"}, "label": {"type": "string"}, "score": {"type": "number"},
        "explanation": {"type": "string"}}, "required": ["unit", "ref", "name", "identifier"]}
    needs = ("plans", "session")

    def run(self, ctx: ActionContext, args: dict[str, Any]) -> str:
        """Keep the judgment; ActionError when a field is missing or wrong (nothing is written then)."""
        problem = ctx.ports["plans"].annotate(ctx.ports["session"], args)
        if problem:
            raise ActionError(problem)
        return f"Kept: {args['name']} on {args['unit']} {args['ref']} (annotator LLM)."


class ChainCheck(McpAction):
    """ledger.chain_check: whether the ledger's hash chains are whole."""
    block, name, effect = "ledger", "chain_check", READ
    summary = ("Check the hash chains of the ledger's evidence (plans, commits, verify receipts, git audit, file grants, "
               "behaviours): each table's rows and whether its chain is whole, or the first row that breaks it")
    args_schema = {"type": "object", "properties": {}, "required": []}
    needs = ("plans",)

    def run(self, ctx: ActionContext, args: dict[str, Any]) -> str:
        """Answer one line per chained table, and whether every chain is whole."""
        report = ctx.ports["plans"].chains()
        lines = [f"{table}: {rows} row(s), " + ("whole" if row is None else f"BROKEN at row {row}")
                 for table, rows, row in report]
        broken = [table for table, _, row in report if row is not None]
        end = (f"{len(broken)} chain(s) broken: a row was changed after it was written. Tell the user."
               if broken else "Every chain is whole.")
        return "\n".join(lines + [end])


class Export(McpAction):
    """ledger.export: a whole copy of the ledger for the store, and the Drive call that uploads
    it."""
    block, name, effect = "ledger", "export", WRITE
    summary = ("Copy the whole ledger for the store outside this machine (same schema as every copy; it records and is "
               "named by ledger, number, session, time, reason and commit) into .harness-export/ of the working folder "
               "(or of the folder into) and say the one Google Drive call that uploads it, with a short name, into its "
               "folder of the project tree (project, plan, child); reason is one of "
               f"{', '.join(store.REASONS)}; refused with no store folder")
    args_schema = {"type": "object", "properties": {"folder": {"type": "string"}, "into": {"type": "string"},
                                                    "reason": {"type": "string"}}, "required": []}
    needs = ("ledger", "session", "store", "plans")

    def run(self, ctx: ActionContext, args: dict[str, Any]) -> str:
        """Copy the ledger into <into>/.harness-export/ for the store and answer the one Drive call that uploads it,
        with its short name, into its folder of the project tree (utils/ledger/copies.make).
        ActionError with no store folder, into not a folder, an unknown reason, or no ledger yet."""
        folder = str(args.get("folder") or ctx.ports["store"]() or "").strip()
        if not FOLDER_ID.match(folder):
            raise ActionError("no store folder: the environment variable HARNESS_DRIVE_FOLDER holds the id of the "
                              "Google Drive folder (or pass {folder: '<id>'}); ask the user for it")
        into = Path(str(args.get("into") or os.getcwd()))  # the Drive tool reads only from a session's own folders
        if not into.is_dir():
            raise ActionError(f"into is a folder of this session's working folder; {into} is not a folder")
        reason = str(args.get("reason") or store.REASONS[0])
        if reason not in store.REASONS:
            raise ActionError(f"reason is one of {', '.join(store.REASONS)}")
        port = ctx.ports["ledger"]
        if not port.path.is_file():
            raise ActionError("there is no ledger yet: nothing to export")
        try:  # one owner of a copy and its upload call (utils/ledger/copies.py)
            return copies.make(port, ctx.ports["session"](), reason, into, folder)
        except LedgerError as e:
            raise ActionError(str(e)) from e


class CostReport(McpAction):
    """ledger.cost_report: the MR cost page and the calls that publish it (utils/ledger/costs.py)."""
    block, name, effect = "ledger", "cost_report", WRITE
    summary = ("Read the repository's merged pull requests from GitHub (kept once each as mr.merged notes; repo: owner/name, "
               "else the origin of into) and write the MR cost page (one row per merged MR, and one for turns tied to no "
               "plan: mode, parent and child tokens, tool calls, USD at list prices; filter, sort, total; behind the "
               "artifact's password gate, assets/gate.js) into .harness-export/report/index.html of the working folder (or of into), and say the calls "
               "that publish it (slug: an artifact to update, never kept in a file); copies: {plan/child: {tokens, "
               "toolCalls}} (97/copyfill) gives a child's usage once, kept in the ledger, for a child whose handback "
               "has no Usage line; needs no plan")
    args_schema = {"type": "object", "properties": {"into": {"type": "string"}, "copies": {"type": "object"},
                                  "slug": {"type": "string"}, "repo": {"type": "string"}},
                   "required": []}
    needs = ("ledger", "github")

    def run(self, ctx: ActionContext, args: dict[str, Any]) -> str:
        """Keep the copies given, read the repository's merged pull requests from GitHub (kept once each as mr.merged
        notes; repo names it, else the origin of into), read the rows from the ledger, write the page and answer the
        publish calls. A GitHub that cannot be read is said, and the page is made from the ledger.
        ActionError when into is not a folder or there is no ledger yet."""
        into = Path(str(args.get("into") or os.getcwd()))
        if not into.is_dir():
            raise ActionError(f"into is a folder of this session's working folder; {into} is not a folder")
        port = ctx.ports["ledger"]
        if not port.path.is_file():
            raise ActionError("there is no ledger yet: nothing to report")
        kept = costs.keep_copies(port, args.get("copies"))
        imported: list[str] = []
        try:
            repo = str(args.get("repo") or "").strip() or repo_of(origin_of(str(into)))
            imported = costs.import_merged(port, repo, ctx.ports["github"])
        except GitHubError as e:
            problem = f"GitHub's merged pull requests were not read ({e}); the page has the ledger's."
        else:
            problem = ""
        rows = costs.report(port)
        page = costpage.write_page(rows, into)
        given = args.get("copies")
        lost = [str(k) for k in (given if isinstance(given, dict) else []) if costs.copy_key(port, k) is None]
        return (costpage.publish_words(page, rows, str(args.get("slug") or ""))
                + (f"\nMerged pull requests kept from GitHub: {', '.join('#' + n for n in imported)}." if imported else "")
                + (f"\n{problem}" if problem else "")
                + (f"\nCopies kept for: {', '.join(kept)}." if kept else "")
                + (f"\nNot kept (name the plan, like 97/name): {', '.join(lost)}." if lost else ""))


class StoreStatus(McpAction):
    """ledger.store_status: what the store holds and what is in no copy yet."""
    block, name, effect = "ledger", "store_status", READ
    summary = ("The store as this ledger knows it: whether a folder is set, the ledger's id, the newest copy made, the "
               "newest copy the store holds, and the work that is in no copy yet")
    needs = ("ledger",)

    def run(self, ctx: ActionContext, args: dict[str, Any]) -> str:
        """Answer the store as this ledger knows it (utils/ledger/store.status)."""
        return store.status(ctx.ports["ledger"])
