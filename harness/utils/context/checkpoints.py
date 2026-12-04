"""checkpoints: the log of the map syncs, one row per sync in the one checkpoints.csv at the root of the context folder,
for every repository (its repo column tells them apart): repo, branch, commit (the commit the map was synced to), yaml
sha256 (of the map file written), at, by. The next sync reads only the files changed since the last row of its
repository and branch."""
from __future__ import annotations

import csv
import time
from pathlib import Path
from typing import Optional

FILE = "checkpoints.csv"
COLUMNS = ["repo", "branch", "commit", "yaml sha256", "at", "by"]


def rows(file: Path) -> list[dict[str, str]]:
    """The rows of a checkpoints file, oldest first ([] with no file)."""
    if not file.is_file():
        return []
    with file.open(encoding="utf-8", newline="") as f:
        return [dict(r) for r in csv.DictReader(f)]


def last(file: Path, repo: str, branch: str) -> Optional[dict[str, str]]:
    """The newest row of a repository on a branch, else its newest row on any branch; None for none."""
    mine = [r for r in rows(file) if r.get("repo") == repo]
    return next((r for r in reversed(mine) if r.get("branch") == branch), mine[-1] if mine else None)


def add(file: Path, repo: str, branch: str, commit: str, sha: str, by: str) -> dict[str, str]:
    """Append one row (the file and its header are made when missing); returns the row."""
    row = dict(zip(COLUMNS, [repo, branch, commit, sha, time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), by]))
    fresh = not file.is_file()
    file.parent.mkdir(parents=True, exist_ok=True)
    with file.open("a", encoding="utf-8", newline="") as f:
        out = csv.DictWriter(f, fieldnames=COLUMNS, lineterminator="\n")
        if fresh:
            out.writeheader()
        out.writerow(row)
    return row
