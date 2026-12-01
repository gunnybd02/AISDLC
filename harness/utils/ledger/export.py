"""Export: a whole copy of the ledger, to hand to a store outside the machine (a cloud machine's ledger is lost with
it). The copy is made with SQLite's own backup, so a ledger in use copies whole; it is kept only when its schema is
exactly the one schema.sql gives, so every copy a store holds reads the same way. Its name and its record inside the
ledger are the store's (store.py): <session>__<ledger>-<number>__<UTC time>__<reason>__<newest commit>__s<schema>.db.
Copies with the same last part have the same schema. An older copy of the same session in the folder is taken away.
The file uploaded is that copy xz-packed, <name>.db.xz: one Drive connector call carries about 3 MB of file, and the
ledger grows past that; a xz copy still over MOST bytes is refused with its size.

The copy goes to <the session's working folder>/.harness-export/: the Drive tool reads a file by reference only from
the folders a session works in (a temp folder is refused). The folder ignores itself for git (its own .gitignore), so
a copy is never committed with the work."""
from __future__ import annotations

import lzma
import hashlib
import re
import shutil
import sqlite3
from pathlib import Path
from typing import Any

from harness.utils.ledger.db import LedgerError, fingerprint, pinned
from harness.utils.ledger.store import session_part
from harness.utils.shapes import ExportCopy, StoreRecord

FOLDER_ID = re.compile(r"^[A-Za-z0-9_-]{10,}$")
MIME = "application/x-xz"
FOLDER = ".harness-export"
GZ = ".xz"
MOST = 3_000_000  # bytes of a gzipped copy one Drive connector call carries (its limit is about 3.1 MB of files)
WINDOW = 20  # the newest turns the user typed, per session, that every slice keeps with their replies (plan 212)
FLOOR = ("CREATE TEMP TABLE floor AS SELECT sid, MIN(n) AS n FROM (SELECT sid, n, ROW_NUMBER() OVER (PARTITION BY sid "
         f"ORDER BY n DESC) AS r FROM pl_prompts WHERE from_peer = 0) WHERE r <= {WINDOW} GROUP BY sid")
RESUME_SET = {  # rows every slice keeps, however old: one copy is enough for sessions.resume (plan 212)
    "pl_notes": "kind LIKE 'store.%' OR kind LIKE 'user.%'",  # the copies' records, and the user's standing rules
    "pl_prompts": "n >= (SELECT f.n FROM temp.floor AS f WHERE f.sid = pl_prompts.sid)",
    "pl_replies": "n >= (SELECT f.n FROM temp.floor AS f WHERE f.sid = pl_replies.sid)",
    "pl_tickets": "seq = (SELECT MAX(t.seq) FROM pl_tickets AS t WHERE t.sid = pl_tickets.sid)",  # its newest ticket
    "pl_session_meta": "1"}


def sliced(con: sqlite3.Connection, since: int) -> None:
    """Keep in a copy only the rows from since on: in each table that has an at column, rows older than since go, but
    the resume set (RESUME_SET: the store's own notes and the user's rules, the last WINDOW turns the user typed of each
    session with my replies, each session's newest ticket and its model); tables with no at column stay whole.
    The schema is not touched, so the copy is still a ledger copy; join merges slices back, each row once.

    Args:
        con: the copy, open.
        since: the time in ms the slice starts at.
    """
    names = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'")]
    con.execute(FLOOR)
    for table in names:
        if "at" not in [r[1] for r in con.execute(f'PRAGMA table_info("{table}")')]:
            continue
        keep = f" AND NOT COALESCE(({RESUME_SET[table]}), 0)" if table in RESUME_SET else ""
        con.execute(f'DELETE FROM "{table}" WHERE at < ?{keep}', (since,))
    con.execute("DROP TABLE temp.floor")
    con.commit()
    con.execute("VACUUM")


