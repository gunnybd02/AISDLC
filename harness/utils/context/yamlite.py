"""Simple YAML for the context files, with the standard library only. The subset: maps (`key: value`, `key:` and an
indented block), lists (`- item`, a map as an item, inline `[a, b]`), plain, "double" and 'single' quoted text,
integers, decimals, true, false, null (or ~), comments, and `{}` or `[]` for an empty one. A plain value may hold
": " (read to the end of its line). Anything else is refused with its line: tabs in the indentation, anchors (&),
aliases (*), tags (!), directives (%), multi-line text (| and >), inline maps, a document marker after the first
line. dump writes what load reads back the same."""
from __future__ import annotations

import re
from typing import Any

INT = re.compile(r"-?\d+$")
FLOAT = re.compile(r"-?\d+(\.\d+([eE][-+]?\d+)?|[eE][-+]?\d+)$")
WORDS = {"true": True, "false": False, "null": None, "~": None}
REFUSED = {"&": "anchors", "*": "aliases", "!": "tags", "%": "directives", "|": "multi-line text",
           ">": "multi-line text", "@": "a reserved mark", "`": "a reserved mark"}
PLAIN_START = set("-?:,[]{}#&*!|>'\"%@`")


class YamlError(ValueError):
    """Text outside the subset, or a broken shape: the message names the line."""


def scan(text: str, stops: str) -> list[int]:
    """The places of the stop characters that sit outside quotes (a quote opens at the start or after a space, [, ,
    or :; a backslash in double quotes escapes the next character)."""
    found, quote, i = [], "", 0
    while i < len(text):
        ch = text[i]
        if quote:
            if quote == '"' and ch == "\\":
                i += 1
            elif ch == quote:
                quote = ""
        elif ch in "\"'" and (i == 0 or text[i - 1] in " [,:"):
            quote = ch
        elif ch in stops:
            found.append(i)
        i += 1
    return found


def strip_comment(text: str) -> str:
    """The text before a comment (# at the start or after a space), quotes kept whole."""
    cut = next((i for i in scan(text, "#") if i == 0 or text[i - 1] == " "), len(text))
    return text[:cut].rstrip()


def lines_of(text: str) -> list[list[Any]]:
    """[line number, indent, content] of each line that holds something; tabs in the indentation are refused."""
    out: list[list[Any]] = []
    for n, raw in enumerate(text.splitlines(), 1):
        body = raw.lstrip(" ")
        if body.startswith("\t"):
            raise YamlError(f"line {n}: a tab in the indentation (use spaces)")
        content = strip_comment(body)
        if not content:
            continue
        if content == "---":
            if out:
                raise YamlError(f"line {n}: a second document (---) is not in the subset")
            continue
        out.append([n, len(raw) - len(body), content])
    return out


def unquote(text: str, n: int) -> tuple[str, str]:
    """A quoted text at the start of text, and what follows it."""
    quote, out, i = text[0], [], 1
    escapes = {"n": "\n", "t": "\t", '"': '"', "\\": "\\", "/": "/"}
    while i < len(text):
        ch = text[i]
        if quote == '"' and ch == "\\" and i + 1 < len(text):
            out.append(escapes.get(text[i + 1], "\\" + text[i + 1]))
            i += 2
            continue
        if ch == quote:
            if quote == "'" and text[i + 1:i + 2] == "'":
                out.append("'")
                i += 2
                continue
            return "".join(out), text[i + 1:].strip()
        out.append(ch)
        i += 1
    raise YamlError(f"line {n}: a quote is not closed")


def scalar(text: str, n: int) -> Any:
    """One value written on a line: quoted or plain text, a number, true, false, null, [] or an inline list."""
    text = text.strip()
    if not text:
        return None
    if text[0] in "\"'":
        value, rest = unquote(text, n)
        if rest:
            raise YamlError(f"line {n}: text after a quoted value: {rest}")
        return value
    if text[0] == "[":
        return inline_list(text, n)
    if text == "{}":
        return {}
    if text[0] == "{":
        raise YamlError(f"line {n}: an inline map is not in the subset (write it as key: value lines)")
    if text[0] in REFUSED:
        raise YamlError(f"line {n}: {REFUSED[text[0]]} ({text[0]}) are not in the subset")
    if text.lower() in WORDS:
        return WORDS[text.lower()]
    if INT.match(text):
        return int(text)
    if FLOAT.match(text):
        return float(text)
    return text


def inline_list(text: str, n: int) -> list[Any]:
    """An inline list [a, "b, c", 3] of values (no list or map inside)."""
    if not text.endswith("]"):
        raise YamlError(f"line {n}: an inline list must end with ]")
    inner = text[1:-1]
    if not inner.strip():
        return []
    cuts = [-1] + scan(inner, ",") + [len(inner)]
    items = []
    for start, end in zip(cuts, cuts[1:]):
        part = inner[start + 1:end].strip()
        if not part or part[0] in "[{":
            raise YamlError(f"line {n}: an empty item, or a list or map inside an inline list, is not in the subset")
        items.append(scalar(part, n))
    return items


