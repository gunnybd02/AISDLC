"""The core skills as Claude Code skills (harness/utils/maint/skillcopy.py): only core skills are copied, only when
changed; a load of a copy counts as read."""
import unittest
from types import SimpleNamespace

from harness.tests import CODE_DIR, tree
from harness.utils.ledger import activity
from harness.utils.maint import skillcopy

CORE = "---\nname: {n}\ndescription: the {n} skill\ncore: true\n---\n# {n}\n"
PLAIN = "---\nname: {n}\ndescription: the {n} skill\n---\n# {n}\n"


class SkillCopyTest(unittest.TestCase):
    def test_s1_maint_skillcopy_core_skills_are_copied_when_changed(self):
        """s1.maint.skillcopy: only core skills are copied; a second sync writes nothing; a changed source is written
        again; other folders of the target are left; a load of a copy by the Skill tool or a Read counts as read."""
        docs = tree(self, {"work/SKILL.md": CORE.format(n="work"), "lanes/SKILL.md": PLAIN.format(n="lanes"),
                           "store/SKILL.md": CORE.format(n="store")})
        target = tree(self, {"mine/SKILL.md": "my own skill"})
        self.assertEqual([p.parent.name for p in skillcopy.core(docs)], ["store", "work"])
        self.assertEqual(skillcopy.sync(docs, target), ["store", "work"])
        self.assertEqual((target / "work" / "SKILL.md").read_text(encoding="utf-8"), CORE.format(n="work"))
        self.assertFalse((target / "lanes").exists())
        self.assertEqual((target / "mine" / "SKILL.md").read_text(encoding="utf-8"), "my own skill")
        self.assertEqual(skillcopy.sync(docs, target), [])
        (docs / "work" / "SKILL.md").write_text(CORE.format(n="work") + "more\n", encoding="utf-8")
        self.assertEqual(skillcopy.sync(docs, target), ["work"])

        real = [p.parent.name for p in skillcopy.core(CODE_DIR / "harness" / "mcp" / "skill_docs")]
        self.assertEqual(real, ["harness-dev", "refused", "store", "work"])

        known = ["work", "store"]
        used = SimpleNamespace(kind="PostToolUse", tool="Skill", input={"skill": "work"})
        self.assertEqual(activity.skill_seen(used, known), ("work", "tool"))
        read = SimpleNamespace(kind="PostToolUse", tool="Read", input={"file_path": "/root/.claude/skills/store/SKILL.md"})
        self.assertEqual(activity.skill_seen(read, known), ("store", "read"))


if __name__ == "__main__":
    unittest.main()
