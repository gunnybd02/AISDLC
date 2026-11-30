"""Costs: the MR cost report, one row per merged MR (docs/12-ledger.md), read from the parent's ledger.

- A merged MR is a pl_notes row of kind mr.merged (target the MR number, text JSON {title, name, plan, child, at}).
  It is linked to a plan by that note's desk id (one per plan across revisions), else its plan, else by the [pNNN] tag
  in its name or title, else by the plan that was open when it was made (link).
- Mode: con (child) when the MR belongs to a child of its plan; cha (parent) for another MR of a plan with children;
  single for an MR of a plan with none or of no plan.
- A plan's own cost (the tokens of its turns, and its tool calls) counts once: on the plan's last MR that is not a
  child's; a plan with no such MR gets a row of its own, and so does a child with no MR (mr is "").
- A child's tokens are a lane's own rows (lanecost.use); else those of the Usage line of its last handback comment
  (pl_notes child.comment); else of a copy given once to cost_report and kept (pl_notes child.copy). USD is tokens times list prices (usage.LIST_PRICES).
- A child is one child of one plan: names repeat across plans, so its Usage line and its kept copy (key "97/copyfill")
  are keyed by plan and name.
- cost_report also reads the repository's merged pull requests from GitHub (import_merged) and keeps each once as a
  mr.merged note: target the repository, key the number (as orchestra's land.merged_note writes it); its branch
  orch/pNNN/<child> names its plan and child.
- Turns and tool calls tied to no plan are one row of their own (plan None, mr "").
- The page (columns, filter, sort, total, the password gate's assets/gate.js) is utils/ledger/costpage.py."""
from __future__ import annotations

import json
import re
import time
from datetime import datetime
from typing import Any, Callable, Optional

from harness.utils.ledger import childcost, lanecost, usage
from harness.utils.ledger.store import note

MERGED, COMMENT, COPY = "mr.merged", "child.comment", "child.copy"
SINGLE, PARENT, CHILD = "\u0111\u01a1n", "cha", "con"  # the first is "dan" in Vietnamese (single); cha is parent, con is child
TYPES = ("input", "output", "cache_read", "cache_write")  # the page shows four; cache_write_1h is priced in price()
BRANCH = re.compile(r"^orch/p(\d+)/([A-Za-z0-9_-]+)$")  # a child's branch: its plan and its name
PAGES = 10  # pages of 100 closed pull requests read from GitHub
TAG = re.compile(r"\[p(\d+)\]")
LEAD = re.compile(r"^\s*(?:\[p\d+\]\s*)?(?:#\d+\s+)?([A-Za-z0-9_-]+):")


def empty() -> dict[str, Any]:
    """A cost of nothing: {tokens: {model: {token type: n}}, toolCalls: 0}."""
    return {"tokens": {}, "toolCalls": 0}


def price(model: str, kind: str) -> float:
    """The list price of a token type in USD per token; 0 for a model with no price.

    Args:
        model: the model id.
        kind: a token type (TYPES).
    """
    found = usage.LIST_PRICES.get(model)
    if not found:
        return 0.0
    p_in, p_out, p_read = found
    return {"input": p_in, "output": p_out, "cache_read": p_read, "cache_write": p_in * 1.25,
            "cache_write_1h": p_in * 2}.get(kind, 0.0) / 1e6


def split(use: Any) -> dict[str, Any]:
    """A usage as the ledger and the handbacks give it, made safe: {tokens: {model: {type: n}}, toolCalls}. A total
    per model with no type split (the Usage line before it was split) is kept as one "total" type, at no price.

    Args:
        use: a dict {tokens, toolCalls}, or anything else (gives the empty usage).
    """
    out = empty()
    if not isinstance(use, dict):
        return out
    for model, kinds in (use.get("tokens") or {}).items() if isinstance(use.get("tokens"), dict) else []:
        if isinstance(kinds, int) and not isinstance(kinds, bool):
            kinds = {"total": kinds}
        if isinstance(kinds, dict):
            out["tokens"][str(model)] = {str(k): v for k, v in kinds.items()
                                         if isinstance(v, int) and not isinstance(v, bool) and v > 0}
    calls = use.get("toolCalls")
    out["toolCalls"] = calls if isinstance(calls, int) and not isinstance(calls, bool) else 0
    return out


