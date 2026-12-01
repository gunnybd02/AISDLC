"""The handover tests of plan 212: the resume mode in the skills, the map and the handover."""
import unittest

from harness.tests.nets.test_handover import HANDOVER, read_handover, what_comes_next


def flat(path):
    return " ".join(path.read_text(encoding="utf-8").split())


class HandoverResumeTest(unittest.TestCase):
    def test_s5_docs_resume_mode(self):
        """s5.docs.resume-mode: the work and store skills name sessions.resume and sessions.rule, and the handover has
        this plan's row."""
        skills = HANDOVER.parent.parent.parent / "harness" / "mcp" / "skill_docs"
        work = flat(skills / "work" / "SKILL.md")
        for part in ('run("sessions", "resume", {})', 'run("sessions", "rule", {"text": "..."})',
                     "Only when the user asks to load, resume or continue an old session",
                     "Takeover of the old session's open plan is not built yet"):
            with self.subTest(part=part):
                self.assertIn(part, work)
        store = flat(skills / "store" / "SKILL.md")
        self.assertIn("each such turn ends with one copy, which holds that turn's final reply", store)
        self.assertIn("the newest copy alone is enough for `sessions.resume`", store)
        map_ = flat(HANDOVER.parent / "map.md")
        self.assertIn("Resume mode (plan 212)", map_)
        self.assertIn("then takeover of an old session's open plan", map_)
        text = read_handover()
        row = text[text.index("| #395 | Plan 212"):].split("\n")[0]
        for part in ("final replies only, only when asked, takeover after their Approve", "`pl_replies`",
                     "`export.RESUME_SET`", "`sessions.rule`", "`sessions.resume`", "Takeover is the next plan"):
            with self.subTest(part=part):
                self.assertIn(part, row)
        self.assertIn("the resume mode (plan 212, row #395)", " ".join(what_comes_next(text).split()))


if __name__ == "__main__":
    unittest.main()
