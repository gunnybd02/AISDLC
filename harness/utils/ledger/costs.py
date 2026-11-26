"""Costs: the MR cost report, one row per merged MR (docs/12-ledger.md), read from the parent's ledger.

- A merged MR is a pl_notes row of kind mr.merged (target the MR number, text JSON {title, name, plan, child, at}).
  It is linked to a plan by that note's plan, else by the [pNNN] tag in its name or title, else by the plan that was
  open when it was made (link).
- Mode: con (child) when the MR belongs to a child of its plan; cha (parent) for another MR of a plan with children;
  single for an MR of a plan with none or of no plan.
- A plan's own cost (the tokens of its turns, and its tool calls) counts once: on the plan's last MR that is not a
  child's; a plan with no such MR gets a row of its own, and so does a child with no MR (mr is "").
- A child's tokens are those of the Usage line of its last handback comment (pl_notes child.comment); else of a copy
  given once to cost_report and kept (pl_notes child.copy). USD is tokens times list prices (usage.LIST_PRICES).
- A child is one child of one plan: names repeat across plans, so its Usage line and its kept copy (key "97/copyfill")
  are keyed by plan and name.
- The page is one index.html in <into>/.harness-export/report/ with its mode filter inline; no assets/gate.js is
  written (the artifact's own is its password gate); publish_words says the calls that publish it."""
from __future__ import annotations

import html
import json
import re
import time
from pathlib import Path
from typing import Any, Optional

from harness.utils.ledger import usage
from harness.utils.ledger.store import note

MERGED, COMMENT, COPY = "mr.merged", "child.comment", "child.copy"
SINGLE, PARENT, CHILD = "\u0111\u01a1n", "cha", "con"  # the first is "dan" in Vietnamese (single); cha is parent, con is child
TYPES = ("input", "output", "cache_read", "cache_write")
FOLDER = Path(".harness-export") / "report"
TAG = re.compile(r"\[p(\d+)\]")
LEAD = re.compile(r"^\s*(?:\[p\d+\]\s*)?(?:#\d+\s+)?([A-Za-z0-9_-]+):")
FILTER_JS = """<script>
(function () {
  var rows = document.querySelectorAll("tbody tr[data-mode]");
  document.querySelectorAll("[data-show]").forEach(function (b) {
    b.addEventListener("click", function () {
      var mode = b.getAttribute("data-show");
      rows.forEach(function (r) { r.hidden = mode !== "all" && r.getAttribute("data-mode") !== mode; });
    });
  });
})();
</script>"""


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
    return {"input": p_in, "output": p_out, "cache_read": p_read, "cache_write": p_in * 1.25}.get(kind, 0.0) / 1e6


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
    """A usage as numbers for a row: {tokens: {type: n}, toolCalls, usd}, the list-price cost of every model."""
    tokens: dict[str, int] = {}
    usd = 0.0
    for model, kinds in use["tokens"].items():
        for kind, n in kinds.items():
            tokens[kind] = tokens.get(kind, 0) + n
            usd += n * price(model, kind)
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
    for r in port.rows("SELECT target, text, at FROM pl_notes WHERE kind = ? ORDER BY at, rowid", (MERGED,)):
        try:
            body = json.loads(r["text"] or "{}")
        except ValueError:
            body = {}
        body = body if isinstance(body, dict) else {}
        plan = body.get("plan")
        seen.setdefault(str(r["target"]), {
            "number": r["target"], "title": str(body.get("title") or ""), "name": str(body.get("name") or ""),
            "plan": int(plan) if str(plan or "").isdigit() else None, "child": str(body.get("child") or ""),
            "at": int(body.get("at") or r["at"] or 0)})
    return list(seen.values())


def link(mr: dict[str, Any], known: dict[int, dict[str, Any]]) -> tuple[Optional[int], str]:
    """The plan an MR belongs to and how it was found.

    Args:
        mr: one of merged().
        known: plans().

    Returns:
        (plan number or None, "note" for its mr.merged note, "name" for the [pNNN] tag, "open" for the plan open when
        it was made, "" for none).
    """
    if mr["plan"] is not None:
        return mr["plan"], "note"
    tag = TAG.search(mr["name"]) or TAG.search(mr["title"])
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
    """A child's usage: its last handback comment's Usage line, else the copy kept for it; None when neither. A child is
    one child of one plan: another plan's child of the same name is not it.

    Args:
        port: the ledger port.
        plan: the child's plan number.
        child: the child's name.
    """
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
    for r in rows:
        if r["child"]:
            r["kid"] = child_use(port, r["plan"], r["child"]) or empty()
        r["parent"], r["kid"] = totals(r.pop("use")), totals(r["kid"])
        r["usd"] = round(r["parent"]["usd"] + r["kid"]["usd"], 6)
    return rows


