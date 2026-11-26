"""The generic page filler: a report page from a predefined HTML template and a data dict, with no model.

A template is templates/<name>.html, next to this file. Its placeholders:

- {{key}}: the value of key, escaped for HTML (None is "").
- {{usd:key}}: the value as US dollars, $0.0000.
- {{int:key}}: the value as a whole number.
- <!--each key--> ... <!--end key-->: the part repeated once per dict in data[key]; inside it the dict's keys
  are in scope, and the outer keys still are.

A key the data does not hold raises PageError naming it: a page never shows a blank for a missing value."""
from __future__ import annotations

import html
import json
import re
from pathlib import Path
from typing import Any

TEMPLATES = Path(__file__).resolve().parent / "templates"
FOLDER = Path(".harness-export") / "report"
# One pass over the template: an each-block or a hole. A value put in is never scanned again.
TOKEN = re.compile(r"<!--each (\w+)-->(.*?)<!--end \1-->|\{\{(?:(usd|int):)?(\w+)\}\}", re.DOTALL)


class PageError(Exception):
    """A template names a key the data does not hold, or a template or list is missing."""


def lookup(scope: dict[str, Any], key: str) -> Any:
    """The value of key in scope; PageError naming it when the scope does not hold it."""
    if key not in scope:
        raise PageError(f"the data has no key '{key}' for the page")
    return scope[key]


def fill(text: str, scope: dict[str, Any]) -> str:
    """The template text with its each-blocks repeated and its holes filled from scope, in one pass: the text a hole
    puts in is written as it is, never scanned for more holes."""

    def token(match: re.Match[str]) -> str:
        if match.group(1) is not None:  # an each-block
            key = match.group(1)
            items = lookup(scope, key)
            if not isinstance(items, list):
                raise PageError(f"the data key '{key}' must be a list for <!--each {key}-->")
            return "".join(fill(match.group(2), {**scope, **item}) for item in items)
        kind, key = match.group(3), match.group(4)  # a hole
        value = lookup(scope, key)
        if kind == "usd":
            return f"${float(value):.4f}"
        if kind == "int":
            return str(int(value))
        return "" if value is None else html.escape(str(value), quote=True)

    return TOKEN.sub(token, text)


def render(name: str, data: dict[str, Any]) -> str:
    """The page: templates/<name>.html filled from data.

    Raises:
        PageError: the template is missing, or the data lacks a key or a list the template names.
    """
    path = TEMPLATES / f"{name}.html"
    if not path.is_file():
        raise PageError(f"there is no template '{name}' ({path})")
    return fill(path.read_text(encoding="utf-8"), data)


def write(name: str, data: dict[str, Any], into: str | Path) -> Path:
    """Write <name>.html (the page) and <name>.json (the data) into <into>/.harness-export/report/.

    Returns:
        The <name>.html written, absolute.
    """
    folder = Path(into).resolve() / FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    page = folder / f"{name}.html"
    page.write_text(render(name, data), encoding="utf-8")
    (folder / f"{name}.json").write_text(json.dumps(data, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    return page
