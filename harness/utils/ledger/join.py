"""Join: one memory from many ledger copies (docs/system.md section 9, part 7). Each session's ledger records itself and
its copies go to Drive db/ (export.py); join takes copies (gzipped or plain, as downloaded) and merges their rows into
MEMORY, a database of the same schema beside the ledger, never the ledger itself:

- a copy of the pinned schema (schema.sql) is joined as it is; a copy of an older schema version is upgraded first, on a
  scratch copy of it (the copy itself is never changed); a copy of no version is refused, so every row reads the same way;
- a row is taken once, by its uid where its table has one, else by its primary key, else by its whole value; a row
  whose key another copy's row already holds is counted as a clash, never written over;
- the transcripts (tx_*) are not joined: no query reads them;
- every ledger numbers its plans from 1: a copy's plan (rec_plans) of a new uid gets a memory id of its own, a held uid
  keeps its id, and every integer plan_id of the copy's rows is read through that map (PLAN_IDS, per source ledger, so
  a later slice whose plan row is not in it maps the same way; plan 179: the second child's plan was a clash);
- COPIES, a table of the memory only, keeps each joined copy (name, sha256, rows taken, when);
- DRIVE, a table of the memory only, keeps the Drive id and title of each store copy a download put in it (plan 229:
  report.load names only the copies the memory lacks).
ledger db_query with memory true reads it, read only, as it reads the ledger."""
from __future__ import annotations

import gzip
import lzma
import hashlib
import os
import shutil
import sqlite3
import tempfile
import time
from pathlib import Path

from harness.utils.ledger.db import HIDDEN, LedgerError, fingerprint, latest, pinned, statements, version_of

MEMORY = "memory.db"
COPIES = "mem_copies"
PLAN_IDS = "mem_plan_ids"  # the memory's own: (source ledger, its plan id) -> the plan's id in the memory
PLANS = "rec_plans"
LEDGER_NOTE = "store.ledger"  # utils/ledger/store.LEDGER: the note that names a copy's source ledger (slices keep it)


WAIT = 60  # seconds a join waits for another join's write lock on the memory (plan 191)


def memory_of(ledger: str | Path) -> Path:
    """The memory's file: MEMORY beside the ledger."""
    return Path(ledger).with_name(MEMORY)


CREATE_COPIES = (f"CREATE TABLE {COPIES} (name TEXT, sha256 TEXT PRIMARY KEY, rows INTEGER, clashes INTEGER, "
                 "at INTEGER)")
CREATE_PLAN_IDS = (f"CREATE TABLE IF NOT EXISTS {PLAN_IDS} (ledger TEXT, old INTEGER, new INTEGER, "
                   "PRIMARY KEY (ledger, old))")
DRIVE = "mem_drive"  # the memory's own: the store copies it holds, by Drive id (plan 229)
CREATE_DRIVE = f"CREATE TABLE IF NOT EXISTS {DRIVE} (file_id TEXT PRIMARY KEY, title TEXT, at INTEGER)"


def opened(memory: Path) -> sqlite3.Connection:
    """The memory, made with the pinned schema, COPIES, PLAN_IDS and DRIVE the first time; an older memory is upgraded
    first, and a memory made before PLAN_IDS or DRIVE gets them."""
    fresh = not memory.is_file()
    if not fresh:
        raised(memory)
    con = sqlite3.connect(memory, timeout=WAIT)
    if fresh:
        for sql in statements():
            con.execute(sql)
        con.execute(CREATE_COPIES)
    con.execute(CREATE_PLAN_IDS)
    con.execute(CREATE_DRIVE)
    con.commit()
    return con


def took(line: str) -> bool:
    """Whether a join's line says the copy is in the memory: its rows taken now, or joined before.

    Args:
        line: one line join gave.

    Returns:
        True for "<name>: N rows taken..." and "<name>: joined already"; False for a refusal or a missing file.
    """
    return " rows taken" in line or line.endswith(": joined already")


def keep_drive(ledger: str | Path, file_id: str, title: str) -> None:
    """Keep that a store copy is in the memory, by its Drive id, once.

    Args:
        ledger: the ledger's file (the memory is beside it).
        file_id: the copy's Drive id.
        title: its name in the store.
    """
    con = opened(memory_of(ledger))
    try:
        con.execute(f"INSERT OR IGNORE INTO {DRIVE} (file_id, title, at) VALUES (?, ?, ?)",
                    (file_id, title, int(time.time() * 1000)))
        con.commit()
    finally:
        con.close()


