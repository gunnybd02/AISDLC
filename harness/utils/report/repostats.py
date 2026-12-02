"""Repostats (plan 227): the history numbers of a report in one pass over main's merges, the same way every time:
- a PR is a merge on main's first-parent line whose message says "Merge pull request #N", or "(pull request #N)" as a
  child's merge by the orchestra says it (plan 228); its files are the merge
  against its first parent, its commits those of the merged branch that main did not hold yet;
- a feature is a plan: the PRs that name one plan number (plan/pN-, harness/pN- or orch/pN/ in the branch, Plan N, of
  plan N or [pN] in the message); a PR with none is a feature of its own; a code feature touches a file under harness/ outside
  the tests and the skill texts;
- each file has a role (ROLES, the first that matches): handover, tests, docs, gate, wiring, core, other; the old
  paths under .claude/ count as their harness/ ones (the move of PR 148);
- skips: the plans, PRs and path prefixes the caller names (live tests, probes) leave every count; the files of the live
  tests (SKIP_ALWAYS) never count, and a PR left with no file after the path skips is skipped and named (plan 229).
A shallow clone is deepened first (deepen); when that fails, only the merges it holds are counted, and the answer says
so."""
from __future__ import annotations

import math
import re
import statistics
from collections import Counter, defaultdict
from datetime import date
from typing import Any, Iterable

from harness.utils.git.run import run_git

PR = re.compile(r"(?:Merge pull request #|\(pull request #)(\d+)")  # a merge, or a child's: Merge <name> (pull request #N)
PLAN = re.compile(r"/p(\d+)[-/]|\[p(\d+)\]|\b[Pp]lan (\d+)\b")  # plan/p5-, orch/p6/, harness/p99-, [p7], Plan 8
OLD = ((".claude/harness/", "harness/"), (".claude/tests/", "harness/tests/"))
ROLES = (("handover", (".claude/docs/handover.md", "harness/tests/nets/test_handover")),
         ("tests", ("harness/tests/",)),
         ("docs", (".claude/docs/", "harness/mcp/skill_docs/")),
         ("gate", ("harness/gear/translate/", "harness/gear/detect/", "harness/gear/decide/", "harness/nets/")),
         ("wiring", ("harness/mcp/", "harness/assemble/", "harness/gear/rules/", "harness/hooks/", "harness/entry/")),
         ("core", ("harness/utils/",)))
NOT_CODE = ("harness/tests/", "harness/mcp/skill_docs/")
SKIP_ALWAYS = ("orch-probe/", ".harness/")  # the files of the orchestra's live tests: never a feature (plan 229)
FIELD, RECORD = "\x1f", "\x1e"
TOP = 10  # the most touched files listed


def deepen(repo: str) -> str:
    """Fetch the whole history when the clone is shallow.

    Args:
        repo: the repository's root.

    Returns:
        "" for a whole history (as it was, or now); else why it is still shallow, for the answer.
    """
    code, out = run_git(repo, ["rev-parse", "--is-shallow-repository"])
    if code != 0 or out.strip() != "true":
        return ""
    code, out = run_git(repo, ["fetch", "-q", "--unshallow", "origin"], timeout=600)
    return "" if code == 0 else f"the clone is shallow and could not be deepened ({out.strip()[-160:]}): counts cover " \
                                "only the merges it holds"


def path_of(path: str) -> str:
    """A file's path as the harness names it now (an old .claude/ path as its harness/ one)."""
    for old, new in OLD:
        if path.startswith(old):
            return new + path[len(old):]
    return path


def role(path: str) -> str:
    """A file's role: the first of ROLES whose prefixes it starts with; "other" for none."""
    return next((name for name, heads in ROLES if path.startswith(heads)), "other")


def plan_of(message: str) -> int:
    """The plan number a merge names: in its subject first, then in the rest; 0 for none."""
    subject, _, rest = message.partition("\n")
    found = PLAN.search(subject) or PLAN.search(rest)
    return int(next(g for g in found.groups() if g)) if found else 0