def totals(use: dict[str, Any]) -> dict[str, Any]:
    """A usage as numbers for a row: {tokens: {type: n}, toolCalls, usd}, the list-price cost of every model. Each type
    is priced first; then the 1-hour cache writes join cache_write in the counts, since the page shows four types."""
    tokens: dict[str, int] = {}
    usd = 0.0
    for model, kinds in use["tokens"].items():
        for kind, n in kinds.items():
            tokens[kind] = tokens.get(kind, 0) + n
            usd += n * price(model, kind)
    if "cache_write_1h" in tokens:  # after pricing: both lifetimes are the page's one cache-write column
        tokens["cache_write"] = tokens.get("cache_write", 0) + tokens.pop("cache_write_1h")
    return {"tokens": tokens, "toolCalls": use["toolCalls"], "usd": round(usd, 6)}


def plans(port: Any) -> dict[int, dict[str, Any]]:
    """The desk plans that were approved, by plan number (the ref of the first approval, kept across revisions).

    Returns:
        {number: {desk, refs (every approved ref), at (first approval), end (delivered or dropped time, or None)}}.
    """
    out: dict[int, dict[str, Any]] = {}
    desks = [r["plan_id"] for r in port.rows("SELECT DISTINCT plan_id FROM pl_plan_events WHERE event = 'approved'")]
    for desk in desks:
        approved = port.rows("SELECT ref, at FROM pl_plan_events WHERE plan_id = ? AND event = 'approved' "
                             "AND ref IS NOT NULL ORDER BY n", (desk,))
        if not approved:
            continue
        ended = port.rows("SELECT MIN(at) AS at FROM pl_plan_events WHERE plan_id = ? AND event IN "
                          "('delivered', 'dropped')", (desk,))
        out[int(approved[0]["ref"])] = {"desk": desk, "refs": [int(r["ref"]) for r in approved],
                                        "at": approved[0]["at"], "end": ended[0]["at"] if ended else None}
    return out


def merged(port: Any) -> list[dict[str, Any]]:
    """The merged MRs the ledger noted (kind mr.merged), once each by number, oldest first.

    Returns:
        [{number, title, name, plan (int or None), child, at}].
    """
    seen: dict[str, dict[str, Any]] = {}
    for r in port.rows("SELECT target, key, text, at FROM pl_notes WHERE kind = ? ORDER BY at, rowid", (MERGED,)):
        try:
            body = json.loads(r["text"] or "{}")
        except ValueError:
            body = {}
        body = body if isinstance(body, dict) else {}
        plan = body.get("plan")
        number = str(r["key"] or body.get("number") or "") if "/" in str(r["target"]) else str(r["target"])
        if not number:
            continue
        seen.setdefault(number, {
            "number": number, "title": str(body.get("title") or ""), "name": str(body.get("name") or ""),
            "plan": int(plan) if str(plan or "").isdigit() else None, "child": str(body.get("child") or ""),
            "desk": str(body.get("desk") or ""),
            "at": int(body.get("at") or body.get("mergedAt") or r["at"] or 0)})
    return list(seen.values())


def stamp(iso: Any) -> int:
    """GitHub's time (2026-11-26T08:44:01Z) as ms; 0 when it is not one."""
    try:
        return int(datetime.fromisoformat(str(iso).replace("Z", "+00:00")).timestamp() * 1000)
    except ValueError:
        return 0


