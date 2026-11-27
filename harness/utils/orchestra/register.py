"""Register: a child of a plan with locked tests checks, before any work, that its brief agrees with the records the
parent's harness wrote (docs/system.md section 7, the child's gate): its GitHub issue (the machine block and its
sha256, utils/orchestra/issues.py) and its row of the ticket file on Drive (the file's sha256 and the row's fields).

ticket_seen (the hook, at Drive's download answer) reads the content whose sha256 is the brief's, compares this
child's row with the brief and keeps only the result and hashes (pl_notes child.ticket), never the file; a ticket.csv
of another sha256 is only a soft note (WRONG) that take names. A tool-results file ("saved to <path>") is read the same
way (saved_files, under SAVED_ROOT only) and deleted. take reads the issue itself and, when both agree, keeps the
registration (pl_notes child.registered) and posts it as a comment on the issue (on_issue, talk.py) before the card
plan opens; the branch holds no file of it, and the project's own CI checks the branch (doorbell.ci_state)."""
from __future__ import annotations

import base64
import binascii
import csv
import hashlib
import io
import json
import re
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any, Optional

from harness.utils.contracts import Event
from harness.utils.git.facts import top
from harness.utils.git.github import GitHubError
from harness.utils.ledger.store import note
from harness.utils.orchestra import talk
from harness.utils.orchestra.brief import child_subject
from harness.utils.orchestra.fetch import FetchError, put_files
from harness.utils.ledger import places
from harness.utils.ledger.store import FOLDER_MIME
from harness.utils.orchestra.issues import COLUMNS, DRIVE_TICKET, format_problems, read_block
from harness.utils.orchestra.locked import on_origin
from harness.utils.shapes import ChildRole, PlanStore

RESULT, WRONG = "child.ticket", "child.ticket.wrong"  # pl_notes: {sha256, planSha, problems}; {got, want}
RECORD_FORMAT, REGISTER = "harness-register/1", "register"  # the format and the kind of the registration's comment
SAVED = re.compile(r"saved to (/[^\s\"'<>]+)")  # Claude Code kept a tool's answer out of the conversation
SAVED_ROOT = Path.home() / ".claude" / "projects"  # its tool-results folders are under here
MOST_SAVED = 1_000_000  # bytes of a saved file read


def expected(role: ChildRole) -> dict[str, Any]:
    """What the brief says a child's issue block holds.

    Args:
        role: the child's role.

    Returns:
        {plan, child, path, branch, start, scope, tests, acTests}.
    """
    card = role["card"]
    return {"plan": role["draft"], "child": role["name"], "path": (role.get("unit") or {}).get("path") or ".",
            "branch": role["branch"], "start": role.get("start", ""), "scope": list(card.get("change", [])),
            "tests": list(card.get("tests", [])), "acTests": list(card.get("acTests", []))}


def issue_problems(role: ChildRole, github: Callable[..., Any]) -> tuple[dict[str, Any], list[str]]:
    """Read the child's issue on GitHub: it is in the issues' format (issues.format_problems), its block's sha256 is
    the brief's, and the block says what the brief says.

    Args:
        role: the child's role (its record names the issue).
        github: call(method, path, fields?) -> the JSON answer (utils/git/github.call).

    Returns:
        (the block, or {} when there is none; each disagreement in words).
    """
    issue = (role.get("record") or {}).get("issue") or {}
    name = f"issue #{issue.get('number')}"
    try:
        got = github("GET", f"repos/{issue.get('repo')}/issues/{issue.get('number')}")
    except GitHubError as e:
        return {}, [f"{name} cannot be read: {str(e)[-160:]}"]
    body = str((got or {}).get("body") or "")
    block, sha = read_block(body)
    problems = [f"{name} is not in the issue format: {p}" for p in format_problems(body)]
    if not block:
        return {}, problems
    if sha != issue.get("sha"):
        problems.append(f"the sha256 of {name} is not the one the brief names")
    for key, want in expected(role).items():
        if block.get(key) != want:
            problems.append(f"{name} says {key} {block.get(key)!r}, the brief says {want!r}")
    return block, problems


def row_problems(role: ChildRole, text: str) -> tuple[str, list[str]]:
    """Compare this child's row of the ticket file with its brief.

    Args:
        role: the child's role.
        text: the ticket file's text.

    Returns:
        (the row's plan sha, or ""; each disagreement in words).
    """
    rows = list(csv.reader(io.StringIO(text)))
    if not rows or rows[0] != list(COLUMNS):
        return "", ["the ticket file does not have the harness's columns"]
    mine = [dict(zip(COLUMNS, r)) for r in rows[1:] if len(r) == len(COLUMNS) and r[2] == role["name"]]
    if len(mine) != 1:
        return "", [f"the ticket file holds {len(mine)} rows for {role['name']}, not one"]
    row, card, issue = mine[0], role["card"], (role.get("record") or {}).get("issue") or {}
    want = {"key": f"{issue.get('number')}_issue_{role['name']}", "issue": f"#{issue.get('number')}",
            "issue sha": issue.get("sha"), "branch": role["branch"], "scope": ";".join(card.get("change", [])),
            "AC tests": ";".join(card.get("acTests", []))}
    return row["plan sha"], [f"the ticket row says {k} {row[k]!r}, the brief says {v!r}" for k, v in want.items()
                             if row[k] != v]