def prs(repo: str, branch: str = "main", skip_paths: Iterable[str] = ()) -> list[dict[str, Any]]:
    """Each PR merged on the branch's first-parent line, oldest first.

    Args:
        repo: the repository's root.
        branch: the branch whose merges count.
        skip_paths: path prefixes left out of every PR's files.

    Returns:
        {pr, plan, date, files, commits} per PR; plan 0 when it names none.
    """
    code, out = run_git(repo, ["log", "--reverse", "--first-parent", "--merges",
                               f"--format=%H{FIELD}%cs{FIELD}%B{RECORD}", branch])
    if code != 0:
        raise ValueError(f"the history of {branch} cannot be read: {out.strip()[-200:]}")
    skips = tuple(skip_paths)
    rows = []
    for record in filter(None, (r.strip() for r in out.split(RECORD))):
        sha, day, message = record.split(FIELD, 2)
        number = PR.search(message)
        if not number:
            continue
        _, diff = run_git(repo, ["diff", "--name-only", f"{sha}^1", sha])
        files = sorted({path_of(p) for p in diff.split("\n") if p and not path_of(p).startswith(skips)})
        _, count = run_git(repo, ["rev-list", "--count", f"{sha}^1..{sha}^2"])
        rows.append({"pr": int(number.group(1)), "plan": plan_of(message), "date": day, "files": files,
                     "commits": int(count.strip() or 0)})
    return rows


def stats(values: list[int]) -> dict[str, float]:
    """The median, the 90th percentile (nearest rank) and the largest of some counts; zeros for none."""
    if not values:
        return {"median": 0, "p90": 0, "max": 0}
    ranked = sorted(values)
    return {"median": statistics.median(ranked), "p90": ranked[max(0, math.ceil(0.9 * len(ranked)) - 1)],
            "max": ranked[-1]}


def features(rows: list[dict[str, Any]], skip_plans: Iterable[int] = (),
             skip_prs: Iterable[int] = ()) -> dict[str, dict[str, Any]]:
    """The PRs grouped by plan, the skipped ones left out.

    Args:
        rows: what prs gave.
        skip_plans: plan numbers left out.
        skip_prs: PR numbers left out.

    Returns:
        {key: {plan, prs, files, commits, date}}: key "plan N", or "PR N" for a PR that names no plan.
    """
    plans, numbers = {int(p) for p in skip_plans}, {int(p) for p in skip_prs}
    out: dict[str, dict[str, Any]] = {}
    for row in rows:
        if row["pr"] in numbers or (row["plan"] and row["plan"] in plans):
            continue
        key = f"plan {row['plan']}" if row["plan"] else f"PR {row['pr']}"
        held = out.setdefault(key, {"plan": row["plan"], "prs": [], "files": set(), "commits": 0, "date": row["date"]})
        held["prs"].append(row["pr"])
        held["files"].update(row["files"])
        held["commits"] += row["commits"]
        held["date"] = max(held["date"], row["date"])
    return out


def is_code(feature: dict[str, Any]) -> bool:
    """Whether a feature touches a file under harness/ outside the tests and the skill texts."""
    return any(f.startswith("harness/") and not f.startswith(NOT_CODE) for f in feature["files"])


def week(day: str) -> str:
    """An ISO week, as 2026-W49, of a date written 2026-12-02."""
    year, number, _ = date.fromisoformat(day).isocalendar()
    return f"{year}-W{number:02d}"


