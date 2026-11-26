"""The MR cost page (docs/12-ledger.md): one index.html written from the rows of costs.report, and the calls that
publish it.

- The head loads assets/gate.js: the artifact's own password gate, which a patch republish keeps (it is never written
  here), so the republished page stays behind it.
- Columns: MR, date, task, mode, plan, children, six parent cells, six child cells, total USD. The six cells of a cost
  are four token counts, tool calls and USD.
- A filter by the task's text and by mode, a click on a header sorts by that column, and a total row sums the rows
  shown (each once: a plan's own cost is already on one row, costs.report). Every number of a cell is kept raw in its
  data-n, so the page sums and sorts numbers, not text.
- The Vietnamese headers are written as \\u escapes in this file, so no tool changes them."""
from __future__ import annotations

import html
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from harness.utils.ledger.costs import CHILD, PARENT, SINGLE, TYPES

FOLDER = Path(".harness-export") / "report"
GATE = "assets/gate.js"
# Ngay, Viec, Che do, Ke hoach, Cac con, Tong USD; Tat ca (all)
DATE, TASK, MODE, PLAN, KIDS = "Ng\u00e0y", "Vi\u1ec7c", "Ch\u1ebf \u0111\u1ed9", "K\u1ebf ho\u1ea1ch", "C\u00e1c con"
TOTAL, ALL, FIND = "T\u1ed5ng", "T\u1ea5t c\u1ea3", "L\u1ecdc theo vi\u1ec7c"
# Vao, Ra, Cache doc, Cache ghi, Lan goi, USD
CELLS = ("V\u00e0o", "Ra", "Cache \u0111\u1ecdc", "Cache ghi", "L\u1ea7n g\u1ecdi", "USD")
GROUPS = ("Cha", "Con")  # parent, child
HEADERS = ("MR", DATE, TASK, MODE, PLAN, KIDS, *(f"{g}: {c}" for g in GROUPS for c in CELLS), f"{TOTAL} USD")
NUMBERS = range(6, len(HEADERS))  # the columns that are sums of numbers
SCRIPT = """<script>
(function () {
  var body = document.querySelector("tbody");
  var rows = Array.prototype.slice.call(body.querySelectorAll("tr"));
  var find = document.getElementById("find");
  var total = document.getElementById("total");
  var mode = "all";
  function num(r, c) { return parseFloat(r.cells[c].getAttribute("data-n")) || 0; }
  function show() {
    var text = find.value.toLowerCase();
    var shown = rows.filter(function (r) {
      var ok = (mode === "all" || r.getAttribute("data-mode") === mode) && r.getAttribute("data-task").indexOf(text) >= 0;
      r.hidden = !ok;
      return ok;
    });
    total.cells[0].textContent = total.getAttribute("data-label") + " (" + shown.length + ")";
    for (var c = 6; c < total.cells.length + 5; c++) {
      var sum = 0;
      shown.forEach(function (r) { sum += num(r, c); });
      var cell = total.cells[c - 5];
      cell.setAttribute("data-n", sum);
      cell.textContent = cell.getAttribute("data-usd") ? "$" + sum.toFixed(4) : String(Math.round(sum));
    }
  }
  document.querySelectorAll("[data-show]").forEach(function (b) {
    b.addEventListener("click", function () { mode = b.getAttribute("data-show"); show(); });
  });
  find.addEventListener("input", show);
  var up = {};
  document.querySelectorAll("thead th").forEach(function (th, c) {
    th.addEventListener("click", function () {
      up[c] = !up[c];
      var numeric = c >= 6;
      rows.sort(function (a, b) {
        var x = numeric ? num(a, c) : a.cells[c].textContent;
        var y = numeric ? num(b, c) : b.cells[c].textContent;
        var d = numeric ? x - y : x.localeCompare(y);
        return up[c] ? d : -d;
      });
      rows.forEach(function (r) { body.appendChild(r); });
    });
  });
  show();
})();
</script>"""


def day(ms: Any) -> str:
    """A time in ms as its day (UTC, 2026-11-26); "" for none."""
    try:
        return datetime.fromtimestamp(int(ms) / 1000, timezone.utc).strftime("%Y-%m-%d") if int(ms) > 0 else ""
    except (ValueError, OverflowError, OSError):
        return ""