def cells(t: dict[str, Any]) -> str:
    """The cells of one cost in a table row: four token counts, tool calls and USD."""
    unsplit = t["tokens"].get("total", 0)
    counts = "".join(f"<td>{t['tokens'].get(k, 0)}</td>" for k in TYPES)
    return f"{counts}<td>{t['toolCalls']}</td><td>${t['usd']:.4f}{'*' if unsplit else ''}</td>"


def render(rows: list[dict[str, Any]]) -> str:
    """The page: a table of the rows with the parent's and the child's tokens, tool calls and USD, a total, and the
    filter by mode, inline.
    """
    head = "".join(f"<th>{k}</th>" for k in (*TYPES, "calls", "USD"))
    body = "".join(
        f"<tr data-mode=\"{r['mode']}\"><td>{html.escape(str(r['mr']))}</td><td>{html.escape(r['title'])}</td>"
        f"<td>{r['mode']}</td><td>{r['plan'] if r['plan'] is not None else ''}</td><td>{html.escape(r['child'])}</td>"
        f"{cells(r['parent'])}{cells(r['kid'])}<td>${r['usd']:.4f}</td></tr>" for r in rows)
    total = sum(r["usd"] for r in rows)
    buttons = "".join(f"<button data-show=\"{m}\">{m}</button> " for m in ("all", SINGLE, PARENT, CHILD))
    return ("<!DOCTYPE html>\n<html lang=\"en\"><head><meta charset=\"utf-8\"><title>MR cost report</title></head><body>\n"
            "<h1>MR cost report</h1>\n<p>One row per merged MR; USD at list prices. A parent's cost counts once, on its "
            "last MR. * = tokens given without a type split, priced at 0.</p>\n"
            f"<p>{buttons}</p>\n<table><thead><tr><th>MR</th><th>title</th><th>mode</th><th>plan</th><th>child</th>"
            f"<th colspan=\"6\">parent</th><th colspan=\"6\">child</th><th>USD</th></tr>\n"
            f"<tr><th></th><th></th><th></th><th></th><th></th>{head}{head}<th></th></tr></thead>\n<tbody>{body}</tbody></table>\n"
            f"<p>Total: ${total:.4f} over {len(rows)} row(s).</p>\n{FILTER_JS}\n</body></html>\n")


def write_page(rows: list[dict[str, Any]], into: str | Path) -> Path:
    """Write the page, one index.html with its mode filter inline, into <into>/.harness-export/report/ (no assets).

    Returns:
        The index.html written, absolute.
    """
    folder = Path(into).resolve() / FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    page = folder / "index.html"
    page.write_text(render(rows), encoding="utf-8")
    return page


def publish_words(page: Path, rows: list[dict[str, Any]], slug: str = "") -> str:
    """The answer: what was written and the calls that publish it (the artifact tool reads the file from disk). Only
    index.html is published: the artifact's own assets/gate.js, the password gate, is never written here and a patch
    republish keeps it.

    Args:
        page: the index.html written.
        rows: the report's rows.
        slug: the artifact to update (given to the call, never kept in a file); empty for a new artifact.
    """
    head = f"MR cost report: {len(rows)} row(s), ${sum(r['usd'] for r in rows):.4f} at list prices, written to {page}.\n"
    files = json.dumps([{"as": "index.html", "path": str(page)}])
    if slug:
        return (head + "Update the artifact (its own assets/gate.js stays):\n"
                f"1. mcp__claude-artifacts__get_artifact {json.dumps({'slug': slug})}\n"
                f"2. mcp__claude-artifacts__publish_files {{\"slug\": {json.dumps(slug)}, \"base_version\": "
                f"\"<the version get_artifact gave>\", \"files\": {files}}}")
    return (head + "Publish it as a new artifact:\n1. mcp__claude-artifacts__guide {\"topic\": \"pages\"}\n"
            f"2. mcp__claude-artifacts__publish_files {{\"title\": \"MR cost report\", \"files\": {files}}}\n"
            "That page has no password gate until its own assets/gate.js is added.")
