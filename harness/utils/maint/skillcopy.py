"""The core skills as Claude Code skills: a skill whose frontmatter says core: true is copied, whole, to the user's
Claude Code skills folder (~/.claude/skills/<name>/SKILL.md), so Claude Code lists it in every session and loads it
with one call. The text's one owner stays the release's skill_docs; a copy is written only when it differs, and no
other folder of the target is touched."""
from __future__ import annotations

import re
from pathlib import Path

CORE = re.compile(r"\A---\n(?:[^\n]*\n)*?core:\s*true\s*\n(?:[^\n]*\n)*?---\n")


def core(docs: Path) -> list[Path]:
    """The SKILL.md files under docs whose frontmatter says core: true, by name."""
    found = []
    for path in sorted(Path(docs).glob("*/SKILL.md")):
        try:
            text = path.read_text(encoding="utf-8").replace("\r\n", "\n")
        except (OSError, UnicodeDecodeError):
            continue
        if CORE.match(text):
            found.append(path)
    return found


def sync(docs: Path, target: Path) -> list[str]:
    """Write each core skill to target/<name>/SKILL.md when the copy differs; the names written."""
    written = []
    for path in core(docs):
        out = Path(target) / path.parent.name / "SKILL.md"
        text = path.read_text(encoding="utf-8")
        if not out.is_file() or out.read_text(encoding="utf-8") != text:
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(text, encoding="utf-8")
            written.append(path.parent.name)
    return written