def drive_ids(ledger: str | Path) -> set[str]:
    """The Drive ids of the store copies the memory holds, read only.

    Args:
        ledger: the ledger's file (the memory is beside it).

    Returns:
        The ids; empty with no memory, or a memory made before DRIVE.
    """
    memory = memory_of(ledger)
    if not memory.is_file():
        return set()
    con = sqlite3.connect(f"{memory.resolve().as_uri()}?mode=ro", uri=True, timeout=WAIT)
    try:
        return {r[0] for r in con.execute(f"SELECT file_id FROM {DRIVE}")}
    except sqlite3.OperationalError:
        return set()
    finally:
        con.close()


def raised(memory: Path) -> None:
    """Bring an older memory to the pinned schema through the one door (upgrade.upgrade), its rows and copies kept.

    The door needs a ledger of exactly an older version, and COPIES is the memory's own table: the work is done on a
    scratch copy of the file (COPIES set aside, then put back) that replaces the memory only when it is whole, so a
    fault leaves the memory as it was. A memory of no version is left as it is.
    """
    with tempfile.TemporaryDirectory() as folder:
        scratch = Path(folder) / MEMORY
        shutil.copyfile(memory, scratch)
        work = sqlite3.connect(scratch, isolation_level=None)
        try:
            held = work.execute(f"SELECT name, sha256, rows, clashes, at FROM {COPIES}").fetchall()
            work.execute(f"DROP TABLE {COPIES}")
            ids = work.execute(f"SELECT ledger, old, new FROM {PLAN_IDS}").fetchall() if work.execute(
                "SELECT 1 FROM sqlite_master WHERE name = ?", (PLAN_IDS,)).fetchone() else []
            work.execute(f"DROP TABLE IF EXISTS {PLAN_IDS}")
            drive = work.execute(f"SELECT file_id, title, at FROM {DRIVE}").fetchall() if work.execute(
                "SELECT 1 FROM sqlite_master WHERE name = ?", (DRIVE,)).fetchone() else []
            work.execute(f"DROP TABLE IF EXISTS {DRIVE}")  # the memory's own, as PLAN_IDS (plan 229)
            if not 0 < version_of(work) < latest():
                return
            from harness.utils.ledger.upgrade import upgrade
            before = {r[0] for r in work.execute("SELECT uid FROM pl_logs")}
            upgrade(work)
            for (uid,) in work.execute("SELECT uid FROM pl_logs").fetchall():
                if uid not in before:
                    work.execute("DELETE FROM pl_logs WHERE uid = ?", (uid,))  # the memory holds copies' rows only
            work.execute(CREATE_COPIES)
            work.executemany(f"INSERT INTO {COPIES} VALUES (?, ?, ?, ?, ?)", held)
            work.execute(CREATE_PLAN_IDS)
            work.executemany(f"INSERT INTO {PLAN_IDS} VALUES (?, ?, ?)", ids)
            work.execute(CREATE_DRIVE)
            work.executemany(f"INSERT INTO {DRIVE} VALUES (?, ?, ?)", drive)
        except sqlite3.Error:
            return  # not a memory this code can raise: it stays as it is
        finally:
            work.close()
        os.replace(scratch, memory)


GZIP = b"\x1f\x8b"  # the first two bytes of every gzip file
XZ = b"\xfd7zXZ\x00"  # the first six bytes of every xz file


def plain_copy(path: Path, folder: Path) -> Path:
    """The copy as an SQLite file: a gzipped copy is unpacked into folder. Gzip is known by its first bytes, not its
    name: Drive saves a download as .bin (live run 6)."""
    with open(path, "rb") as head:
        first = head.read(6)
    if first[:2] == GZIP:
        opener = gzip.open
    elif first == XZ:
        opener = lzma.open
    else:
        return path
    out = folder / (path.name.removesuffix(".gz").removesuffix(".xz").removesuffix(".bin") + ".plain.db")
    with opener(path, "rb") as packed, open(out, "wb") as raw:
        shutil.copyfileobj(packed, raw)
    return out


def tables(con: sqlite3.Connection, schema: str = "main") -> dict[str, list[tuple[str, int]]]:
    """{table: [(column, pk position)]} of a database, the transcripts and SQLite's own tables left out."""
    names = [r[0] for r in con.execute(f"SELECT name FROM {schema}.sqlite_master WHERE type = 'table'")]
    return {t: [(r[1], r[5]) for r in con.execute(f"PRAGMA {schema}.table_info({t})")]
            for t in names if not t.startswith(HIDDEN) and not t.startswith("sqlite_")}