def import_merged(port: Any, repo: str, github: Callable[..., Any]) -> list[str]:
    """Read the repository's merged pull requests from GitHub and keep each once as a mr.merged note (target the
    repository, key the number): one already noted, by orchestra's merge or by an earlier call, is left as it is.

    Args:
        port: the ledger port.
        repo: owner/name.
        github: the GitHub port, github(method, path, fields) -> decoded JSON (utils/git/github.call).

    Returns:
        The numbers newly kept.

    Raises:
        whatever github raises (GitHubError): the caller says it and goes on with what the ledger has.
    """
    found: dict[str, dict[str, Any]] = {}
    for page in range(1, PAGES + 1):
        got = github("GET", f"repos/{repo}/pulls", {"state": "closed", "per_page": 100, "page": page})
        got = got if isinstance(got, list) else []
        for pr in got:
            if isinstance(pr, dict) and pr.get("merged_at") and isinstance(pr.get("number"), int):
                found.setdefault(str(pr["number"]), pr)
        if len(got) < 100:
            break
    have = {str(r["key"]) for r in port.rows("SELECT key FROM pl_notes WHERE kind = ? AND target = ?", (MERGED, repo))}
    have |= {str(r["target"]) for r in port.rows("SELECT target FROM pl_notes WHERE kind = ?", (MERGED,))}
    new: dict[str, str] = {}
    for number, pr in sorted(found.items(), key=lambda kv: int(kv[0])):
        if number in have:
            continue
        ref = str(((pr.get("head") or {}) if isinstance(pr.get("head"), dict) else {}).get("ref") or "")
        made = BRANCH.match(ref)
        at = stamp(pr.get("merged_at"))
        new[number] = json.dumps({"number": int(number), "title": str(pr.get("title") or ""), "name": ref, "at": at,
                                  "mergedAt": at, "repo": repo, "desk": "", "plan": int(made[1]) if made else None,
                                  "child": made[2] if made else ""}, sort_keys=True)
    if new:
        port.write(lambda con, rec: [note(con, MERGED, repo, number, text, None, int(time.time() * 1000))
                                     for number, text in new.items()])
    return list(new)


def unplanned(port: Any) -> dict[str, Any]:
    """What turns tied to no plan spent: their tokens, and the tool calls with no plan (a usage with no turn is tied to
    none either)."""
    use = empty()
    for r in port.rows("SELECT u.model AS model, u.token_type AS kind, SUM(u.tokens) AS n FROM pl_usage u LEFT JOIN pl_turns t "
                       "ON t.sid = u.sid AND t.n = u.turn WHERE t.plan_id IS NULL OR t.plan_id = 0 "
                       "GROUP BY u.model, u.token_type"):
        use["tokens"].setdefault(r["model"] or "", {})[r["kind"]] = r["n"]
    use["toolCalls"] = port.rows("SELECT COUNT(*) AS n FROM act_tool_calls WHERE plan_id IS NULL OR plan_id = 0")[0]["n"]
    return use


def link(mr: dict[str, Any], known: dict[int, dict[str, Any]]) -> tuple[Optional[int], str]:
    """The plan an MR belongs to and how it was found: the plan of its note's desk id first (one desk id per plan across
    revisions: a note kept with a revision's id, #285 as 127, still finds plan 126), then its note's plan, then its
    [pNNN] tag or orch/pNNN branch, then the plan open when it was made.

    Args:
        mr: one of merged().
        known: plans().

    Returns:
        (plan number or None, "note" for its mr.merged note, "name" for the [pNNN] tag, "open" for the plan open when
        it was made, "" for none).
    """
    desk = [n for n, p in known.items() if mr.get("desk") and p["desk"] == mr["desk"]]
    if desk:
        return desk[0], "note"
    if mr["plan"] is not None:
        return mr["plan"], "note"
    tag = TAG.search(mr["name"]) or TAG.search(mr["title"])
    branch = BRANCH.match(mr["name"])
    if branch and not tag:
        return int(branch.group(1)), "name"
    if tag:
        return int(tag.group(1)), "name"
    open_then = [(p["at"], n) for n, p in known.items() if p["at"] <= mr["at"] and (p["end"] is None or p["end"] >= mr["at"])]
    return (max(open_then)[1], "open") if open_then else (None, "")