def analyze(repo: str, branch: str = "main", skip_plans: Iterable[int] = (), skip_prs: Iterable[int] = (),
            skip_paths: Iterable[str] = ()) -> dict[str, Any]:
    """The history numbers of a report.

    Args:
        repo: the repository's root.
        branch: the branch whose merges count.
        skip_plans: plan numbers left out (live tests, probes).
        skip_prs: PR numbers left out.
        skip_paths: path prefixes left out of every PR's files.

    Returns:
        {note, prs, features, roles, top, weeks, skipped}: counts and their median, p90 and max; each role's share of
        the file touches and of the features; the most touched files; the median files of a code feature per week;
        what was left out: {plans, prs, empty (PRs left with no file), paths}.

    Raises:
        ValueError: the history cannot be read.
    """
    note = deepen(repo)
    paths = tuple(dict.fromkeys(SKIP_ALWAYS + tuple(str(p) for p in skip_paths)))
    rows = prs(repo, branch, paths)
    plans, named = sorted({int(p) for p in skip_plans}), sorted({int(p) for p in skip_prs})
    empty = [r["pr"] for r in rows if not r["files"] and r["pr"] not in named]
    dropped = set(named) | set(empty)
    kept = [r for r in rows if r["pr"] not in dropped and not (r["plan"] and r["plan"] in plans)]
    grouped = features(rows, plans, dropped)
    code = [f for f in grouped.values() if is_code(f)]
    touches = Counter(role(p) for f in code for p in f["files"])
    total = sum(touches.values()) or 1
    seen = Counter(r for f in code for r in {role(p) for p in f["files"]})
    files = Counter(p for f in code for p in f["files"])
    weeks: dict[str, list[int]] = defaultdict(list)
    for f in code:
        weeks[week(f["date"])].append(len(f["files"]))
    return {
        "note": note,
        "prs": {"count": len(kept), "skipped": len(rows) - len(kept), "files": stats([len(r["files"]) for r in kept]),
                "commits": stats([r["commits"] for r in kept])},
        "features": {"count": len(grouped), "code": len(code), "docs_only": len(grouped) - len(code),
                     "files": stats([len(f["files"]) for f in code]),
                     "core": stats([sum(role(p) == "core" for p in f["files"]) for f in code]),
                     "prs": stats([len(f["prs"]) for f in code]), "commits": stats([f["commits"] for f in code]),
                     "at_most_4": sum(len(f["files"]) <= 4 for f in code)},
        "roles": {name: {"touches": round(100 * n / total), "features": round(100 * seen[name] / (len(code) or 1))}
                  for name, n in touches.most_common()},
        "top": [{"file": p, "features": n, "share": round(100 * n / (len(code) or 1))} for p, n in files.most_common(TOP)],
        "weeks": {w: statistics.median(v) for w, v in sorted(weeks.items())},
        "skipped": {"plans": plans, "prs": named, "empty": empty, "paths": list(paths)},
    }


def text(found: dict[str, Any]) -> list[str]:
    """The history numbers as markdown lines: the counts, the roles, the top files and the weeks."""
    p, f = found["prs"], found["features"]
    lines = ([f"Note: {found['note']}."] if found["note"] else []) + [
        f"PRs: {p['count']} ({p['skipped']} skipped); features: {f['count']} ({f['code']} with code, {f['docs_only']} "
        f"docs only); code features within 4 files: {f['at_most_4']}.", "",
        "| Per | Median | p90 | Max |", "| --- | --- | --- | --- |"]
    for label, part in (("files / PR", p["files"]), ("commits / PR", p["commits"]),
                        ("files / code feature", f["files"]), ("core files / code feature", f["core"]),
                        ("PRs / code feature", f["prs"]), ("commits / code feature", f["commits"])):
        lines.append(f"| {label} | {part['median']:g} | {part['p90']:g} | {part['max']:g} |")
    lines += ["", "| Role | Share of file touches | Share of code features |", "| --- | --- | --- |"]
    lines += [f"| {name} | {v['touches']}% | {v['features']}% |" for name, v in found["roles"].items()]
    lines += ["", "| Most touched file | Code features |", "| --- | --- |"]
    lines += [f"| `{t['file']}` | {t['features']} ({t['share']}%) |" for t in found["top"]]
    lines += ["", "Median files per code feature by week: " + ", ".join(f"{w} {m:g}" for w, m in found["weeks"].items())]
    return lines + skipped_lines(found["skipped"])


def skipped_lines(skipped: dict[str, list]) -> list[str]:
    """What a report left out, as one line.

    Args:
        skipped: the skipped part analyze gave.

    Returns:
        One line naming the plans, PRs, PRs left with no file and the paths left out.
    """
    parts = [f"plans {', '.join(map(str, skipped['plans']))}" if skipped["plans"] else "",
             f"PRs {', '.join('#' + str(p) for p in skipped['prs'])}" if skipped["prs"] else "",
             f"PRs with only test files {', '.join('#' + str(p) for p in skipped['empty'])}" if skipped["empty"] else "",
             f"paths {', '.join(skipped['paths'])}"]
    return ["", "Left out: " + "; ".join(p for p in parts if p) + "."]