def contents(answer: Any) -> Iterator[bytes]:
    """Every string a tool's answer holds, at any depth, as its UTF-8 bytes and, when it is base64, decoded.

    Args:
        answer: the tool's response (a JSON text is read).

    Yields:
        Byte strings that may be a file's content.
    """
    if isinstance(answer, str):
        try:
            parsed = json.loads(answer)
        except ValueError:
            parsed = None
        if isinstance(parsed, (dict, list)):
            yield from contents(parsed)
            return
        yield answer.encode("utf-8")
        try:
            yield base64.b64decode(answer, validate=True)
        except (binascii.Error, ValueError):
            pass
    elif isinstance(answer, dict):
        for value in answer.values():
            yield from contents(value)
    elif isinstance(answer, list):
        for value in answer:
            yield from contents(value)


def ticket_seen(port: PlanStore, event: Event) -> list[str]:
    """At a Drive tool's answer in a child session: when it holds the ticket file whose sha256 the brief names, check
    this child's row against the brief and keep only the result and hashes, never the content.

    Args:
        port: the ledger port.
        event: the PostToolUse hook call of an MCP tool.

    Returns:
        A note for the model when the ticket was checked; [] otherwise.
    """
    if event.kind != "PostToolUse" or not str(event.tool or "").startswith("mcp__") or not event.session:
        return []
    role = (port.ticket(event.session) or {}).get("child") or {}
    places.keep_path(port, event, [str(n) for n in ((role.get("record") or {}).get("store") or {}).get("path") or []])
    want = ((role.get("record") or {}).get("ticket")) or {}
    if not want.get("sha256"):
        return []
    found = [(data, None) for data in contents(event.response)]
    found += [(path.read_bytes()[:MOST_SAVED], path) for path in saved_files(event.response)]
    for data, path in found:
        got = hashlib.sha256(data).hexdigest()
        if got != want["sha256"]:  # an older ticket.csv: a soft note, never the RESULT (it cannot refuse)
            if not data.decode("utf-8", "replace").startswith(",".join(COLUMNS)):
                continue
            port.write(lambda con, rec: note(con, WRONG, str(want.get("title", "")), got, json.dumps(
                {"got": got, "want": want["sha256"]}), event.session, int(time.time() * 1000)))
            path and path.unlink(missing_ok=True)
            return [f"The ticket.csv you downloaded has sha256 {got}, not your brief's {want['sha256']}: get newest."]
        plan_sha, problems = row_problems(role, data.decode("utf-8", "replace"))
        result = {"sha256": want["sha256"], "planSha": plan_sha, "problems": problems}
        key = "refused" if problems else "ok"
        port.write(lambda con, rec: note(con, RESULT, str(want.get("title", "")), key, json.dumps(result),
                                         event.session, int(time.time() * 1000)))
        if path is not None:
            path.unlink(missing_ok=True)  # the harness keeps no copy: the file Claude Code saved goes too
        return [f"The harness checked the ticket {want.get('title')}" + (" (the file Drive's answer was saved to, now "
                                                                         "deleted)" if path is not None else "") + ": "
                + ("its row matches your brief; run('orchestra', 'take') again." if not problems else
                   "it does NOT match your brief: " + "; ".join(problems) + ". run('orchestra', 'take') again; it "
                   "records why and stops you.")]
    return []


def saved_files(answer: Any) -> list[Path]:
    """The files a tool's answer says Claude Code saved it to ("saved to <path>"): only existing files of a
    tool-results folder under SAVED_ROOT; any other path is never read.

    Args:
        answer: the tool's response.

    Returns:
        The files, once each.
    """
    root, out = SAVED_ROOT.resolve(), []
    for data in contents(answer):
        for m in SAVED.finditer(data.decode("utf-8", "replace")):
            try:
                real = Path(m.group(1).rstrip(".,;)")).resolve(strict=True)
            except (OSError, RuntimeError):
                continue
            if real.is_file() and real.parent.name == "tool-results" and root in real.parents and real not in out:
                out.append(real)
    return out


class RegisterError(ValueError):
    """take is refused: the ticket is not checked yet, or the records disagree with the brief (the message says why)."""


