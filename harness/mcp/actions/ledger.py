"""ledger: the one way the model reads the harness's data. The shell, Read, Grep and Glob never open state/
(read.state); a query here is one read-only SELECT, and the transcript tables (tx_*) stay out of it. export makes a
whole copy for a store outside the machine (utils/ledger/export.py) and says the one Drive call that uploads it: the
harness cannot call Drive itself, the model does."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from harness.utils.contracts import READ, WRITE, ActionContext, ActionError, McpAction
from harness.utils.ledger import auto, copies, fetch, pace, store
from harness.utils.ledger.export import FOLDER_ID
from harness.utils.plan.life import settle
from harness.utils.ledger.db import LedgerError, query
from harness.utils.ledger.join import join, memory_of

ACTIONS = [("ledger.db_query", "DbQuery"), ("ledger.join", "Join"), ("ledger.plans_settle", "PlansSettle"), ("ledger.export", "Export"),
           ("ledger.store_status", "StoreStatus"), ("ledger.usage_backfill", "UsageBackfill"),
           ("ledger.annotate", "Annotate"), ("ledger.chain_check", "ChainCheck"), ("ledger.rejoin", "Rejoin"),
           ("ledger.store_every", "StoreEvery")]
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
    summary = ("Join ledger copies (.db, .db.xz or .db.gz, as downloaded from the store's db/ folder) into one memory beside "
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


class Rejoin(McpAction):
    """ledger.rejoin: the memory started again from the store's copies (utils/ledger/fetch.rebuild)."""
    block, name, effect = "ledger", "rejoin", WRITE
    summary = ("Start the memory again from the store's ledger copies: the old memory is kept aside beside the ledger, "
               "each copy named (files: [{fileId, title}], from a Drive search of the store) is expected, and the answer "
               "gives one download call each; the hook joins each download into the fresh memory")
    args_schema = {"type": "object", "properties": {"files": {"type": "array", "items": {"type": "object"}}},
                   "required": ["files"]}
    needs = ("ledger",)

    def run(self, ctx: ActionContext, args: dict[str, Any]) -> str:
        """The old memory set aside and the download calls; ActionError for no copies or one with no fileId."""
        items = [i for i in args.get("files") or [] if isinstance(i, dict)]
        if not items:
            raise ActionError("name the copies to join again: files [{fileId, title}], from a Drive search of the store")
        if any(not str(i.get("fileId") or "").strip() for i in items):
            raise ActionError("each copy needs its Drive fileId, as the store search answered it")
        path = Path(ctx.ports["ledger"].path)
        return "\n".join(fetch.rebuild(path.parent, path, items))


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


class StoreStatus(McpAction):
    """ledger.store_status: what the store holds and what is in no copy yet."""
    block, name, effect = "ledger", "store_status", READ
    summary = ("The store as this ledger knows it: whether a folder is set, the ledger's id, the newest copy made, the "
               "newest copy the store holds, the work that is in no copy yet, and how often a turn's end asks for the "
               "backup")
    needs = ("ledger",)

    def run(self, ctx: ActionContext, args: dict[str, Any]) -> str:
        """Answer the store as this ledger knows it (utils/ledger/store.status), the backup's pace (pace.status) and
        whether the harness's own upload is set up (auto.status)."""
        return "\n".join([store.status(ctx.ports["ledger"]), pace.status(ctx.ports["ledger"]), auto.status()])


class StoreEvery(McpAction):
    """ledger.store_every: how often a turn's end asks for the backup, on this machine (plan 219)."""
    block, name, effect = "ledger", "store_every", WRITE
    summary = ("Set how often a turn's end asks for the ledger's backup on this machine, from now: turns is the typed "
               "turns between two backups (1 to 100; 1 is every turn); the environment's HARNESS_STORE_EVERY is the "
               "setting of new sessions; a session's first copy, a plan's close and ledger.export are still at once")
    args_schema = {"type": "object", "properties": {
        "turns": {"type": "integer", "description": "typed turns between two backups, 1 to 100"}}, "required": ["turns"]}
    needs = ("ledger", "session")

    def run(self, ctx: ActionContext, args: dict[str, Any]) -> str:
        """Keep the setting (utils/ledger/pace.keep) and answer the pace in force. ActionError for a bad number."""
        try:
            pace.keep(ctx.ports["ledger"], ctx.ports["session"]() or "", args.get("turns"))
        except ValueError as e:
            raise ActionError(str(e)) from e
        return pace.status(ctx.ports["ledger"])
