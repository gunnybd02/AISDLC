"""The handover tests of plan 154 onward (test_handover_plans.py is at the 400-line size limit). A plan's docs step runs
on its control branch, cut before its children merged, so the map's count of blocks and actions is pinned as text (the
code of the branch does not hold the children's actions yet)."""
import unittest

from harness.tests.nets.test_handover import HANDOVER, read_handover, what_comes_next


def flat(name: str) -> str:
    """A doc of .claude/docs on one line."""
    return " ".join((HANDOVER.parent / name).read_text(encoding="utf-8").split())


class HandoverSessionsTest(unittest.TestCase):
    def test_s1_docs_handover_plan_154_records_step_2_the_sessions_block(self):
        """s1.docs.handover (plan 154): the design's Done so far, 05b, the map and the handover's row (#339-#341)
        record step 2: cloud.py, the four actions, orchestra on it, the send-back; item 7 names step 3 next."""
        design = flat("sessions-design.md")
        for part in ("**Step 2, the sessions block (plan 154, `sesscalls` #340, `orchmove` #341):**",
                     "no file under `utils/sessions/` imports orchestra (a test pins it)",
                     "Seen live: the archive of `orchmove` was given by `sessions.close`"):
            self.assertIn(part, design)
        self.assertIn("**orchestra uses the sessions block**", flat("05b-orchestra-cloud.md"))
        map_ = flat("map.md")
        self.assertIn("The sessions block (plan 154): `utils/sessions/cloud.py` owns the platform's session calls", map_)
        self.assertIn("10 blocks with 55 actions", map_)  # main after plan 154 (sesscalls added four)
        text = read_handover()
        row = text[text.index("| #339-#341 | Plan 154"):].split("\n")[0]
        for part in ("`sesscalls` (Sonnet, #340, $1.60, sent back once)", "an import circle once orchestra used `cloud.py`",
                     "`orchmove` (Sonnet, #341, $1.21, not sent back)", "on main 1194 tests passed", "plan-close copy 198"):
            self.assertIn(part, row)
        section = " ".join(what_comes_next(text).split())
        self.assertIn("Step 2 (the sessions block, orchestra moved onto it) is done in plan 154", section)
        self.assertIn("Next: step 3 (the request rule on a turn's origin)", section)


if __name__ == "__main__":
    unittest.main()
