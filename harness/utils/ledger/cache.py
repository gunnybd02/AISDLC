"""How old a session's prompt cache is. The model's cache holds the start of the context (the tool list, the skills, the
system text) and lives a while after the last request; a change of that start while it lives costs a full re-read. The
age is read from the ledger (the last tool call, the end of the last turn, the last prompt of the session) and the limit
under which the cache counts as warm is a setting, never code."""
from __future__ import annotations

import os
from typing import Any

WARM_ENV = "HARNESS_CACHE_WARM_SECONDS"
WARM_SECONDS = 3300  # the cache lives an hour on this account; a margin under it
COLD = 10 ** 15  # an age no limit reaches: a session with no row has nothing cached

LATEST = ("SELECT MAX(t) AS t FROM (SELECT MAX(at) AS t FROM act_tool_calls WHERE sid = ? "
          "UNION ALL SELECT MAX(ended_at) FROM pl_turns WHERE sid = ? "
          "UNION ALL SELECT MAX(at) FROM pl_prompts WHERE sid = ?)")


def warm_limit_ms() -> int:
    """The age in ms under which the cache counts as warm: the setting HARNESS_CACHE_WARM_SECONDS, else the default.

    Returns:
        The limit in ms; the default when the setting is unset, not a number or not above zero.
    """
    try:
        seconds = float(os.environ.get(WARM_ENV, ""))
    except ValueError:
        return WARM_SECONDS * 1000
    return int(seconds * 1000) if seconds > 0 else WARM_SECONDS * 1000


def age_ms(port: Any, sid: str, now: int) -> int:
    """How long ago the session last made a request the cache could have served.

    Args:
        port: the ledger port (rows(sql, args) -> [{column: value}]).
        sid: the session.
        now: the time now in ms.

    Returns:
        now minus the latest of the session's last tool call, turn end and prompt; COLD when it has none.
    """
    rows = port.rows(LATEST, (sid, sid, sid)) if sid else []
    last = int(rows[0]["t"] or 0) if rows else 0
    return max(0, now - last) if last else COLD


def is_warm(port: Any, sid: str, now: int) -> bool:
    """Whether the session's cache is still warm now.

    Args:
        port: the ledger port.
        sid: the session.
        now: the time now in ms.

    Returns:
        True when the age is under the warm limit.
    """
    return age_ms(port, sid, now) < warm_limit_ms()