REGISTERED = "child.registered"  # pl_notes: target = the child's branch, key = its issue number, text = the hashes


def refuse(port: PlanStore, sid: str, role: ChildRole, repo: str, problems: list[str],
           github: Callable[..., Any]) -> str:
    """Say why the child stopped, as its first question: an empty commit pushed on its branch (its CI result wakes the
    parent) and a question comment naming that commit on its draft (utils/orchestra/talk.py). No file is written.

    Args:
        port: the ledger port.
        sid: the child's session.
        role: the child's role.
        repo: the child's clone.
        problems: the disagreements.
        github: call(method, path, fields?) -> the JSON answer.

    Returns:
        Where the reason is, or why it could not be given.
    """
    unit = dict(role.get("unit") or {})
    start = role["branch"] if on_origin(unit, repo, role["branch"]) else role.get("start") or unit.get("base", "main")
    try:
        sha = put_files(unit, repo, start, {}, child_subject(role, f"Registration of {role['name']} failed (plan "
                                                                   f"{role['plan']})"), target=role["branch"])
    except FetchError as e:
        return f"The stop could not be pushed ({str(e)[-200:]}): name it to the user."
    pr = (role.get("record") or {}).get("pr") or {}
    if not pr.get("number"):
        return (f"The stop is pushed on {role['branch']} ({sha[:12]}); your brief names no draft: name the reason to "
                "the user.")
    meta = {"child": role["name"], "plan": role["plan"], "from": talk.CHILD, "n": 1, "sha": sha}
    try:
        talk.post(port, sid, github, pr, "question", meta, ["Registration failed, so no work was done: "
                                                            + "; ".join(problems)])
    except GitHubError as e:
        return (f"The stop is pushed ({sha[:12]}), but the comment was not posted ({str(e)[-200:]}): name it to the "
                "user.")
    return (f"The reason is a comment on your draft pull request #{pr['number']}, with the stop {sha[:12]} on "
            f"{role['branch']}, for the orchestrator.")


def ticket_words(title: str, path: Optional[list[str]]) -> str:
    """The Drive calls that find and download a child's ticket file: its folder of the store one level at a time from
    the plan's folder (the project's name may be on many folders), then the newest ticket.csv in it (orderBy is an
    argument of search_files; a revision leaves older ones); by its name when the brief names no folder.

    Args:
        title: the ticket file's local name.
        path: the child's folder of the store, from the store folder down (project, plan, child); None for none.

    Returns:
        The numbered calls.
    """
    folders = list(path or [])[1:]
    if not folders:
        return f"1. search_files with the query: title = '{title}'. 2. download_file_content with the id Drive gave."
    words = [f"1. search_files with the query: title = '{folders[0]}' and mimeType = '{FOLDER_MIME}'."]
    words += [f"{n}. search_files with the query: title = '{name}' and mimeType = '{FOLDER_MIME}' and parentId = "
              f"'<the id Drive gave for {folders[n - 2]}>'." for n, name in enumerate(folders[1:], 2)]
    last = len(folders) + 1
    words.append(f"{last}. search_files with the query: title = '{DRIVE_TICKET}' and parentId = '<the id Drive gave "
                 f"for {folders[-1]}>', and orderBy: modifiedTime desc.")
    return " ".join(words + [f"{last + 1}. download_file_content with the id of the first file Drive gave."])


def check(port: PlanStore, sid: str, root: str, github: Callable[..., Any]) -> str:
    """Register a child of a plan with locked tests before take opens its card plan: its ticket (checked by the hook at
    the Drive answer) and its issue (read now) agree with its brief. A child whose brief names no issue, or that
    registered before, passes.

    Args:
        port: the ledger port.
        sid: the child's session.
        root: the folder the session works in.
        github: call(method, path, fields?) -> the JSON answer (utils/git/github.call).

    Returns:
        "" when there is nothing to register; else the line that says it registered.

    Raises:
        RegisterError: the ticket is not checked yet (with the Drive calls to make), or a record disagrees (the
            reason is posted first: refuse).
    """
    role = (port.ticket(sid) or {}).get("child") or {}
    record = role.get("record") or {}
    if not record.get("issue"):
        return ""
    if port.rows("SELECT 1 AS x FROM pl_notes WHERE kind = ? AND sid = ? LIMIT 1", (REGISTERED, sid)):
        return ""
    made = record.get("ticket") or {}
    title = str(made.get("title", ""))
    if (result := ticket_result(port, sid, title)) is None:
        w = ticket_result(port, sid, title, WRONG)  # an older ticket.csv was downloaded: say so
        raise RegisterError("Register first: " + (f"the ticket.csv you downloaded has sha256 {w['got']}, not your "
                                                  f"brief's {w['want']}: download the newest. " if w else "")
                            + "download your ticket file once with the Google Drive tool. "
                            + ticket_words(title, (record.get("store") or {}).get("path"))
                            + " The harness checks the file itself at Drive's answer and keeps no copy of it. Then "
                            "run('orchestra', 'take') again.")
    block, problems = issue_problems(role, github)
    problems = list(result.get("problems") or []) + problems
    if block and result.get("planSha") != block.get("planSha"):
        problems.append(f"the ticket row and issue #{record['issue'].get('number')} name different plans")
    repo = top(root) or root
    if problems:
        where = refuse(port, sid, role, repo, problems, github)
        raise RegisterError("Registration failed, so you may not work on this card: " + "; ".join(problems) + f". {where}"
                            " Stop now: end your turn. The orchestrator decides.")
    kept = {"issue": record["issue"].get("sha"), "ticket": made.get("sha256"), "plan": block.get("planSha")}
    port.write(lambda con, rec: note(con, REGISTERED, role["branch"], record["issue"].get("number"), json.dumps(kept),
                                     sid, int(time.time() * 1000)))
    return (f"Registered: issue #{record['issue'].get('number')} and your row of {made.get('title')} match your brief. "
            f"Every commit of yours names #{record['issue'].get('number')}.")