def snapshot(db_path: str | Path, out_dir: str | Path, record: StoreRecord, since: int = 0) -> ExportCopy:
    """{path, title, sha256, size} of a new gzipped copy of the ledger db_path in out_dir, named by the store's record
    {title, session} with .gz; LedgerError when there is no ledger, the copy's schema is not the pinned one, or the
    gzipped copy is over MOST bytes (the copy is then taken away).

    Args:
        db_path: the live ledger's file.
        out_dir: the folder the copy goes to (made, with a .gitignore of "*", when missing).
        record: the store's record of the copy (store.begin); its title and session are read.
        since: when given (ms), the copy is a slice: only the rows from since on (sliced); 0 copies the whole ledger.

    Returns:
        The copy (ExportCopy): title <record title>.gz, the hash and size of the gz file; an older copy of the same
        session in out_dir is taken away.

    Raises:
        LedgerError: there is no ledger, it cannot be copied, its schema is not the pinned one, or it is too big.
    """
    db_path, out_dir = Path(db_path), Path(out_dir)
    if not db_path.is_file():
        raise LedgerError("there is no ledger yet: nothing to export")
    out_dir.mkdir(parents=True, exist_ok=True)
    if not (out_dir / ".gitignore").exists():
        (out_dir / ".gitignore").write_text("*\n", encoding="utf-8")  # git never sees a copy
    session = session_part(record.get("session"))
    work = out_dir / f"{session}.copying"
    work.unlink(missing_ok=True)
    src = sqlite3.connect(f"{db_path.resolve().as_uri()}?mode=ro", uri=True)
    dst, same = sqlite3.connect(work), False
    try:
        src.backup(dst)
        if since:
            sliced(dst, since)
        same = fingerprint(dst) == pinned()
    except sqlite3.Error as e:
        raise LedgerError(f"the ledger could not be copied ({type(e).__name__}: {e})") from e
    finally:
        dst.close()
        src.close()
        if not same:
            work.unlink(missing_ok=True)
    if not same:
        raise LedgerError("the ledger's schema is not the harness's (schema.sql): it is not exported")
    for old in [*out_dir.glob(f"{session}__*.db"), *out_dir.glob(f"{session}__*.db{GZ}"), *out_dir.glob(f"{session}__*.db.gz")]:
        old.unlink()
    path = out_dir / (record["title"] + GZ)
    try:
        with open(work, "rb") as raw, lzma.open(path, "wb", preset=9) as packed:
            shutil.copyfileobj(raw, packed)
    finally:
        work.unlink(missing_ok=True)
    data = path.read_bytes()
    if len(data) > MOST:
        path.unlink()
        raise LedgerError(f"the copy is {len(data)} bytes packed (xz), over the {MOST} one Drive call carries: it is not "
                          "uploaded; tell the user")
    return {"path": path.resolve().as_posix(), "title": path.name, "sha256": hashlib.sha256(data).hexdigest(),
            "size": len(data)}


def kept_call(copy: ExportCopy, parent: str | dict[str, list[str]]) -> dict[str, Any]:
    """The whole create_file call that uploads a copy, as the harness keeps it (utils/forge/fill.py): the copy's title,
    xz, no conversion, its sha256 reference, and parentId: the folder's Drive id, or {"storePath": [...]} for the
    store folder the path names (the harness puts its id in when Drive's answer records it).

    Args:
        copy: the copy snapshot() made; its title is the name it gets in Drive.
        parent: a folder's Drive id given by hand, or {"storePath": the path's names from the store folder down}.

    Returns:
        The call's input.
    """
    return {"title": copy["title"], "parentId": parent, "contentMimeType": MIME, "disableConversionToGoogleType": True,
            "base64Content": f"sha256:{copy['sha256']}:{copy['path']}"}


def upload_call(copy: ExportCopy, folder: str, place: tuple[str, str] | None = None, tag: str = "",
                dest: str = "") -> str:
    """The words of the one Drive call that uploads a copy into its folder of the project tree (a file reference: the
    app reads the file); when that folder is not known yet, first the calls that find or make it.

    Args:
        copy: the copy snapshot() made, its title the name it gets in Drive.
        folder: the store folder's Drive id, or a folder given by hand.
        place: (the words that find or make its folder, "" when known; the folder's id or the placeholder for it)
            (layout.path_words); None to upload into folder itself (a folder given by hand).
        tag: the fill tag of the call the harness kept for this copy (kept_call); "" for the whole call said here.
        dest: the store folder the copy goes to, as a path of names, for the words with a tag; "" when not known.

    Returns:
        The text for the model: the create_file arguments to send, and what to do when it cannot.
    """
    first, parent = ((place[0] + "\n" if place[0] else ""), place[1]) if place else ("", folder)
    head = f"Exported the ledger: {copy['title']} ({copy['size']} bytes).\n" + first
    tail = ("The store only grows: never change, move or trash a file in it. With no Google Drive tool in this "
            "session, tell the user the copy was not uploaded. If Drive answers that the file cannot be sent by "
            "reference, export again with {into: '<a folder inside this session's working folder>'}.")
    if tag:  # the harness keeps the whole call: the model sends only the tag, and reads here what it sends (plan 219)
        where = f", folder {dest}" if dest else ""
        return (head + "Upload it now, once, with the Google Drive tool create_file, exactly this call (one value, the "
                f"fill tag):\n  title: {tag}\n"
                f"What it sends: the file {copy['path']} (this session's own record: you can read it first), as "
                f"{copy['title']}, into the user's own Drive store{where}. The harness's hook puts that whole call in "
                "the tag's place.\n" + tail)
    return (head + "Upload it now, once, with the Google Drive tool create_file, exactly:\n"
            f"  title: {copy['title']}\n  parentId: {parent}\n"
            f"  contentMimeType: {MIME}\n"
            f"  disableConversionToGoogleType: true\n"
            f"  base64Content: sha256:{copy['sha256']}:{copy['path']}\n" + tail)
