"""Skills: the library of skills, one folder each with a SKILL.md that starts with a frontmatter of name and
description; the name is the folder's. find and guide serve it; a core one (core: true) is also
copied to the user's Claude Code skills (utils/maint/skillcopy.py), which Claude Code lists. A skill names what it
uses as the model calls it: <block>_read.<action>(...), <block>_write.<action>(...), code(block="name"),
code(skill="name"); stale() names each that is not there, each action called through the group of the other effect and
each call written in the older form (run, guide, find), so a skill does not outlive the thing it teaches."""
from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

FRONT = re.compile(r"\A---\n(.*?)\n---(?:\n|\Z)", re.S)
RUN = re.compile(r"""\brun\(\s*["'](\w+)["']\s*,\s*["'](\w+)["']""")
GUIDE = re.compile(r"""\bguide\(\s*["']([\w-]+)["']\s*,\s*["'](skills|mcp)["']""")
OLD_FORM = re.compile(r"""\b(?:run\(\s*["']\w+["']\s*,\s*["']\w+["']|guide\(\s*["'][\w-]+["']\s*,\s*["'](?:skills|mcp)["']"""
                      r"""|find\(\s*["'])""")
CODE_CALL = re.compile(r"""\b([a-z]\w*?)_(read|write)\.(\w+)\(""")
CODE_LOOK = re.compile(r"""\bcode\(\s*(skill|block)\s*=\s*["']([\w-]+)["']""")


class SkillError(ValueError):
    """A SKILL.md that does not read: not UTF-8, or no frontmatter of name and description."""


@dataclass(frozen=True)
class Skill:
    """One skill: its name and description (from its frontmatter) and its whole text."""
    name: str
    description: str
    text: str


class Skills:
    """The library of skills: one folder each under skills_dir, with its SKILL.md."""

    def __init__(self, skills_dir: str | Path) -> None:
        """Keep the library's folder.

        Args:
            skills_dir: the folder of the skills (harness/mcp/skill_docs).
        """
        self.dir = Path(skills_dir)

    def paths(self) -> list[Path]:
        """The SKILL.md of each folder of the library.

        Returns:
            Their paths, sorted.
        """
        return sorted(self.dir.glob("*/SKILL.md"))

    def all(self) -> list[Skill]:
        """The skills that read; one that does not is left out here, so it hides no other (problems() names it).

        Returns:
            The skills in the order of their paths.
        """
        out = []
        for path in self.paths():
            try:
                out.append(Skills.read(path))
            except SkillError:
                continue
        return out

    def get(self, name: Optional[str]) -> Optional[Skill]:
        """The skill of that name.

        Args:
            name: the skill's name as the model gave it (None when it gave none).

        Returns:
            The first skill that reads with that name, or None.
        """
        return next((s for s in self.all() if s.name == name), None)

    def problems(self) -> list[str]:
        """Each skill that does not read, whose name is not its folder's, or whose name another skill has.

        Returns:
            One line per problem: "skill <folder>/SKILL.md: <why>".
        """
        out, seen = [], {}
        for path in self.paths():
            rel = path.relative_to(self.dir).as_posix()
            try:
                skill = Skills.read(path)
            except SkillError as e:
                out.append(f"skill {rel}: {e}")
                continue
            if skill.name != path.parent.name:
                out.append(f"skill {rel}: its name {skill.name} is not its folder {path.parent.name}")
            if skill.name in seen:
                out.append(f"skill {rel}: the name {skill.name} is used twice (also {seen[skill.name]})")
            seen[skill.name] = rel
        return out

    def stale(self, actions: Iterable[str], writes: Optional[Iterable[str]] = None) -> list[str]:
        """Each action, block or skill a skill names that is not there, and each action called through the wrong group.

        Args:
            actions: the "block.name" of every action of the server.
            writes: the "block.name" of the actions that change something; None skips the check of the group.

        Returns:
            One line per problem: "skill <name>: names <what>, which is not there", or, for a function called through the
            group of the other effect, "skill <name>: calls <block>.<action> through <group>, but it <reads|writes>".
        """
        actions, out = set(actions), []
        writes = None if writes is None else set(writes)
        blocks, names = {a.split(".")[0] for a in actions}, {s.name for s in self.all()}
        for skill in self.all():
            said = [f"the action {b}.{n}" for b, n in RUN.findall(skill.text) if f"{b}.{n}" not in actions]
            said += [f"the action {b}.{n}" for b, _, n in CODE_CALL.findall(skill.text) if f"{b}.{n}" not in actions]
            said += [f"the {'skill' if mode == 'skills' else 'block'} {name}" for name, mode in GUIDE.findall(skill.text)
                     if name not in (names if mode == "skills" else blocks)]
            said += [f"the {'skill' if kind == 'skill' else 'block'} {name}" for kind, name in CODE_LOOK.findall(skill.text)
                     if name not in (names if kind == "skill" else blocks)]
            out += [f"skill {skill.name}: names {what}, which is not there" for what in dict.fromkeys(said)]
            out += [f"skill {skill.name}: {line}" for line in self.wrong_group(skill.text, actions, writes)]
            out += [f"skill {skill.name}: writes {call}) in the old form: write <block>_<read|write>.<function>(...), "
                    f"code(skill=...) or code(block=...)" for call in dict.fromkeys(OLD_FORM.findall(skill.text))]
        return out

    @staticmethod
    def wrong_group(text: str, actions: set[str], writes: Optional[set[str]]) -> list[str]:
        """The calls of a text through the group of the other effect: a write function in a read group, or the reverse.

        Args:
            text: a skill's text.
            actions: the "block.name" of every action of the server.
            writes: the "block.name" of the actions that change something; None skips the check.

        Returns:
            "calls <block>.<action> through <group>, but it <reads|writes>", once each, in the order of the text.
        """
        if writes is None:
            return []
        said = [(b, group, n) for b, group, n in CODE_CALL.findall(text) if f"{b}.{n}" in actions
                and (group == "write") != (f"{b}.{n}" in writes)]
        return [f"calls {b}.{n} through {b}_{group}, but it {'reads' if group == 'write' else 'writes'}"
                for b, group, n in dict.fromkeys(said)]

    @staticmethod
    def read(path: Path) -> Skill:
        """Read one SKILL.md.

        Args:
            path: the SKILL.md file.

        Returns:
            The Skill: the name and description of its frontmatter and its text (newlines made \n).

        Raises:
            SkillError: it does not decode as UTF-8, or has no frontmatter of name and description.
        """
        try:
            text = path.read_text(encoding="utf-8-sig").replace("\r\n", "\n")
        except UnicodeDecodeError as e:
            raise SkillError(f"does not decode as UTF-8 ({e.reason})") from e
        m = FRONT.match(text)
        fields = dict(re.findall(r"^(\w+):[ \t]*(.*)$", m.group(1), re.M)) if m else {}
        if not fields.get("name") or not fields.get("description"):
            raise SkillError("a skill starts with a frontmatter of name and description")
        return Skill(fields["name"], fields["description"], text)
