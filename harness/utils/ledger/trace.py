"""Trace (plan 188, Look-back step 3): a commit, or the commit that last changed a line of a file, led to its plan.

The links, in order, each named in the answer:
1. its commit in the ledger (rec_commits: the plan step_done or git.commit made it for), then in the memory (a copy's
   plan id read back through mem_plan_ids, by the copy's session);
2. the merge that brought it into the base, the oldest merge on its ancestry path: a plan's "Merge pull request #N of
   plan P" (utils/plan/ship.py), a child's "Merge <name> (pull request #N)" (utils/orchestra/land.py) through that pull
   request's mr.merged note, or GitHub's own "Merge pull request #N from owner/orch/p<P>/..." or ".../plan/p<P>";
3. its own subject: a child's commit starts "#N name: " (utils/orchestra/brief.py), and issue #N is titled
   "[p<P>] name: ..." on GitHub.
Plan numbers of links 2 and 3 are the numbers of the ledger that made them: the ledger's plan of that number is told
first. Read only: the clone's history is read, never changed."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Callable, Optional

from harness.utils.git.github import GitHubError
from harness.utils.git.run import GitError, git, run_git
from harness.utils.ledger import story

OF_PLAN = re.compile(r"^Merge pull request #(\d+) of plan (\d+)")
CHILD_MERGE = re.compile(r"^Merge ([a-z0-9][a-z0-9-]*) \(pull request #(\d+)\)")
FORGE_MERGE = re.compile(r"^Merge pull request #(\d+) from \S+?/(?:orch/p(\d+)/\S+|plan/p(\d+))\b")
CHILD_SUBJECT = re.compile(r"^#(\d+) ([a-z0-9][a-z0-9-]*): ")
ISSUE_TITLE = re.compile(r"^\[p(\d+)\] ")


def trace(ledger: str | Path, clone: str, sha: str = "", path: str = "", line: int = 0, base: str = "",
          github: Optional[Callable[..., Any]] = None, slug: str = "") -> str:
    """The plan a commit (or a file's line) belongs to, and the link that found it.

    Args:
        ledger: the ledger's path (the memory is beside it).
        clone: the clone whose history holds the commit.
        sha: the commit (any unique prefix).
        path: a file of the clone, with line: the commit that last changed that line is traced.
        line: the line's number, from 1.
        base: the branch merges go into ("" for main, else HEAD).
        github: call(method, path, fields) -> JSON, for issue titles; None reads no GitHub.
        slug: the repository's owner/name on GitHub ("" reads no GitHub).

    Returns:
        One or two lines for the model.
    """
    try:
        if path:
            sha = str(git(clone, "blame", "-L", f"{int(line)},{int(line)}", "--porcelain", "--", path)).split()[0]
        full = str(git(clone, "rev-parse", "--verify", f"{sha}^{{commit}}")).strip()
        subject = str(git(clone, "log", "-1", "--format=%s", full)).strip()
    except (GitError, IndexError) as e:
        return f"{sha or path} cannot be read in {clone}: {str(e)[-200:]}"
    head = f'{full[:12]} "{subject}"'
    for where, desk in committed(ledger, full):
        return said(ledger, head, story.find(ledger, desk=desk), f"its commit in the {where}")
    merge = brought_in(clone, full, base or ("main" if has(clone, "main") else "HEAD"))
    if merge:
        found, how = by_merge(ledger, merge)
        if found:
            return said(ledger, head, found, f"the merge that brought it in: {merge}{how}")
    m = CHILD_SUBJECT.match(subject)
    if m and github and slug:
        try:
            title = str((github("GET", f"repos/{slug}/issues/{int(m.group(1))}") or {}).get("title") or "")
        except GitHubError:
            title = ""
        t = ISSUE_TITLE.match(title)
        if t:
            return said(ledger, head, story.find(ledger, plan=int(t.group(1))),
                        f"its subject: issue #{m.group(1)} is titled {title}")
    return (f"{head}: no link found: no plan of the ledger or the memory holds it, no merge into the base names a plan"
            + (f", and its subject names issue #{m.group(1)} of child {m.group(2)} but GitHub was not read or names no "
               "plan" if m else ", and its subject names no child's issue") + ".")


def has(clone: str, branch: str) -> bool:
    """Whether the clone has a local branch of that name."""
    try:
        git(clone, "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}")
        return True
    except GitError:
        return False


def committed(ledger: str | Path, full: str) -> list[tuple[str, str]]:
    """[(where, desk id)] of the plans whose commits hold this sha: the ledger's, then the memory's."""
    out = []
    for where, path in story.places(ledger):
        r = story.Reader(path)
        if where == "ledger":
            rows = r.rows("SELECT e.plan_id AS desk FROM rec_commits c JOIN pl_plan_events e ON e.event = 'approved' "
                          "AND e.ref = c.plan_id WHERE c.commit_sha = ?", (full,))
        else:
            rows = r.rows("SELECT e.plan_id AS desk FROM rec_commits c JOIN mem_plan_ids m ON m.new = c.plan_id JOIN "
                          "rec_plans p ON p.id = c.plan_id JOIN pl_plan_events e ON e.event = 'approved' AND e.ref = "
                          "m.old AND e.sid = p.sid WHERE c.commit_sha = ?", (full,))
        out += [(where, row["desk"]) for row in rows]
    return out


def brought_in(clone: str, full: str, base: str) -> str:
    """The subject of the merge that brought the commit into base: the oldest merge on its ancestry path whose first
    parent does not hold it yet (a commit made on base itself was brought in by no merge), or the commit's own subject
    when it is such a merge itself; "" when none, or when that merge names no plan or child.

    Args:
        clone: the clone.
        full: the commit's full sha.
        base: the branch merges go into.

    Returns:
        The merge's subject, or "".
    """
    try:
        own = str(git(clone, "log", "-1", "--format=%P%x09%s", full)).strip().split("\t", 1)
        merges = str(git(clone, "log", "--merges", "--ancestry-path", "--reverse", "--format=%H%x09%s", f"{full}..{base}"))
    except GitError:
        return ""
    if len(own) == 2 and len(own[0].split()) > 1 and matches(own[1]):
        return own[1]
    for row in merges.splitlines():
        sha, _, subject = row.partition("\t")
        if run_git(clone, ["merge-base", "--is-ancestor", full, f"{sha}^1"])[0] != 0:  # this merge brought it in
            return subject if matches(subject) else ""
    return ""


def matches(subject: str) -> bool:
    """Whether a merge subject names a plan or a child's pull request."""
    return bool(OF_PLAN.match(subject) or CHILD_MERGE.match(subject) or FORGE_MERGE.match(subject))


def by_merge(ledger: str | Path, subject: str) -> tuple[list[story.Found], str]:
    """The plan a merge subject names, and words to add: a plan's number, or a child's pull request's mr.merged note."""
    m = OF_PLAN.match(subject)
    if m:
        return story.find(ledger, plan=int(m.group(2))), ""
    m = FORGE_MERGE.match(subject)
    if m:
        return story.find(ledger, plan=int(m.group(2) or m.group(3))), ""
    m = CHILD_MERGE.match(subject)
    if not m:
        return [], ""
    for where, path in story.places(ledger):
        for row in story.Reader(path).rows("SELECT text FROM pl_notes WHERE kind = 'mr.merged' AND key = ? ORDER BY at "
                                           "DESC", (m.group(2),)):
            kept = json.loads(row["text"] or "{}")
            if kept.get("child") == m.group(1):
                found = (story.find(ledger, desk=kept["desk"]) if kept.get("desk") else []) or (
                    story.find(ledger, plan=int(kept["plan"])) if kept.get("plan") else [])
                if found:
                    return found, f", the merge of child {m.group(1)}"
    return [], ""


def said(ledger: str | Path, head: str, found: list[story.Found], how: str) -> str:
    """The answer for a commit whose plan was found: its plan in one line, the link, and how to read its story."""
    if not found:
        return f"{head}: {how} names a plan that is in neither this ledger nor the memory: lookback.plan names its copy."
    f = found[0]
    rows = story.Reader(f.path).rows("SELECT items FROM pl_plan_revs WHERE plan_id = ? ORDER BY rev DESC LIMIT 1",
                                     (f.desk,))
    title = json.loads(rows[0]["items"]).get("title", "") if rows else ""
    return (f'{head}: plan {f.number} "{title}" ({f.desk}), found by {how}.\n'
            f"Its story: lookback.plan {json.dumps({'id': f.desk})}.")
