"""The child process of the code tool: it runs one script apart from the server, which keeps every port. The server writes
one JSON line (the script, the groups of hx, the limits); the child answers with one line per call the script makes and
waits for the server's reply line, then ends with one line: the script's output or its error. The script sees a short
list of builtins, can import only hx and a few pure modules, and cannot name a double-underscore attribute. This keeps a
model's script on the library's road; it is not a wall against code written to break out. Standard library only: the
child never imports the harness."""
from __future__ import annotations

import ast
import builtins
import json
import sys
import traceback
import types
from typing import Any

ALLOWED = ("hx", "json", "re", "math", "itertools", "collections", "datetime", "functools", "string", "textwrap",
           "statistics", "operator")
NAMES = ("abs", "all", "any", "bin", "bool", "chr", "dict", "divmod", "enumerate", "filter", "float", "format", "frozenset",
         "hex", "int", "isinstance", "iter", "len", "list", "map", "max", "min", "next", "oct", "ord", "pow", "range",
         "repr", "reversed", "round", "set", "slice", "sorted", "str", "sum", "tuple", "zip", "BaseException", "Exception",
         "ValueError", "KeyError", "IndexError", "TypeError", "AttributeError", "RuntimeError", "StopIteration",
         "ZeroDivisionError", "ArithmeticError", "LookupError", "ImportError", "NameError", "__build_class__")
REAL_IMPORT = builtins.__import__


class Refused(BaseException):
    """A call the server refused; it is not an Exception, so a plain except Exception does not hide it."""


class OutputLimit(BaseException):
    """The script printed more than its limit."""


class Bounded:
    """What print writes to: the first `limit` characters, then OutputLimit."""

    def __init__(self, limit: int) -> None:
        """Keep the limit; nothing is written yet."""
        self.parts: list[str] = []
        self.size, self.limit = 0, limit

    def write(self, text: str) -> None:
        """Keep the text, or the part of it that fits, and raise OutputLimit when it does not all fit."""
        room = self.limit - self.size
        if len(text) > room:
            self.parts.append(text[:max(room, 0)])
            self.size = self.limit
            raise OutputLimit()
        self.parts.append(text)
        self.size += len(text)

    def value(self) -> str:
        """Everything kept."""
        return "".join(self.parts)


def send(message: dict[str, Any]) -> None:
    """Write one line to the server."""
    sys.stdout.write(json.dumps(message) + "\n")
    sys.stdout.flush()


def ask(group: str, name: str, args: dict[str, Any]) -> str:
    """One call of the script: send it, wait for the server's reply line, and give its text or raise.

    Args:
        group: the group of the function.
        name: the function.
        args: its arguments, JSON values.

    Returns:
        The text the server answered.

    Raises:
        Refused: the server refused the call.
        RuntimeError: the call failed, or the server closed the channel.
        TypeError: an argument is not a JSON value.
    """
    try:
        line = json.dumps({"call": [group, name], "args": args})
    except (TypeError, ValueError) as e:
        raise TypeError(f"the arguments of {group}.{name} must be JSON values ({e})") from e
    sys.stdout.write(line + "\n")
    sys.stdout.flush()
    reply = sys.stdin.readline()
    if not reply:
        raise RuntimeError("the server closed the channel")
    message = json.loads(reply)
    if "refused" in message:
        raise Refused(message["refused"])
    if "error" in message:
        raise RuntimeError(message["error"])
    return str(message["ok"])


def function(group: str, name: str) -> Any:
    """The function of hx that calls the server for group.name; it takes keyword arguments only."""
    def call(**args: Any) -> str:
        """Call the server for this function."""
        return ask(group, name, args)
    call.__name__ = name
    return call


def build_hx(library: dict[str, list[str]]) -> None:
    """Put the module hx in sys.modules: one submodule per group, one function per name."""
    hx = types.ModuleType("hx")
    for group, names in library.items():
        module = types.ModuleType(f"hx.{group}")
        for name in names:
            setattr(module, name, function(group, name))
        setattr(hx, group, module)
    hx.Refused = Refused
    sys.modules["hx"] = hx


def guarded_import(name: str, globals: Any = None, locals: Any = None, fromlist: Any = (), level: int = 0) -> Any:
    """The import statement of the script: only ALLOWED modules, never a relative one."""
    if level or name.split(".")[0] not in ALLOWED:
        raise ImportError(f"import {name} is not allowed in a script: only {', '.join(ALLOWED)}")
    return REAL_IMPORT(name, globals, locals, fromlist, level)


def forbidden(tree: ast.AST) -> str:
    """Why the script may not run (a double-underscore name), or ""."""
    for node in ast.walk(tree):
        name = node.attr if isinstance(node, ast.Attribute) else node.id if isinstance(node, ast.Name) else ""
        if name.startswith("__"):
            return f"the name {name} is not allowed in a script (line {getattr(node, 'lineno', 0)})"
    return ""


def limits(seconds: int) -> None:
    """Ask the system to stop this process at its CPU time and memory limits, where the system can."""
    try:
        import resource
        resource.setrlimit(resource.RLIMIT_CPU, (seconds + 1, seconds + 1))
        resource.setrlimit(resource.RLIMIT_AS, (1 << 30, 1 << 30))
    except (ImportError, ValueError, OSError):
        pass


def failure(error: Exception) -> str:
    """The error as a line: its type and message, and the line of the script that raised it."""
    frames = traceback.extract_tb(error.__traceback__)
    line = next((f.lineno for f in reversed(frames) if f.filename == "<script>"), 0)
    return f"{type(error).__name__}: {error}" + (f" (line {line})" if line else "")


def main() -> int:
    """Read the job, run the script, write the last line; always 0 (the answer says how it went)."""
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    job = json.loads(sys.stdin.readline())
    limits(int(job["seconds"]))
    try:
        tree = ast.parse(job["code"], "<script>")
    except SyntaxError as e:
        send({"error": f"SyntaxError: {e.msg} (line {e.lineno})"})
        return 0
    bad = forbidden(tree)
    if bad:
        send({"error": bad})
        return 0
    build_hx(job["library"])
    out = Bounded(int(job["limit"]))
    safe = {n: getattr(builtins, n) for n in NAMES}
    safe["__import__"] = guarded_import
    safe["print"] = lambda *a, sep=" ", end="\n", **_: out.write(sep.join(str(x) for x in a) + end)
    try:
        exec(compile(tree, "<script>", "exec"), {"__builtins__": safe, "__name__": "script"})
    except OutputLimit:
        send({"done": out.value(), "cut": True})
    except Refused:
        send({"done": out.value(), "cut": False})
    except Exception as e:
        send({"error": failure(e), "output": out.value()})
    else:
        send({"done": out.value(), "cut": False})
    return 0


if __name__ == "__main__":
    sys.exit(main())