def children_of(port: Any, plan: int) -> list[str]:
    """The names of the children of a plan, once each, as the story keeps them."""
    return list(dict.fromkeys(r["name"] for r in port.rows(
        "SELECT name FROM pl_children WHERE plan_id = ? ORDER BY at, rowid", (plan,))))


def plan_use(port: Any, info: dict[str, Any]) -> dict[str, Any]:
    """What a plan's own session spent: the tokens of the turns it was in and the tool calls of its plan ids."""
    refs = info["refs"]
    marks = ",".join("?" * len(refs))
    use = empty()
    for r in port.rows(f"SELECT u.model AS model, u.token_type AS kind, SUM(u.tokens) AS n FROM pl_usage u JOIN pl_turns t "
                       f"ON t.sid = u.sid AND t.n = u.turn WHERE t.plan_id IN ({marks}) GROUP BY u.model, u.token_type",
                       tuple(refs)):
        use["tokens"].setdefault(r["model"] or "", {})[r["kind"]] = r["n"]
    use["toolCalls"] = port.rows(f"SELECT COUNT(*) AS n FROM act_tool_calls WHERE plan_id IN ({marks})", tuple(refs))[0]["n"]
    return use


def holders(port: Any, child: str) -> list[int]:
    """The plans that have a child of this name, oldest first (a name repeats across plans)."""
    return [r["plan_id"] for r in port.rows(
        "SELECT plan_id, MIN(at) AS at FROM pl_children WHERE name = ? GROUP BY plan_id ORDER BY at, plan_id", (child,))]


def comment_plan(port: Any, child: str, at: int) -> Optional[int]:
    """The plan a comment of a child belongs to: of the plans that have a child of this name, the last one approved
    by the time the comment was kept (the first when it was kept before all of them)."""
    known, have = plans(port), holders(port, child)
    before = [(known[p]["at"], p) for p in have if p in known and known[p]["at"] <= at]
    return max(before)[1] if before else have[0] if have else None


def copy_key(port: Any, key: Any) -> Optional[str]:
    """A copy's key as "plan/name": a key with its plan as it is; a bare name only when one plan has that child."""
    text = str(key)
    if "/" in text:
        plan, name = text.split("/", 1)
        return f"{int(plan)}/{name}" if plan.isdigit() and name else None
    have = holders(port, text)
    return f"{have[0]}/{text}" if len(have) == 1 else None


def child_use(port: Any, plan: Any, child: str) -> Optional[dict[str, Any]]:
    """A child's usage: a lane's own token rows first (lanecost.use, plan 199), else its last handback comment's Usage
    line, else the copy kept for it; None when none. A child is one child of one plan: another plan's child of the same
    name is not it.

    Args:
        port: the ledger port.
        plan: the child's plan number.
        child: the child's name.
    """
    lane = lanecost.use(port, plan, child)
    if lane is not None:
        return split(lane)
    for r in reversed(port.rows("SELECT text, at FROM pl_notes WHERE kind = ? AND key = ? ORDER BY at, rowid", (COMMENT, child))):
        if comment_plan(port, child, int(r["at"] or 0)) != plan:
            continue
        try:
            body = json.loads(r["text"] or "{}")
        except ValueError:
            continue
        if isinstance(body, dict) and body.get("from") == child:
            found = usage.parse_line(str(body.get("body") or ""))
            if found is not None:
                return split(found)
    for r in reversed(port.rows("SELECT text FROM pl_notes WHERE kind = ? AND target = ? ORDER BY at, rowid", (COPY, f"{plan}/{child}"))):
        try:
            return split(json.loads(r["text"]))
        except ValueError:
            continue
    return None


