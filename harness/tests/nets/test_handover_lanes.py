"""The handover tests of plan 211 onward (test_handover_repos.py is near the 400-line size limit): the lanes proven
live in plans 204, 206 and 207, and what comes next."""
import unittest

from harness.tests.nets.test_handover import HANDOVER, read_handover, what_comes_next


class HandoverLanesTest(unittest.TestCase):
    def test_s2_docs_lanes_proven_204_to_211(self):
        """s2.docs.lanes-proven (plan 211): map.md no longer calls the lanes live run next and names Plug-ins next;
        the handover has rows for plans 204, 206, 207 and 211, and item 10 says what is proven and what is left; the
        lanes skill says what forget does to a lane."""
        map_ = " ".join((HANDOVER.parent / "map.md").read_text(encoding="utf-8").split())
        self.assertNotIn("the live run of two lanes is next", map_)
        self.assertNotIn("(skill `lanes`); the live run next", map_)
        self.assertIn("in a child session in plan 206, with fixes in plans 199, 203 and 211. Next: Plug-ins (4).", map_)
        text = read_handover()
        rows = {
            "| aegis #47-#48 | Plan 204": ("lane `clap` (Haiku, aegis #47, merged at 5a3cd7e)",
                                         "Adopted a872df30f3c6", "proven live in the fix round"),
            "| aegis #49-#51 | Plan 206": ("child `snap` (Haiku session", "Adopted 88a39b9e26da",
                                         "the plain first step proven live", "the child $0.42"),
            "| aegis #52-#55 | Plan 207": ("the status showed 3 of 3 running", "adopted 6eaca880e86d",
                                         "closed its draft #54", "fixed in plan 211"),
            "| #394 | Plan 211": ("`lanelife.FORGOTTEN`", "a child's answer unchanged"),
        }
        for head, parts in rows.items():
            row = text[text.index(head):].split("\n")[0]
            for part in parts:
                with self.subTest(row=head, part=part):
                    self.assertIn(part, row)
        section = " ".join(what_comes_next(text).split())
        self.assertIn("plan 211 gave forget its lane words (row #394). Not run: a lane through all three send-back "
                      "rounds. Next: `map.md`'s Plug-ins.", section)
        skill = " ".join((HANDOVER.parent.parent.parent / "harness" / "mcp" / "skill_docs" / "lanes" / "SKILL.md")
                         .read_text(encoding="utf-8").split())
        self.assertIn("A forgotten lane is not started again", skill)


if __name__ == "__main__":
    unittest.main()