def plan_tables(con: sqlite3.Connection) -> set[str]:
    """The copy's tables with an integer plan_id column (a plan's id in rec_plans; pl_plan_events' text plan_id is a
    desk id and is not one)."""
    names = [r[0] for r in con.execute("SELECT name FROM copy.sqlite_master WHERE type = 'table'")]
    return {t for t in names if t != PLANS and any(r[1] == "plan_id" and str(r[2]).upper() == "INTEGER"
                                                    for r in con.execute(f'PRAGMA copy.table_info("{t}")'))}


def plan_map(con: sqlite3.Connection, ledger: str) -> int:
    """Give each of the copy's plans its memory id: a held uid keeps the id it has, a plan of no uid that this source
    ledger's earlier copy brought keeps that one, any other gets a new id. The map of the source ledger, kept in
    PLAN_IDS, is put in temp.plan_map for take().

    Args:
        con: the memory, with the copy attached as copy.
        ledger: the copy's source ledger (its store.ledger note).

    Returns:
        The plan rows taken (new to the memory).
    """
    con.execute("CREATE TEMP TABLE IF NOT EXISTS plan_map (old INTEGER PRIMARY KEY, new INTEGER)")
    con.execute("DELETE FROM temp.plan_map")
    columns = [c for c, _ in tables(con, "copy").get(PLANS, []) if c != "id"]
    taken = 0
    if columns:
        quoted = ", ".join(f'"{c}"' for c in columns)
        for row in con.execute(f"SELECT id, {quoted} FROM copy.{PLANS} ORDER BY id").fetchall():
            old, values = row[0], dict(zip(columns, row[1:]))
            held = (con.execute(f"SELECT id FROM main.{PLANS} WHERE uid = ?", (values["uid"],)).fetchone()
                    if values.get("uid") else
                    con.execute(f"SELECT new FROM {PLAN_IDS} WHERE ledger = ? AND old = ?", (ledger, old)).fetchone())
            if held:
                new = held[0]
            else:
                new = con.execute(f"INSERT INTO main.{PLANS} ({quoted}) VALUES ({', '.join('?' for _ in columns)})",
                                  tuple(values.values())).lastrowid
                taken += 1
            con.execute(f"INSERT OR REPLACE INTO {PLAN_IDS} (ledger, old, new) VALUES (?, ?, ?)", (ledger, old, new))
    con.execute(f"INSERT INTO temp.plan_map SELECT old, new FROM {PLAN_IDS} WHERE ledger = ?", (ledger,))
    return taken


def ledger_of(con: sqlite3.Connection, sha: str) -> str:
    """The copy's source ledger: its store.ledger note (every export writes one, every slice keeps it); a copy of none
    is a ledger of its own."""
    row = con.execute("SELECT key FROM copy.pl_notes WHERE kind = ? ORDER BY at, rowid LIMIT 1", (LEDGER_NOTE,)).fetchone()
    return str(row[0]) if row and row[0] else f"copy-{sha[:12]}"


def take(con: sqlite3.Connection, table: str, columns: list[tuple[str, int]], mapped: bool = False) -> tuple[int, int]:
    """Copy the rows of copy.<table> the memory does not hold yet; with mapped, its plan_id is read through
    temp.plan_map (an id the map lacks, as 0, stays as it is). Returns (rows taken, clashes)."""
    names = ", ".join(f'"{c}"' for c, _ in columns)

    def value(c: str) -> str:
        """The copy's value of a column as the memory takes it."""
        return (f'COALESCE((SELECT p.new FROM temp.plan_map AS p WHERE p.old = c."{c}"), c."{c}")'
                if mapped and c == "plan_id" else f'c."{c}"')
    picked = ", ".join(value(c) for c, _ in columns)
    keys = [c for c, pk in sorted(columns, key=lambda c: c[1]) if pk]
    if "uid" in [c for c, _ in columns]:
        new = f'FROM copy."{table}" AS c WHERE c.uid IS NULL OR c.uid NOT IN (SELECT uid FROM main."{table}" ' \
              'WHERE uid IS NOT NULL)'
    elif keys:
        match = " AND ".join(f'm."{k}" IS {value(k)}' for k in keys)
        new = f'FROM copy."{table}" AS c WHERE NOT EXISTS (SELECT 1 FROM main."{table}" AS m WHERE {match})'
    else:
        before = con.execute(f'SELECT count(*) FROM main."{table}"').fetchone()[0]
        con.execute(f'INSERT INTO main."{table}" ({names}) SELECT {picked} FROM copy."{table}" AS c '
                    f'EXCEPT SELECT {names} FROM main."{table}"')
        return con.execute(f'SELECT count(*) FROM main."{table}"').fetchone()[0] - before, 0
    wanted = con.execute(f"SELECT count(*) {new}").fetchone()[0]
    before = con.execute(f'SELECT count(*) FROM main."{table}"').fetchone()[0]
    con.execute(f'INSERT OR IGNORE INTO main."{table}" ({names}) SELECT {picked} {new}')
    taken = con.execute(f'SELECT count(*) FROM main."{table}"').fetchone()[0] - before
    return taken, wanted - taken


