"""Fetch: a child's ledger copy comes into the memory by reference (docs/sessions-design.md part 5). At the close of a
delegated plan the harness names one Drive download_file_content call per child copy the store holds and keeps each as
expected (expect); the model makes the call, the hook catches its answer (caught): the file Claude Code saved is joined
into the memory (utils/ledger/join.py) and deleted, and the model sees one line in place of the answer (the child, the
copy and the join's line), never the bytes. A download no close expected stays as it is; one the user's secret.expect
named is the vault's (utils/secret/vault.py). An expected copy is caught once, so a copy is joined once; one whose join
took it (or found it joined already) is kept in the memory by its Drive id (join.keep_drive, plan 229)."""
from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any, Optional

from harness.utils.ledger.join import join, keep_drive, took
from harness.utils.secret import vault

KEPT = "copies-expected.json"  # in the state folder: {fileId: {child, title, at}}
FRESH_MS = 60 * 60 * 1000  # an expected copy is caught within an hour of the close that named it


def read(state: str | Path) -> dict[str, dict[str, Any]]:
    """The copies expected now: {Drive file id: {child, title, at}}."""
    try:
        held = json.loads((Path(state) / KEPT).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return held if isinstance(held, dict) else {}


def write(state: str | Path, held: dict[str, dict[str, Any]]) -> None:
    """Keep the expected copies (mode 600)."""
    path = Path(state) / KEPT
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(held, sort_keys=True), encoding="utf-8")
    os.chmod(path, 0o600)


def expect(state: str | Path, items: list[dict[str, str]]) -> None:
    """Keep each child copy a close named as expected.

    Args:
        state: the harness's state folder.
        items: [{fileId, child, title}] of the copies the close names.
    """
    held = read(state)
    now = int(time.time() * 1000)
    held.update({i["fileId"]: {"child": i["child"], "title": i["title"], "at": now,
                               **({"kind": i["kind"]} if i.get("kind") else {})} for i in items})  # kind index: plan 214
    write(state, held)


def calls(items: list[dict[str, str]]) -> list[str]:
    """The words for the model: one Drive download call per child copy.

    Args:
        items: [{fileId, child, title}].

    Returns:
        One line each; [] when there is none.
    """
    if not items:
        return []
    out = ["Each child's ledger copy joins the memory when you download it: make these Google Drive calls (the harness "
           "joins each saved file itself and shows you one line, never the bytes):"]
    out += [f"- {i['child']}: download_file_content {json.dumps({'fileId': i['fileId']})} ({i['title']})"
            for i in items]
    return out


def rebuild(state: str | Path, ledger: str | Path, items: list[dict[str, str]]) -> list[str]:
    """Start the memory again from the store's copies (plan 179: the copies joined before the plan-id fix lost their
    plans): the memory is kept aside as memory-<ms>.db beside it, a fresh one starts with the first join, and each copy
    named is expected, so each download the model makes joins into the fresh memory.

    Args:
        state: the harness's state folder.
        ledger: the ledger's file (the memory is beside it).
        items: [{fileId, title, child?}] of the copies to join again.

    Returns:
        The words for the model: where the old memory is, then one download call per copy.
    """
    from harness.utils.ledger.join import memory_of
    memory, said = memory_of(ledger), "There was no memory yet: a fresh one starts with the first download."
    if memory.is_file():
        aside = memory.with_name(f"memory-{int(time.time() * 1000)}.db")
        os.replace(memory, aside)
        said = f"The old memory is kept as {aside.name} beside the ledger; a fresh one starts with the first download."
    named = [{"fileId": str(i["fileId"]), "child": str(i.get("child") or "a child"), "title": str(i.get("title") or "")}
             for i in items]
    expect(state, named)
    return [said] + calls(named)


def saved_paths(response: Any) -> list[Path]:
    """The files Claude Code saved a download to, named in the tool's answer."""
    return [Path(p) for p in sorted({m for s in vault.texts(response) for m in vault.SAVED.findall(s)})]


def line(child: str, title: str, said: str) -> str:
    """What the model sees in place of the answer."""
    return f"The harness joined {child}'s ledger copy {title} into the memory: {said}. The file's content is hidden from you."


def caught(state: str | Path, ledger: str | Path, data: dict[str, Any]) -> Optional[Any]:
    """For the PostToolUse of the Drive download of an expected copy: join the saved file into the memory, delete the
    file, and give what the model sees in place of the answer; None for any other call.

    Args:
        state: the harness's state folder.
        ledger: the ledger's file (the memory is beside it).
        data: the hook's payload.

    Returns:
        The answer the model sees (one line, in the answer's own shape), or None: not a download, not a copy a close
        expected (or too old), or a file secret.expect named.
    """
    if data.get("hook_event_name") != "PostToolUse" or not str(data.get("tool_name", "")).endswith(vault.DOWNLOAD):
        return None
    file_id = str((data.get("tool_input") or {}).get("fileId") or "")
    held = read(state)
    entry = held.get(file_id)
    if not entry or vault.expected(state, file_id):
        return None
    if int(time.time() * 1000) - int(entry.get("at") or 0) >= FRESH_MS:
        drop(state, file_id)  # too old: no longer expected
        return None
    if entry.get("kind") == "index":  # the sessions index (plan 214): its rows are kept in the ledger, not joined
        from harness.utils.sessions import index  # index reaches this module: not at load time
        strings = vault.texts(data.get("tool_response"))
        said = index.caught(ledger, file_id, strings + vault.saved(strings))
        drop(state, file_id)
        return vault.shaped(data.get("tool_response"), said)
    files = saved_paths(data.get("tool_response"))
    try:
        lines = join(ledger, [str(f) for f in files]) if files else []
        said = "; ".join(lines) or "no saved file in the answer, not joined"
        if lines and all(took(x) for x in lines):  # plan 229: the memory knows it holds this store copy
            keep_drive(ledger, file_id, str(entry.get("title") or ""))
        drop(state, file_id)  # caught once
    except Exception as e:  # a failed join only says why, and stays expected so the next download joins (plan 191)
        said = f"not joined ({type(e).__name__}: {str(e)[:200]}); download it again: it is still expected"
    finally:
        for f in files:
            f.unlink(missing_ok=True)
    return vault.shaped(data.get("tool_response"), line(entry["child"], entry["title"], said))


def drop(state: str | Path, file_id: str) -> None:
    """A copy is no longer expected: read the expected copies again (another hook may have changed them meanwhile) and
    keep them without it.

    Args:
        state: the harness's state folder.
        file_id: the copy's Drive file id.
    """
    held = read(state)
    if held.pop(file_id, None) is not None:
        write(state, held)
