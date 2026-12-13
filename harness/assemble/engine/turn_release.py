"""The rule at a turn's start: a prepared release (state/live/next) goes in force only then, never in the middle of a
turn, and by the age of the session's prompt cache. The cache holds the start of the context, the tool list among it;
a changed list announced while the cache is warm makes the next request read everything again at full price.

- the tool list is the same: the release goes in; nothing is announced;
- warm cache, the list only grew (a new tool, an optional argument, other words): the release goes in, the client is
  not told to read the list again (state/live/owed keeps the debt) and one note tells the model what changed;
- warm cache, the list lost something a client may still call (breaking): the release waits;
- cold cache (past HARNESS_CACHE_WARM_SECONDS), a new session or a compaction: everything goes in and the owed list
  change is announced (state/live/announce, read by the MCP server)."""
from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any, Optional

from harness.assemble.engine import watch
from harness.assemble.engine.live_mcp import ANNOUNCE, OWED, release_listing
from harness.utils.contracts import now as clock
from harness.utils.gateway import listing
from harness.utils.gateway.release import (NEXT, current, drop_live, publish, read_live, release_dir, waiting,
                                           write_live)
from harness.utils.ledger.cache import is_warm


def tell(home: str | Path) -> None:
    """Send the client the notice to read the tool list again, and clear the debt.

    Args:
        home: the harness home.
    """
    write_live(home, ANNOUNCE, str(time.time_ns()))
    drop_live(home, OWED)


def settle(home: str | Path, port: Any = None, sid: str = "", now: Optional[int] = None) -> list[str]:
    """Put the prepared release in force when the rule allows, at a turn's start; keep the watcher running.

    Args:
        home: the harness home.
        port: the ledger port the session's cache age is read from; None: the cache counts as cold.
        sid: the session.
        now: the time in ms (tests give it); the clock's by default.

    Returns:
        The notes for the model: the release taken and, while the cache was warm, what its tool list changed.
    """
    at = clock() if now is None else int(now)
    cold = port is None or not is_warm(port, sid, at)
    notes: list[str] = []
    if cold and read_live(home, OWED):
        tell(home)  # the cache is cold anyway: the owed change is read now
    sha, running = waiting(home), current(home)
    if sha and running:
        base = read_live(home, OWED) or running  # the release whose tool list the client holds
        old, new = release_listing(home, release_dir(home, base)), release_listing(home, release_dir(home, sha))
        kind = listing.classify(old, new) if old is not None and new is not None else listing.BREAKING
        if kind != listing.BREAKING or cold:
            if kind == listing.ADDED and not cold:
                write_live(home, OWED, base)  # before the swap: the MCP server must not announce it now
                notes.append(listing.note(old or [], new or []))
            publish(home, sha)
            drop_live(home, NEXT)
            if kind != listing.SAME and cold:
                tell(home)
            notes.insert(0, f"At this turn's start the harness took the newest main: release {sha} is in force"
                         + ("." if kind == listing.SAME or cold else "; the tool list it changed is told below."))
    if running and port is not None:
        try:
            if os.environ.get("HARNESS_WATCH", "").lower() != "off":  # "off": no watcher (tests, a machine that wants none)
                watch.ensure(home)  # one light process looks at main while the session is active
        except Exception:  # never blocks a turn
            pass
    return notes


def began(home: str | Path, source: str) -> None:
    """A session began: after a compaction or a clear the context is built again, so the owed list change is announced
    now; a new or resumed session reads the list afresh, so nothing is owed.

    Args:
        home: the harness home.
        source: the SessionStart source (startup, resume, clear, compact).
    """
    if source in ("compact", "clear"):
        if read_live(home, OWED):
            tell(home)
    else:
        drop_live(home, OWED)