def split_key(content: str, n: int) -> tuple[str, str] | None:
    """(key, value text) of a `key: value` or `key:` line; None when the line is no map entry."""
    if content[0] in "\"'":
        key, rest = unquote(content, n)
        return (key, rest[1:].strip()) if rest.startswith(":") else None
    at = content.find(": ")
    if at < 0 and content.endswith(":"):
        at = len(content) - 1
    if at <= 0 or content[0] in "[{-" and content[1:2] in ("", " "):
        return None
    return content[:at].strip(), content[at + 1:].strip()


def block(lines: list[list[Any]], i: int, indent: int) -> tuple[Any, int]:
    """The map or list that starts at line i with this indent, and the index after it."""
    content = lines[i][2]
    if content == "-" or content.startswith("- "):
        return seq(lines, i, indent)
    if split_key(content, lines[i][0]) is not None:
        return mapping(lines, i, indent)
    if i + 1 < len(lines) and lines[i + 1][1] >= indent:
        raise YamlError(f"line {lines[i + 1][0]}: text after a plain value (only one value per line)")
    return scalar(content, lines[i][0]), i + 1


def child(lines: list[list[Any]], i: int, indent: int) -> tuple[Any, int]:
    """The value of a `key:` or `-` with nothing after it: the deeper block below, or null."""
    if i < len(lines) and lines[i][1] > indent:
        return block(lines, i, lines[i][1])
    return None, i


def mapping(lines: list[list[Any]], i: int, indent: int) -> tuple[dict[str, Any], int]:
    """A map whose keys sit at this indent."""
    out: dict[str, Any] = {}
    while i < len(lines) and lines[i][1] == indent:
        n, _, content = lines[i]
        found = split_key(content, n)
        if found is None:
            raise YamlError(f"line {n}: expected key: value")
        key, rest = found
        if key in out:
            raise YamlError(f"line {n}: the key {key} is written twice")
        i += 1
        if rest:
            out[key] = scalar(rest, n)
        elif i < len(lines) and lines[i][1] == indent and (lines[i][2] == "-" or lines[i][2].startswith("- ")):
            out[key], i = seq(lines, i, indent)  # a list may sit at its key's indent
        else:
            out[key], i = child(lines, i, indent)
    if i < len(lines) and lines[i][1] > indent:
        raise YamlError(f"line {lines[i][0]}: deeper than the key above it")
    return out, i


def seq(lines: list[list[Any]], i: int, indent: int) -> tuple[list[Any], int]:
    """A list whose dashes sit at this indent."""
    out: list[Any] = []
    while i < len(lines) and lines[i][1] == indent and (lines[i][2] == "-" or lines[i][2].startswith("- ")):
        n, _, content = lines[i]
        item = content[1:].lstrip()
        if not item:
            value, i = child(lines, i + 1, indent)
        elif split_key(item, n) is not None:  # a map as an item: its keys sit where the text after "- " starts
            lines[i] = [n, indent + len(content) - len(item), item]
            value, i = mapping(lines, i, lines[i][1])
        else:
            value, i = scalar(item, n), i + 1
        out.append(value)
    return out, i


def load(text: str) -> Any:
    """The value a simple YAML text holds (None for an empty text).

    Raises:
        YamlError: text outside the subset, or a broken shape; the message names the line.
    """
    lines = lines_of(text)
    if not lines:
        return None
    value, i = block(lines, 0, lines[0][1])
    if i < len(lines):
        raise YamlError(f"line {lines[i][0]}: not part of the value above (check the indentation)")
    return value


def plain_ok(text: str) -> bool:
    """Whether a text can be written plain and read back the same."""
    return bool(text) and text == text.strip() and text[0] not in PLAIN_START and ": " not in text \
        and " #" not in text and not text.endswith(":") and "\n" not in text and "\t" not in text \
        and text.lower() not in WORDS and not INT.match(text) and not FLOAT.match(text)


def text_of(value: Any) -> str:
    """One value as it is written on a line."""
    if value is None or isinstance(value, bool):
        return {None: "null", True: "true", False: "false"}[value]
    if isinstance(value, (int, float)):
        if value != value or value in (float("inf"), float("-inf")):
            raise YamlError("NaN and infinity are not in the subset")
        return repr(value)
    if value == {} or value == []:
        return "{}" if value == {} else "[]"
    text = str(value)
    if plain_ok(text):
        return text
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\t", "\\t") + '"'


def dump(value: Any, indent: int = 0) -> str:
    """Simple YAML for a value of maps, lists, text, numbers, true, false and null; load reads it back the same."""
    pad, out = " " * indent, []
    if isinstance(value, dict) and value:
        for key, item in value.items():
            head = f"{pad}{text_of(str(key))}:"
            if isinstance(item, (dict, list)) and item:
                out.append(head + "\n" + dump(item, indent + 2))
            else:
                out.append(f"{head} {text_of(item)}")
    elif isinstance(value, list) and value:
        for item in value:
            if isinstance(item, dict) and item:
                inner = dump(item, indent + 2)
                out.append(f"{pad}- " + inner[indent + 2:])
            elif isinstance(item, list) and item:
                out.append(f"{pad}-\n" + dump(item, indent + 2))
            else:
                out.append(f"{pad}- {text_of(item)}")
    else:
        return pad + text_of(value) + "\n"
    return "\n".join(part.rstrip("\n") for part in out) + "\n"
