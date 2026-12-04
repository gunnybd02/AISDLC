"""Proof: what the parent's check keeps and runs for a child (for every card: the parent writes no test).
A child is registered by its issue; it writes its own tests, and each AC is proved by the active
behaviour whose description starts "AC<n>:" and the tests it names (the receipt). The check
- keeps the text and the hash of each of those tests in the parent's ledger (keep: pl_notes of kind TEST, the hashes
  also in the ticket's PROOF), taken from the child's branch before the base is merged in;
- names each older test file the child changed (older: a test file the base already had, edited on the branch) and
  runs it too when the unit's command has {test} (a suite command runs it already);
- lists the files the child's own commits added or changed (changed), from which the check action's reach finds the
  tests the change reaches; they run too, as the older ones do;
- runs each AC's tests apart (judge) so a red AC is named: an AC with no green test makes the check red."""
from __future__ import annotations

import re
import sqlite3
import time
from pathlib import Path
from typing import Any

from harness.utils.git.run import GitError, git
from harness.utils.ledger.recorder import Recorder
from harness.utils.ledger.store import note
from harness.utils.ledger.writes import content_hash
from harness.utils.orchestra.fetch import rerun
from harness.utils.plan import tickets
from harness.utils.plan.files import is_test, matches
from harness.utils.shapes import Card, PlanStore, Ticket

TEST = "proof.test"  # pl_notes of the parent: target = the test's path, key = its hash, text = it
PROOF = "proof"  # the ticket's key: {child name: {"AC<n>": {path: hash}}}
UNLISTED = "the branch files could not be listed (git failed), so nothing was compared"
AC_WORD = re.compile(r"^\s*AC\s*(\d+)\s*[:.)-]", re.I)


def tests_by_ac(receipt: dict[str, Any], card: Card) -> dict[int, list[str]]:
    """The test files that prove each criterion: those named by its active behaviours (description "AC<n>: ...").

    Args:
        receipt: the child's receipt.
        card: its card.

    Returns:
        {n (from 1): sorted test paths}; a criterion with no registered test is left out.
    """
    found: dict[int, set[str]] = {}
    for entry in (receipt.get("behaviours") or {}).values():
        m = AC_WORD.match(str(entry.get("what", "")))
        if m and entry.get("status") == "active" and entry.get("tests"):
            found.setdefault(int(m.group(1)), set()).update(str(t) for t in entry["tests"])
    return {n: sorted(found[n]) for n in range(1, len(card.get("ac", [])) + 1) if n in found}


def keep(port: PlanStore, sid: str, name: str, root: str, by_ac: dict[int, list[str]]) -> dict[str, dict[str, str]]:
    """Keep the text and hash of each AC's tests, as they are on the child's branch, in the parent's ledger.

    Args:
        port: the ledger port.
        sid: the parent's session.
        name: the child's name.
        root: the unit's folder in the checkout of the child's branch.
        by_ac: tests_by_ac.

    Returns:
        {"AC<n>": {path: hash}} as kept; a test that is not a file on the branch is left out.
    """
    kept: dict[str, dict[str, str]] = {}
    texts: dict[str, tuple[str, str]] = {}
    for n, paths in by_ac.items():
        for path in paths:
            file = Path(root) / path
            if file.is_file():
                texts.setdefault(path, (content_hash(str(file)), file.read_text(encoding="utf-8", errors="replace")))
                kept.setdefault(f"AC{n}", {})[path] = texts[path][0]

    def write(con: sqlite3.Connection, rec: Recorder) -> None:
        at = int(time.time() * 1000)
        for path, (digest, text) in texts.items():
            note(con, TEST, path, digest, text, sid, at)
        fresh = tickets.latest(con, sid)
        tickets.save(con, {**fresh, PROOF: {**(fresh.get(PROOF) or {}), name: kept}})
    port.write(write)
    return kept


def held(ticket: Ticket, name: str) -> dict[str, dict[str, str]]:
    """The tests kept for a child: {"AC<n>": {path: hash}}; {} for none."""
    return dict(((ticket or {}).get(PROOF) or {}).get(name) or {})


def own_changes(folder: str, base_sha: str, tip: str) -> list[tuple[str, str]]:
    """(status letter, path from the repository root) of each file the child's own commits touched: from its fork off
    the base to its tip, never the base's changes. Raises GitError when git cannot tell."""
    fork = git(folder, "merge-base", base_sha, tip).strip()
    rows = git(folder, "diff", "--name-status", "--no-renames", fork, tip).splitlines()
    return [(r[:1], r.split("\t", 1)[1]) for r in rows if "\t" in r]


def in_unit(paths: list[str], unit_path: str) -> list[str]:
    """The paths inside the unit's folder, cut to it, sorted."""
    top = str(unit_path or ".").strip("/")
    return sorted(paths if top in ("", ".") else [p[len(top) + 1:] for p in paths if p.startswith(top + "/")])