def registration_of(comments: list[dict[str, Any]], name: str) -> dict[str, Any]:
    """The registration of a child on its issue: the OLDEST harness comment of kind REGISTER the child posted (a later
    one cannot replace it).

    Args:
        comments: the issue's comments, oldest first, as GitHub gives them.
        name: the child's name.

    Returns:
        Its meta (talk.read: format, child, plan, draft, branch, issueSha, ticketSha256, planSha, id, url); {} when
        there is none.
    """
    for c in comments or []:
        meta = talk.read(c) if isinstance(c, dict) else None
        if meta and meta.get("child") == name and meta.get("kind") == REGISTER and meta.get("from") == talk.CHILD:
            return meta
    return {}


def on_issue(port: PlanStore, sid: str, github: Callable[..., Any]) -> Optional[dict[str, Any]]:
    """Post the child's registration as one comment on its issue (talk.post, kind REGISTER), before its card plan
    opens; an issue that holds this child's registration already gets none. The branch holds no file of it.

    Args:
        port: the ledger port.
        sid: the child's session.
        github: call(method, path, fields?) -> the JSON answer.

    Returns:
        {issue, comment, url} of the registration; None for a child without an issue or not registered in this session.

    Raises:
        RegisterError: GitHub refuses to read the issue's comments or to take the comment.
    """
    role = (port.ticket(sid) or {}).get("child") or {}
    issue = (role.get("record") or {}).get("issue") or {}
    rows = port.rows("SELECT text FROM pl_notes WHERE kind = ? AND sid = ? ORDER BY at DESC, rowid DESC LIMIT 1",
                     (REGISTERED, sid))
    if not issue or not rows:
        return None
    number, kept = issue.get("number"), json.loads(rows[0]["text"])
    try:
        held = registration_of(github("GET", f"repos/{issue.get('repo')}/issues/{number}/comments?per_page=100"),
                               role["name"])
        if held:
            return {"issue": number, "comment": held.get("id"), "url": held.get("url")}
        meta = {"child": role["name"], "plan": role["plan"], "from": talk.CHILD, "format": RECORD_FORMAT,
                "draft": role["draft"], "branch": role["branch"], "issueSha": kept.get("issue"),
                "ticketSha256": kept.get("ticket"), "planSha": kept.get("plan")}
        made = talk.post(port, sid, github, issue, REGISTER, meta, [
            f"{role['name']} registers for issue #{number} on {role['branch']}: the issue's block "
            f"{str(kept.get('issue'))[:12]}, its row of the ticket file {str(kept.get('ticket'))[:12]} and the plan "
            f"{str(kept.get('plan'))[:12]} match its brief."])
    except GitHubError as e:
        raise RegisterError(f"the registration was not posted on issue #{number}: {str(e)[-200:]}") from e
    return {"issue": number, "comment": made.get("id"), "url": made.get("html_url")}


def ticket_result(port: PlanStore, sid: str, title: str, kind: str = RESULT) -> Optional[dict[str, Any]]:
    """The newest check of a child's ticket file (kind WRONG: its newest wrong download, {got, want}).

    Args:
        port: the ledger port.
        sid: the child's session.
        title: the ticket file's name.

    Returns:
        {sha256, planSha, problems}; None when the ticket was not checked yet.
    """
    rows = port.rows("SELECT text FROM pl_notes WHERE kind = ? AND target = ? AND sid = ? ORDER BY at DESC, rowid "
                     "DESC LIMIT 1", (kind, title, sid))
    return json.loads(rows[0]["text"]) if rows else None
