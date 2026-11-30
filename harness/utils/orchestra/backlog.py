"""Backlog: the harness issues and drafts left open before plan 179 (96 issues and 9 drafts, as nothing closed them),
closed by the user's word, group by group (orchestra.tidy):
- merged: an open harness issue whose child's pull request (orch/p<N>/<name>) was merged: closed as completed;
- unmerged: an open harness issue whose child was never merged: closed as not planned;
- drafts: an open harness draft (orch/p<N>/... or plan/p<N>) not updated for a day: closed.
A plan still open in this ledger is left whole. The first call reads GitHub and answers one multiSelect form of the
groups (its code names exactly what it shows, kept as a tidy.shown note); the hook keeps each tick as a one-use pass
(tidy_accepts); the next call closes exactly the ticked groups as shown, and names each."""
from __future__ import annotations

import calendar
import hashlib
import json
import re
import time
import uuid
from typing import Any, Callable

from harness.utils.orchestra import tidy
from harness.utils.orchestra.issues import ISSUE_OPEN
from harness.utils.plan import tickets
from harness.utils.shapes import PlanStore

QUESTION = re.compile(r"^Close the old harness issues and drafts of (?P<repos>[^\[\]]+) \[(?P<code>t[0-9a-f]{12})\]\?$")
TITLE = re.compile(r"^\[p(?P<plan>\d+)\] (?P<name>[a-z0-9][a-z0-9-]{0,39}): ")
HEAD = re.compile(r"^(?:orch/p(?P<plan>\d+)/[a-z0-9][a-z0-9-]*|plan/p(?P<own>\d+))$")
GROUPS = {"merged": "Issues of merged children", "unmerged": "Issues of unmerged children", "drafts": "Old drafts"}
KEEP = "Keep all"
QUIET_MS = 24 * 60 * 60 * 1000  # a draft touched in the last day may belong to a plan another session runs
SHOWN = "tidy.shown"  # pl_notes: key = the form's code, text = the groups it showed (JSON)
PAGES = 10  # at most 1000 open issues or pull requests a repository


def pages(github: Callable[..., Any], path: str) -> list[dict[str, Any]]:
    """Every item of a listing, 100 a page.

    Args:
        github: call(method, path, fields) -> the JSON answer.
        path: the listing's endpoint with its query (state=open...).

    Returns:
        The items, in GitHub's order.
    """
    out: list[dict[str, Any]] = []
    for page in range(1, PAGES + 1):
        got = github("GET", f"{path}&per_page=100&page={page}") or []
        out += [i for i in got if isinstance(i, dict)]
        if len(got) < 100:
            break
    return out


def ms_of(stamp: Any) -> int:
    """GitHub's UTC time (2026-11-27T09:30:49Z) in ms; 0 when it reads none."""
    try:
        return calendar.timegm(time.strptime(str(stamp), "%Y-%m-%dT%H:%M:%SZ")) * 1000
    except ValueError:
        return 0


def open_plans(port: PlanStore) -> set[int]:
    """The plan numbers of the tickets still open in this ledger: tidy leaves them whole."""
    out = set()
    for row in port.rows("SELECT DISTINCT sid FROM pl_tickets"):
        ticket = port.ticket(row["sid"]) or {}
        if ticket.get("state") == "open" and tickets.number(ticket):
            out.add(int(tickets.number(ticket)))
    return out


def survey(github: Callable[..., Any], repos: list[str], keep: set[int], now_ms: int) -> dict[str, list[dict[str, Any]]]:
    """The groups of the repositories' open harness issues and drafts.

    Args:
        github: call(method, path, fields) -> the JSON answer.
        repos: the repositories' slugs (owner/name).
        keep: the plan numbers left whole (open here).
        now_ms: now, in ms.

    Returns:
        {group: [{repo, number, plan}]}, each in GROUPS.
    """
    out: dict[str, list[dict[str, Any]]] = {g: [] for g in GROUPS}
    for repo in repos:
        owner = repo.split("/", 1)[0]
        for item in pages(github, f"repos/{repo}/issues?state=open"):
            m = TITLE.match(str(item.get("title") or ""))
            if "pull_request" in item or not m or ISSUE_OPEN not in str(item.get("body") or "") \
                    or int(m["plan"]) in keep:
                continue
            pulls = github("GET", f"repos/{repo}/pulls?state=all&head={owner}:orch/p{m['plan']}/{m['name']}") or []
            group = "merged" if any(isinstance(p, dict) and p.get("merged_at") for p in pulls) else "unmerged"
            out[group].append({"repo": repo, "number": int(item["number"]), "plan": int(m["plan"])})
        for pr in pages(github, f"repos/{repo}/pulls?state=open"):
            h = HEAD.match(str((pr.get("head") or {}).get("ref") or ""))
            plan = int(h["plan"] or h["own"]) if h else 0
            if h and pr.get("draft") and plan not in keep and now_ms - ms_of(pr.get("updated_at")) >= QUIET_MS:
                out["drafts"].append({"repo": repo, "number": int(pr["number"]), "plan": plan})
    return out


