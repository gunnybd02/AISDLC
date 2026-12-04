"""The one-use pass of a form: the user's word to a question, kept in pl_asks under a key, unused, until one run uses
it up. The one owner of the pass's SQL; every gate that keeps a pass calls it inside its port.write. It sits right in
utils/, below every package (the layers net), as the gateway, the git helpers, forge, plan and orchestra all keep
passes."""
from __future__ import annotations

import sqlite3

from harness.utils.contracts import now

GRANT = "INSERT OR REPLACE INTO pl_asks (sid, key, at, used) VALUES ('', ?, ?, 0)"
FREE = "SELECT 1 AS x FROM pl_asks WHERE sid = '' AND key = ? AND used = 0"
KEPT = "SELECT 1 AS x FROM pl_asks WHERE sid = '' AND key = ?"
USE = "UPDATE pl_asks SET used = 1 WHERE sid = '' AND key = ?"


def grant(con: sqlite3.Connection, key: str) -> None:
    """Keep a fresh, unused pass under key (a pass kept before is made unused again)."""
    con.execute(GRANT, (key, now()))


def free(con: sqlite3.Connection, key: str) -> bool:
    """Whether an unused pass is kept under key."""
    return con.execute(FREE, (key,)).fetchone() is not None


def use(con: sqlite3.Connection, key: str) -> None:
    """Mark the pass under key used (nothing when there is none)."""
    con.execute(USE, (key,))


def take(con: sqlite3.Connection, key: str) -> bool:
    """Use up the pass under key: True when an unused one was there (it is now used), False otherwise."""
    if not free(con, key):
        return False
    use(con, key)
    return True