def current(source: Path, folder: Path) -> Path:
    """The copy at the latest schema version: itself, or an upgraded scratch copy of it in folder when it is older.

    The upgrade (upgrade.py) runs on the scratch copy only; its own log row is taken out again, so the memory gets the
    copy's rows and no more. A copy of no version comes back as it is (the caller refuses it)."""
    check = sqlite3.connect(f"{source.resolve().as_uri()}?mode=ro", uri=True)
    try:
        found = version_of(check)
    finally:
        check.close()
    if not found or found >= latest():
        return source
    from harness.utils.ledger.upgrade import upgrade
    scratch = folder / f"{source.stem}.v{latest()}.db"
    shutil.copyfile(source, scratch)
    con = sqlite3.connect(scratch, isolation_level=None)
    try:
        before = {r[0] for r in con.execute("SELECT uid FROM pl_logs")}
        upgrade(con)
        for (uid,) in con.execute("SELECT uid FROM pl_logs").fetchall():
            if uid not in before:
                con.execute("DELETE FROM pl_logs WHERE uid = ?", (uid,))
    finally:
        con.close()
    return scratch


def join(ledger: str | Path, files: list[str]) -> list[str]:
    """Merge each copy into the memory beside the ledger.

    Args:
        ledger: the ledger's file (the memory goes beside it).
        files: the copies, as downloaded (.db or .db.gz).

    Returns:
        One line per copy: rows taken and clashes, already joined, or why it was refused.
    """
    memory, lines = memory_of(ledger), []
    con = opened(memory)
    try:
        with tempfile.TemporaryDirectory() as folder:
            for name in files:
                lines.append(one(con, Path(name), Path(folder)))
    finally:
        con.close()
    return lines


def one(con: sqlite3.Connection, path: Path, folder: Path) -> str:
    """Join one copy into the open memory; the line for it."""
    if not path.is_file():
        return f"{path.name}: no such file"
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    if con.execute(f"SELECT 1 FROM {COPIES} WHERE sha256 = ?", (sha,)).fetchone():
        return f"{path.name}: joined already"
    try:
        source = current(plain_copy(path, folder), folder)
        check = sqlite3.connect(f"{source.resolve().as_uri()}?mode=ro", uri=True)
        try:
            same = fingerprint(check) == pinned()
        finally:
            check.close()
    except (OSError, EOFError, sqlite3.Error) as e:
        return f"{path.name}: refused, it is no ledger copy ({type(e).__name__})"
    if not same:
        return f"{path.name}: refused, its schema is not the harness's (export it with the release in force)"
    con.execute("ATTACH DATABASE ? AS copy", (str(source),))
    try:
        # The write lock first (plan 191): a join that read first and wrote later could hold a read lock while another
        # waited to write, and SQLite then refuses one at once (database is locked); now joins at once take turns.
        con.execute("BEGIN IMMEDIATE")
        if con.execute(f"SELECT 1 FROM {COPIES} WHERE sha256 = ?", (sha,)).fetchone():
            con.rollback()
            return f"{path.name}: joined already"  # the same copy joined by another process meanwhile
        taken, clashes, mapped = plan_map(con, ledger_of(con, sha)), 0, plan_tables(con)
        for table, columns in tables(con, "copy").items():
            if table == PLANS:
                continue  # plan_map took them
            got, clashed = take(con, table, columns, table in mapped)
            taken, clashes = taken + got, clashes + clashed
        con.execute(f"INSERT INTO {COPIES} (name, sha256, rows, clashes, at) VALUES (?, ?, ?, ?, ?)",
                    (path.name, sha, taken, clashes, int(time.time() * 1000)))
        con.commit()
    except sqlite3.Error as e:
        con.rollback()
        raise LedgerError(f"{path.name} could not be joined: {e}") from e
    finally:
        con.execute("DETACH DATABASE copy")
    return f"{path.name}: {taken} rows taken" + (f", {clashes} clashed with rows of another copy" if clashes else "")