def cells(t: dict[str, Any]) -> str:
    """The six cells of one cost: four token counts, tool calls and USD, each with its raw number in data-n."""
    unsplit = t["tokens"].get("total", 0)
    counts = "".join(f"<td data-n=\"{t['tokens'].get(k, 0)}\">{t['tokens'].get(k, 0)}</td>" for k in TYPES)
    return (f"{counts}<td data-n=\"{t['toolCalls']}\">{t['toolCalls']}</td>"
            f"<td data-n=\"{t['usd']}\">${t['usd']:.4f}{'*' if unsplit else ''}</td>")


def sums(rows: list[dict[str, Any]]) -> list[float]:
    """The sum of every number column over rows, each row once: parent cells, child cells and total USD."""
    out = []
    for key in ("parent", "kid"):
        out += [sum(r[key]["tokens"].get(k, 0) for r in rows) for k in TYPES]
        out += [sum(r[key]["toolCalls"] for r in rows), round(sum(r[key]["usd"] for r in rows), 6)]
    return out + [round(sum(r["usd"] for r in rows), 6)]


def render(rows: list[dict[str, Any]]) -> str:
    """The page: the table of the rows, the filters, the total row and the script, behind the password gate."""
    head = "".join(f"<th>{html.escape(h)}</th>" for h in HEADERS)
    body = "".join(
        f"<tr data-mode=\"{r['mode']}\" data-task=\"{html.escape((r['title'] + ' ' + r['child']).lower(), quote=True)}\">"
        f"<td>{html.escape(str(r['mr']))}</td><td>{day(r['at'])}</td><td>{html.escape(r['title'])}</td>"
        f"<td>{r['mode']}</td><td>{r['plan'] if r['plan'] is not None else ''}</td><td>{html.escape(r['child'])}</td>"
        f"{cells(r['parent'])}{cells(r['kid'])}<td data-n=\"{r['usd']}\">${r['usd']:.4f}</td></tr>" for r in rows)
    money = {5, 11, 12}  # the USD cells among the 13 sums: parent USD, child USD, total USD
    foot = "".join(f"<td data-n=\"{n}\"{' data-usd=\"1\"' if i in money else ''}>"
                   f"{'$%.4f' % n if i in money else int(n)}</td>" for i, n in enumerate(sums(rows)))
    buttons = "".join(f"<button data-show=\"{m}\">{label}</button> "
                      for m, label in (("all", ALL), (SINGLE, SINGLE), (PARENT, PARENT), (CHILD, CHILD)))
    return ("<!DOCTYPE html>\n<html lang=\"vi\"><head><meta charset=\"utf-8\"><title>MR cost report</title>\n"
            f"<script src=\"{GATE}\"></script></head><body>\n"
            "<h1>MR cost report</h1>\n<p>One row per merged MR; USD at list prices. A parent's cost counts once, on its "
            "last MR. * = tokens given without a type split, priced at 0.</p>\n"
            f"<p>{buttons}<input id=\"find\" type=\"search\" placeholder=\"{html.escape(FIND)}\"></p>\n"
            f"<table><thead><tr>{head}</tr></thead>\n<tbody>{body}</tbody>\n"
            f"<tfoot><tr id=\"total\" data-label=\"{TOTAL}\"><td colspan=\"6\">{TOTAL} ({len(rows)})</td>{foot}</tr></tfoot>"
            f"</table>\n{SCRIPT}\n</body></html>\n")


def write_page(rows: list[dict[str, Any]], into: str | Path) -> Path:
    """Write the page, one index.html, into <into>/.harness-export/report/ (no assets: the gate is the artifact's own).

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
    index.html is published: the artifact's own assets/gate.js, the password gate the page loads, is never written here
    and a patch republish keeps it.

    Args:
        page: the index.html written.
        rows: the report's rows.
        slug: the artifact to update (given to the call, never kept in a file); empty for a new artifact.
    """
    head = f"MR cost report: {len(rows)} row(s), ${sum(r['usd'] for r in rows):.4f} at list prices, written to {page}.\n"
    files = json.dumps([{"as": "index.html", "path": str(page)}])
    if slug:
        return (head + "Update the artifact (its own assets/gate.js stays, so the password gate guards the page):\n"
                f"1. mcp__claude-artifacts__get_artifact {json.dumps({'slug': slug})}\n"
                f"2. mcp__claude-artifacts__publish_files {{\"slug\": {json.dumps(slug)}, \"base_version\": "
                f"\"<the version get_artifact gave>\", \"files\": {files}}}")
    return (head + "Publish it as a new artifact:\n1. mcp__claude-artifacts__guide {\"topic\": \"pages\"}\n"
            f"2. mcp__claude-artifacts__publish_files {{\"title\": \"MR cost report\", \"files\": {files}}}\n"
            "That page has no password gate until its own assets/gate.js is added.")