def keep_copies(port: Any, given: Any) -> list[str]:
    """Keep the usage copies given for children, once each: a copy kept already for a child of a plan is left as it is.

    Args:
        port: the ledger port.
        given: {"plan/name" (97/copyfill): {tokens, toolCalls}}; a bare name is taken when only one plan has that child.

    Returns:
        The keys newly kept, as "plan/name".
    """
    new: dict[str, Any] = {}
    for key, use in (given.items() if isinstance(given, dict) else []):
        full = copy_key(port, key)
        if full and isinstance(use, dict) and full not in new and not port.rows(
                "SELECT 1 AS x FROM pl_notes WHERE kind = ? AND target = ? LIMIT 1", (COPY, full)):
            new[full] = use
    if new:
        port.write(lambda con, rec: [note(con, COPY, full, "usage", json.dumps(split(use), ensure_ascii=False),
                                          None, int(time.time() * 1000)) for full, use in new.items()])
    return list(new)


def report(port: Any) -> list[dict[str, Any]]:
    """The rows of the report, oldest MR first, then the plans and children with no MR.

    Returns:
        [{mr, title, mode, plan, child, via, parent: totals, kid: totals, usd}], parent and kid as totals() gives.
    """
    known = plans(port)
    rows: list[dict[str, Any]] = []
    for mr in merged(port):
        plan, via = link(mr, known)
        kids = children_of(port, plan) if plan is not None else []
        child = mr["child"] or (LEAD.match(mr["name"] or mr["title"]) or [None, ""])[1]
        child = child if child in kids else ""
        mode = CHILD if child else PARENT if kids else SINGLE
        rows.append({"mr": mr["number"], "title": mr["title"], "mode": mode, "plan": plan, "child": child, "via": via,
                     "at": mr["at"], "use": empty(), "kid": empty()})
    for number, info in known.items():  # a plan's own cost, once, on its last MR that is not a child's
        own = [r for r in rows if r["plan"] == number and r["mode"] != CHILD]
        kids = children_of(port, number)
        if own:
            max(own, key=lambda r: r["at"])["use"] = plan_use(port, info)
        elif not any(r["plan"] == number for r in rows) or kids or plan_use(port, info)["tokens"]:
            rows.append({"mr": "", "title": f"plan {number} (no MR)", "mode": PARENT if kids else SINGLE, "plan": number,
                         "child": "", "via": "", "at": info["at"], "use": plan_use(port, info), "kid": empty()})
        for name in kids:
            if not any(r["plan"] == number and r["child"] == name for r in rows):
                rows.append({"mr": "", "title": f"{name} (no MR)", "mode": CHILD, "plan": number, "child": name, "via": "",
                             "at": info["at"], "use": empty(), "kid": empty()})
    loose = unplanned(port)  # the turns and calls tied to no plan: one row
    if loose["tokens"] or loose["toolCalls"]:
        rows.append({"mr": "", "title": "no plan (turns tied to no plan)", "mode": SINGLE, "plan": None, "child": "",
                     "via": "", "at": 0, "use": loose, "kid": empty()})
    for r in rows:
        kept = childcost.record(port, r["plan"], r["child"]) if r["child"] else None
        if kept:  # the platform's record of the whole session comes first; its cost_usd is the child's USD
            handed = child_use(port, r["plan"], r["child"]) or empty()  # the record has no tool calls: the handback's or copy's
            r["kid"] = {**split(kept), "toolCalls": handed["toolCalls"]}
        elif r["child"]:
            r["kid"] = child_use(port, r["plan"], r["child"]) or empty()
        r["parent"], r["kid"] = totals(r.pop("use")), totals(r["kid"])
        if kept:
            r["kid"]["usd"] = round(kept["cost_usd"], 6)
        r["usd"] = round(r["parent"]["usd"] + r["kid"]["usd"], 6)
    return rows
