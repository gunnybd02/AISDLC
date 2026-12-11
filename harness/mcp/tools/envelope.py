"""Envelope: the one shape of every answer of the code tool. The same fields in the same order for every outcome: status,
output, calls, and (for anything but a plain success) why and fix, which come from one table of messages, so the same
cause always reads the same way. A secret the caller names is hidden; a long output is cut with a hint on how to narrow it."""
from __future__ import annotations

from typing import Optional

from harness.utils.secret import vault

STATUSES = ("ok", "blocked", "refused", "error", "cut")
FIELDS = ("status", "output", "calls", "why", "fix")  # the order of the lines of an answer
LIMIT = 8000  # characters of output an answer holds
CUT = "output-cut"
MESSAGES: dict[str, tuple[str, str]] = {  # cause -> (why, fix); {names} are the fields a cause is given
    "no-groups": ("The script declares no group.", "Declare the groups it uses, for example the read group of each block it calls."),
    "unknown-group": ("There is no group {group}.", "Search for the function you need: the answer names its group."),
    "undeclared-group": ("The script calls {call}, whose group {group} it did not declare.",
                         "Declare {group} with the script and send it again."),
    "wrong-group": ("{call} writes, but only its read group was declared.",
                    "Declare the write group of the block too, and send the script again."),
    "unknown-function": ("There is no function {call}.", "Search for the function you need: the answer shows its group and how to call it."),
    "run-only": ("{call} cannot run inside a script: a watcher of the harness must see its answer.",
                 "Call it on its own with run(block, action, args)."),
    "judged": ("{call} was stopped by the rules: {reason}", "Read the reason and follow the step it names; do not look for another way."),
    "timeout": ("The script ran past {seconds} seconds and was stopped.", "Do less in one script: split the job and send the parts one by one."),
    "exception": ("The script failed: {reason}", "Fix the line it names and send the script again."),
    CUT: ("The output is longer than {limit} characters: {more} more were cut.",
          "Print only what you need: filter, slice or count before you print."),
}


def message(cause: str, **fields: object) -> tuple[str, str]:
    """The why and the fix of a cause.

    Args:
        cause: a key of MESSAGES.
        **fields: the values the cause's sentences name (call, group, seconds, reason, limit, more).

    Returns:
        (why, fix).

    Raises:
        ValueError: no such cause, or a field its sentences name is missing.
    """
    if cause not in MESSAGES:
        raise ValueError(f"no message for the cause {cause}")
    why, fix = MESSAGES[cause]
    try:
        return why.format(**fields), fix.format(**fields)
    except KeyError as e:
        raise ValueError(f"the cause {cause} needs the field {e.args[0]}") from e


def indented(text: str) -> str:
    """The lines of a text, each indented by two spaces."""
    return "\n".join("  " + line for line in text.splitlines())


def labelled(label: str, text: str) -> str:
    """One field: its label and first line, the rest indented under it."""
    first, *rest = text.splitlines() or [""]
    return "\n".join([f"{label}: {first}", *("  " + line for line in rest)])


def render(status: str, output: str = "", calls: Optional[dict[str, int]] = None, cause: str = "",
           secrets: tuple[str, ...] | list[str] = (), limit: int = LIMIT, **fields: object) -> str:
    """The answer of one run of the code tool.

    Args:
        status: one of STATUSES.
        output: what the script printed or returned.
        calls: how many calls each group got, by group name.
        cause: a key of MESSAGES, for a status that needs a why and a fix.
        secrets: values to hide wherever they appear.
        limit: the most characters of output; a longer one is cut and an ok becomes cut.
        **fields: the values the cause's sentences name.

    Returns:
        The answer as text; empty fields are left out.

    Raises:
        ValueError: an unknown status, cause or missing field.
    """
    if status not in STATUSES:
        raise ValueError(f"status is one of {', '.join(STATUSES)}")
    if len(output) > limit:
        more = len(output) - limit
        output = output[:limit]
        if status == "ok":
            status, cause, fields = "cut", CUT, {**fields, "limit": limit, "more": more}
        else:
            output += f"\n(output cut: {more} more characters)"
    lines = [f"status: {status}"]
    if output:
        lines += ["output:", indented(output)]
    if calls:
        lines.append("calls: " + ", ".join(f"{group} {n}" for group, n in sorted(calls.items())))
    if cause:
        why, fix = message(cause, **fields)
        lines += [labelled("why", why), labelled("fix", fix)]
    return vault.mask("\n".join(lines), list(secrets))
