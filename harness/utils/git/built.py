"""Built: what was built, PR by PR, read from GitHub's merged pull requests. Each PR's own description is the
record, so no file is edited per feature: .claude/docs/handover.md holds the history up to #411 and no longer grows.
A PR is told by its number, the day it merged, its plan (from its branch plan/pN-, orch/pN/ or harness/pN-, else its
title) and its title, then the part of its body under a "What changed" heading (else the body's first lines), cut to
PART characters."""
from __future__ import annotations

import re
from typing import Any, Callable

# a plan's number: plan/p5-, orch/p6/, harness/p99-, [p7], or the word Plan and a number
PLAN = re.compile(r"/p(\d+)[-/]|\[p(\d+)\]|\b[Pp]lan (\d+)\b")
PAGES = 10  # pages of 100 closed pull requests read at most
LAST = 20  # pull requests told by default
PART = 1500  # characters of a body told
HEAD = re.compile(r"^#{1,6}\s+(.*?)\s*$")
FIRST_LINES = 8  # lines of a body with no "What changed" heading
FROZEN = 411  # the last PR handover.md tells


def plan_of(message: str) -> int:
    """The plan number a merge or a pull request names: in its subject first, then in the rest; 0 for none (the one
    owner: the report's history numbers read it too)."""
    subject, _, rest = message.partition("\n")
    found = PLAN.search(subject) or PLAN.search(rest)
    return int(next(g for g in found.groups() if g)) if found else 0


def merged(github: Callable[..., Any], repo: str, since: int = 0) -> list[dict[str, Any]]:
    """The repository's merged pull requests numbered since or higher, newest first.

    Args:
        github: the GitHub port, github(method, path, fields) -> decoded JSON (utils/git/github.call).
        repo: owner/name.
        since: the lowest number told; 0 for all.

    Returns:
        The pull requests as GitHub gives them.

    Raises:
        whatever github raises (GitHubError): the caller says it.
    """
    found: dict[int, dict[str, Any]] = {}
    for page in range(1, PAGES + 1):
        got = github("GET", f"repos/{repo}/pulls", {"state": "closed", "per_page": 100, "page": page})
        got = got if isinstance(got, list) else []
        for pr in got:
            if isinstance(pr, dict) and pr.get("merged_at") and isinstance(pr.get("number"), int):
                found.setdefault(pr["number"], pr)
        numbers = [pr.get("number") for pr in got if isinstance(pr, dict) and isinstance(pr.get("number"), int)]
        if len(got) < 100 or (numbers and max(numbers) < since):
            break
    return [found[n] for n in sorted(found, reverse=True) if n >= since]


def changed(body: str) -> str:
    """The part of a PR body that says what changed: the lines under a "What changed" heading up to the next heading;
    with no such heading, the body's first lines; cut to PART characters.

    Args:
        body: the PR's description.

    Returns:
        The part, trimmed; "" for an empty body.
    """
    lines = (body or "").replace("\r\n", "\n").split("\n")
    start = next((i for i, line in enumerate(lines) if (m := HEAD.match(line)) and m.group(1).lower() == "what changed"),
                 None)
    if start is None:
        part = [line for line in lines if line.strip()][:FIRST_LINES]
    else:
        part = []
        for line in lines[start + 1:]:
            if HEAD.match(line):
                break
            part.append(line)
    text = "\n".join(part).strip()
    return text if len(text) <= PART else text[:PART].rstrip() + " ..."


def built(github: Callable[..., Any], repo: str, since: int = 0, last: int = LAST) -> list[str]:
    """What was built: the merged pull requests of a repository, newest first.

    Args:
        github: the GitHub port.
        repo: owner/name.
        since: the lowest number told; 0 for all.
        last: how many are told at most.

    Returns:
        Markdown lines: a head line, then per PR a "### #N (day, plan P): title" line and its What changed part.

    Raises:
        whatever github raises (GitHubError).
    """
    prs = merged(github, repo, since)
    told = prs[:max(1, int(last))]
    lines = [f"What was built in {repo}, newest first: {len(told)} of {len(prs)} merged pull request(s)"
             + (f" from #{since}" if since else "") + f". Before #{FROZEN + 1} it is also told in .claude/docs/handover.md."]
    for pr in told:
        ref = str((pr.get("head") or {}).get("ref") or "") if isinstance(pr.get("head"), dict) else ""
        plan = plan_of(f"{ref}\n{pr.get('title') or ''}")
        day = str(pr.get("merged_at") or "")[:10]
        lines += ["", f"### #{pr['number']} ({day}" + (f", plan {plan}" if plan else "") + f"): {pr.get('title') or ''}"]
        part = changed(str(pr.get("body") or ""))
        lines += [part] if part else []
    return lines
