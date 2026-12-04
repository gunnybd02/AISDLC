"""Touch it, clean it: the history of a change lives in its pull request, so a step that changes a source file of the
harness leaves it with no note of a plan's number. The one owner of the note's pattern: the history net counts with it,
and step_done owes the rewording of every note in a file the step changes (only in the harness's own repository: a
plan in another repository may name plans as it likes)."""
from __future__ import annotations

import re
from collections.abc import Sequence
from pathlib import Path

NOTE = re.compile(r"\b[Pp]lans? \d+")
MARK = Path("harness") / "nets" / "history_net.py"  # a root holding it is the harness's own repository


def notes_in(root: str | Path, files: Sequence[str]) -> list[tuple[str, int]]:
    """(file, notes) of each changed source file of harness/ in the harness's own repository; tests are left out, and
    a file that is gone counts no note."""
    root = Path(root)
    if not (root / MARK).is_file():
        return []
    out = []
    for name in files:
        rel = str(name).replace("\\", "/")
        if not rel.startswith("harness/") or not rel.endswith(".py") or rel.startswith("harness/tests/"):
            continue
        path = root / rel
        if path.is_file():
            out.append((rel, len(NOTE.findall(path.read_text(encoding="utf-8", errors="replace")))))
    return out
