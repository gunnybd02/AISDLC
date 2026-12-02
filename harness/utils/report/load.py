"""Load: the store's ledger copies come into the memory with only the Drive calls the harness names. Harness
code cannot call Drive, so each answer names the next calls, and the hook does the rest:
1. no fresh listing of the store (storeplans.listing, read within FRESH_MS): the first page of the listing search; the
   hook keeps each page's copies and names the next page's call (storeplans.seen), until it says the listing is done;
2. listed: up to BATCH downloads of the copies the memory lacks (join.drive_ids), each expected (fetch.expect), so the
   hook joins each download into the memory and keeps its Drive id; this session's own session and plan copies are
   left out, its ledger holds their rows; a child's copy is always loaded, it is another ledger's, and so is a copy
   named the long way from before short names (plan 230: the join takes each row once);
3. none left: done, with the counts, and analyze named.
A copy whose join failed keeps no Drive id, so the next call names it again.
With the user's store script set up (storescript), load does steps 1 and 2 itself, with no Drive call by the model:
one script listing, then up to BATCH copies read and joined per call. When the script cannot list or read, load
says why and names the Drive calls above."""
from __future__ import annotations

import json
import time
from pathlib import Path

from harness.utils.ledger import fetch, join, store, storeplans, storescript
from harness.utils.shapes import PlanStore

BATCH = 25  # downloads one answer names: the model sends them in one message, the hook joins them in turn
WHO = "the store"  # the name an expected copy of a load is kept under (fetch.expect)
OWN = ("session-", "plan-", "parent-")  # the copies of a ledger's own: a child's copy is another ledger's


class LoadError(Exception):
    """There is no store to load from."""


def own_copies(port: PlanStore) -> set[str]:
    """The Drive ids of this ledger's own copies: its session and plan copies in the folders it found or made.

    Args:
        port: the ledger port.

    Returns:
        The ids; a child's copy is never one, even in a plan folder this ledger made.
    """
    mine = storeplans.own_folders(port)
    return {c["id"] for c in storeplans.copies(port) if c["parent"] in mine and c["title"].startswith(OWN)}


def search_words(token: str) -> list[str]:
    """The words of a listing still to read: its first page, or the next one.

    Args:
        token: the next page token the newest listing holds; "" to start a listing.

    Returns:
        The words and the call.
    """
    if token:
        return ["The store listing is not done: make its next page's Google Drive call as given. The hook names each "
                "next page and says when the listing is done; then make this load call again.",
                storeplans.load_call(token)]
    return ["Step 1, list the store: make this Google Drive call as given. The hook keeps every copy each page shows and "
            "names the next page's call; when it says the listing is done, make this load call again.",
            storeplans.load_call()]


def step(port: PlanStore) -> list[str]:
    """The next calls of a load: the listing, then the downloads the memory lacks, then done.

    Args:
        port: the ledger port.

    Returns:
        The words for the model, a call per line.

    Raises:
        LoadError: the store's folder is not set.
    """
    if not store.folder():
        raise LoadError(f"the store's folder is not set ({store.ENV}): there is no store to load from")
    said: list[str] = []
    if storescript.ready():
        try:
            return scripted(port)
        except storescript.ScriptError as e:
            said = [storescript.why(e)]
    listed = storeplans.listing(port, int(time.time() * 1000) - storeplans.FRESH_MS)
    if listed is None or listed["next"]:
        return said + search_words(listed["next"] if listed else "")
    kept, left, own = missing(port)
    if not left:
        return said + [done(kept, own)]
    batch = left[:BATCH]
    fetch.expect(Path(port.path).parent, [{"fileId": c["id"], "child": WHO, "title": c["title"]} for c in batch])
    return said + [f"Step 2, load: {len(batch)} of the {len(left)} copies the memory lacks ({len(own)} of this "
                   "session's own left out). Make these Google Drive calls all in one message: the hook joins each into "
                   "the memory and shows you one line, never the bytes. Then make this load call again."] + [
        f"download_file_content {json.dumps({'fileId': c['id']})} ({c['title']})" for c in batch]


def missing(port: PlanStore) -> tuple[list[dict[str, str]], list[dict[str, str]], set[str]]:
    """The copies the listing kept, those the memory lacks (this session's own left out), and its own copies' ids."""
    kept, have, own = storeplans.copies(port, old=True), join.drive_ids(port.path), own_copies(port)
    return kept, [c for c in kept if c["id"] not in have and c["id"] not in own], own


def done(kept: list[dict[str, str]], own: set[str]) -> str:
    """The line of a load with nothing left."""
    return (f"Loaded: the memory holds every copy the store showed ({len(kept) - len(own)} copies; {len(own)} of this "
            "session's own left out, its ledger holds their rows). Next: run('report', 'analyze', {}) writes the page "
            "and answers the core results.")


def scripted(port: PlanStore) -> list[str]:
    """Steps 1 and 2 through the user's store script: when no fresh listing is kept, list and stop (a listing takes up
    to minutes); else read and join up to BATCH copies the memory lacks.

    Raises:
        storescript.ScriptError: the script could not list, or read none of the copies it was asked for.
    """
    listed = storeplans.listing(port, int(time.time() * 1000) - storeplans.FRESH_MS)
    if listed is None or listed["next"]:
        shown, new = storescript.listing(port, "")
        left = len(missing(port)[1])
        return [f"Listed through the store script: {shown} copies ({new} not known before), {left} the memory lacks. "
                + ("Make this load call again: it reads them." if left else "Make this load call again.")]
    kept, left, own = missing(port)
    if not left:
        return [done(kept, own)]
    lines = storescript.fetch(port, left[:BATCH])
    if lines and all(": not read (" in x for x in lines):
        raise storescript.ScriptError(lines[0].split(": not read (", 1)[1].rstrip(")"))
    still = len(missing(port)[1])
    if still >= len(left):
        return [f"Loaded through the store script: none of {len(lines)} copies joined, so the load stops here (the "
                "lines say why); run('report', 'analyze', {}) reads what the memory holds."] + lines
    head = (f"Loaded through the store script: {len(lines)} of the {len(left)} copies the memory lacked, no Drive "
            f"call needed. {still} left: make this load call again." if still else
            f"Loaded through the store script: {len(lines)} copies, none left. " + done(kept, own))
    return [head] + lines