def code_of(repos: list[str], groups: dict[str, list[dict[str, Any]]]) -> str:
    """The code of one form: of exactly these repositories and these groups."""
    return "t" + hashlib.sha256(json.dumps([sorted(repos), groups], sort_keys=True).encode("utf-8")).hexdigest()[:12]


def question(repos: list[str], groups: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    """The one multiSelect form: a choice per group that holds anything, and KEEP."""
    shown = [g for g in GROUPS if groups.get(g)]
    return {"question": f"Close the old harness issues and drafts of {', '.join(sorted(repos))} [{code_of(repos, groups)}]?",
            "header": "Tidy", "multiSelect": True,
            "options": [{"label": f"{GROUPS[g]} ({len(groups[g])})",
                         "description": ("closed as completed" if g == "merged" else
                                         "closed as not planned" if g == "unmerged" else "closed, unmerged; quiet a day")
                         + ": " + ", ".join(f"{i['repo'].split('/')[-1]}#{i['number']}" for i in groups[g][:12])
                         + (" ..." if len(groups[g]) > 12 else "")} for g in shown]
            + [{"label": KEEP, "description": "close nothing now"}]}


def tidy_accepts(port: PlanStore, answers: dict[str, str]) -> list[str]:
    """Keep a one-use pass for each group the user ticked in a tidy form; the notes for the model.

    Args:
        port: the harness ledger.
        answers: {form question: the labels the user chose, joined by ", "} of an AskUserQuestion call.

    Returns:
        One note per tidy form answered; KEEP ticked closes nothing, whatever else is ticked.
    """
    notes = []
    for q, label in (answers or {}).items():
        m = QUESTION.match(str(q))
        if not m:
            continue
        picked = [p.strip() for p in str(label).split(",")]
        chosen = [] if KEEP in picked else [g for g, words in GROUPS.items()
                                             if any(p.startswith(words + " (") for p in picked)]
        for group in chosen:
            port.write(lambda con, rec, key=f"{m['code']}:{group}": con.execute(
                "INSERT OR REPLACE INTO pl_asks (sid, key, at, used) VALUES ('', ?, ?, 0)", (key, int(time.time() * 1000))))
        notes.append(f"GATE: the user ticked {', '.join(GROUPS[g] for g in chosen) or 'nothing'} to close "
                     f"[{m['code']}]; run('orchestra', 'tidy', {{repos}}) again, once.")
    return notes


def run(port: PlanStore, sid: str, github: Callable[..., Any], repos: list[str], now_ms: int = 0) -> str:
    """Close the groups the user ticked in the last tidy form of these repositories; with no tick, read GitHub and
    answer the form.

    Args:
        port: the ledger port.
        sid: the session.
        github: call(method, path, fields) -> the JSON answer.
        repos: the repositories' slugs (owner/name).
        now_ms: now, in ms (0: the clock).

    Returns:
        What was closed, the form to ask, or that nothing is left.
    """
    repos = sorted({str(r).strip() for r in repos if re.match(r"^[\w.-]+/[\w.-]+$", str(r).strip())})
    if not repos:
        return "name the repositories to tidy: repos, as owner/name"
    for row in port.rows("SELECT key, text FROM pl_notes WHERE kind = ? AND target = ? ORDER BY at DESC LIMIT 1",
                         (SHOWN, ",".join(repos))):
        code, groups = row["key"], json.loads(row["text"] or "{}")

        def take(con: Any, rec: Any) -> list[str]:
            ticked = [g for g in GROUPS if con.execute("SELECT 1 FROM pl_asks WHERE sid = '' AND key = ? AND used = 0",
                                                       (f"{code}:{g}",)).fetchone()]
            for g in ticked:
                con.execute("UPDATE pl_asks SET used = 1 WHERE sid = '' AND key = ?", (f"{code}:{g}",))
            return ticked
        ticked = port.write(take)
        if ticked:
            lines = []
            for g in ticked:
                for i in groups.get(g, []):
                    said = (tidy.close_pull(github, i["repo"], i["number"]) if g == "drafts" else
                            tidy.close_issue(github, i["repo"], i["number"],
                                             tidy.COMPLETED if g == "merged" else tidy.NOT_PLANNED))
                    lines.append(f"- {i['repo']} (plan {i['plan']}): " + said.replace("Its ", "", 1))
            return f"Closed what the user ticked ({', '.join(GROUPS[g] for g in ticked)}):\n" + "\n".join(lines)
    groups = survey(github, repos, open_plans(port), now_ms or int(time.time() * 1000))
    if not any(groups.values()):
        return f"Nothing to tidy in {', '.join(repos)}: no old harness issue or draft is open."
    code = code_of(repos, groups)
    port.write(lambda con, rec: con.execute(
        "INSERT INTO pl_notes (uid, kind, target, key, text, why, sid, at) VALUES (?, ?, ?, ?, ?, '', ?, ?)",
        (uuid.uuid4().hex, SHOWN, ",".join(repos), code, json.dumps(groups, sort_keys=True), sid,
         int(time.time() * 1000))))
    form = json.dumps({"questions": [question(repos, groups)]}, ensure_ascii=False)
    return ("Which old harness issues and drafts are closed is the user's word. Ask now with AskUserQuestion exactly "
            f"this, and never fill in the answer: {form}. Then run('orchestra', 'tidy', {{repos}}) again, once.")