def older(folder: str, base_sha: str, tip: str, unit_path: str = ".") -> list[str]:
    """The older test files the child changed: test files (files.is_test, the one owner of what a test file is) that
    the base's commit already had, edited on the branch (not new files). GitError is not raised: when git cannot tell,
    none are named.

    Args:
        folder: the checkout (it holds both commits).
        base_sha: the newest base's commit.
        tip: the child's tip commit (its receipt's).
        unit_path: the unit's folder in the repository; only its files count, and paths are cut to it.

    Returns:
        The paths from the unit's folder, sorted.
    """
    try:
        rows = own_changes(folder, base_sha, tip)
    except GitError:
        return []
    return in_unit([p for kind, p in rows if kind in ("M", "D") and is_test(p)], unit_path)


def changed(folder: str, base_sha: str, tip: str, unit_path: str = ".") -> list[str]:
    """The files of its unit the child's own commits added or changed, still there at its tip: where the check's
    reach starts (a deleted file has no place in the code's graph). GitError is not raised: when git cannot tell, none
    are named, and the check runs the AC tests and the older ones only.

    Args:
        folder: the checkout (it holds both commits).
        base_sha: the newest base's commit.
        tip: the child's tip commit.
        unit_path: the unit's folder in the repository; only its files count, and paths are cut to it.

    Returns:
        The paths from the unit's folder, sorted.
    """
    try:
        rows = own_changes(folder, base_sha, tip)
    except GitError:
        return []
    return in_unit([p for kind, p in rows if kind in ("A", "M")], unit_path)


def outside(folder: str, base_sha: str, tip: str, card: Card, unit_path: str = ".") -> list[str]:
    """The files the child's own commits (fork from the base to its tip, never the base's changes) added, changed or
    deleted outside its card: not a file of the card (change, tests) and not a test file of its unit
    (files.is_test). GitError is not raised: when git cannot list them it fails closed, returning [UNLISTED].

    Args:
        folder: the checkout (it holds both commits).
        base_sha: the newest base's commit.
        tip: the child's tip commit.
        card: the child's card (paths from the unit's folder).
        unit_path: the unit's folder in the repository.

    Returns:
        The paths, sorted: from the unit's folder when inside it, else from the repository root.
    """
    try:
        rows = own_changes(folder, base_sha, tip)
    except GitError:
        return [UNLISTED]  # a gate fails closed: nothing compared is not green
    top = str(unit_path or ".").strip("/")
    own = {str(p).replace("\\", "/").lstrip("/") for k in ("change", "tests") for p in card.get(k) or []}
    found = set()
    for _, path in rows:
        inside = top in ("", ".") or path.startswith(top + "/")
        rel = path[len(top) + 1:] if inside and top not in ("", ".") else path
        # files.matches, as the door (grants): a card path ending in / covers every file under that folder
        if path and not (inside and (matches(own, rel) or is_test(rel))):
            found.add(rel)
    return sorted(found)


def lines(bad: dict[int, list[str]], changed: list[str], command: list[str]) -> list[str]:
    """The check's lines for a card: each criterion with no green test, and the older test files changed.

    Args:
        bad: the criteria with no green test (judge).
        changed: the older test files the child changed (older).
        command: the unit's test command.

    Returns:
        The lines.
    """
    out = [f"AC{n} has no green test: {', '.join(p)}" for n, p in sorted(bad.items())]
    if changed:
        how = "they ran too" if any("{test}" in w for w in command) else "the unit's suite, which holds them, ran"
        out.append(f"older test files the child changed: {', '.join(changed)}; {how}")
    return out


def judge(root: str, command: list[str], by_ac: dict[int, list[str]], extra: list[str], timeout: int
          ) -> tuple[bool, dict[int, list[str]], str]:
    """Run the tests of each criterion apart, and the older changed test files too, when the command has {test}; else
    run the unit's suite once, which holds them all.

    Args:
        root: the unit's folder in the checkout.
        command: the unit's test command.
        by_ac: tests_by_ac.
        extra: the older changed test files, relative to the unit's folder (older, cut to it).
        timeout: the seconds each run may take.

    Returns:
        (everything green, {n: its tests} for each criterion with no green test, the tail of the output).
    """
    if not any("{test}" in w for w in command):
        ok, tail = rerun(root, command, [], timeout)
        if ok:
            return True, {}, tail
        named = {n: p for n, p in by_ac.items() if any(Path(t).name in tail or t in tail for t in p)}
        return False, named or dict(by_ac), tail
    tails, bad, ran = [], {}, {}
    for path in dict.fromkeys([t for p in by_ac.values() for t in p] + list(extra)):
        ran[path], tail = rerun(root, command, [path], timeout)
        tails.append(tail)
    for n, paths in by_ac.items():
        if not all(ran.get(p) for p in paths):
            bad[n] = paths
    return all(ran.values()), bad, "\n".join(t for t, ok in zip(tails, ran.values()) if not ok) or "\n".join(tails)
