"""The handover tests of plan 172 onward (test_handover_sessions.py is at the 400-line size limit): a child of another
repository with AISDLC public, and what its run found."""
import unittest

from harness.tests.nets.test_handover import read_handover, what_comes_next


class HandoverReposTest(unittest.TestCase):
    def test_s2_docs_stop_door_plans_172_and_173_the_aegis_child_and_the_stop_export_fix(self):
        """s2.docs.stop-door (plan 173): the handover's rows record plan 172 (a child of aegis from its setup to the
        merge, with AISDLC public, and the refused stop export) and plan 173 (the export by the shell door freed);
        item 11 says AISDLC is public and what plans 172 and 173 did."""
        text = read_handover()
        row172 = text[text.index("| aegis #11-#13 | Plan 172"):].split("\n")[0]
        for part in ("`thanks` (Haiku, aegis #13, $0.30, not sent back)", "(\"Setup script completed\", the harness installed)",
                     "the autopilot merged it at abc5cf3", "its verify ran 0 tests", "control #12 was merged",
                     "the child's handback copy joined the memory (139 rows)", "plan-close copy 232",
                     "refused four times (`child.stopped`)", "release bb830cc", "plan-close copy 230"):
            self.assertIn(part, row172)
        row173 = text[text.index("| #374 | Plan 173"):].split("\n")[0]
        for part in ("freed `ledger.export` only as the MCP tool", "`gear/translate/child.py` (`door_action`)",
                     "anything joined to it, another action or a line not read whole stays `child.stopped`"):
            self.assertIn(part, row173)
        section = " ".join(what_comes_next(text).split())
        self.assertIn("The user made AISDLC public on 2026-11-29: plan 172 ran a child of aegis from its setup to the "
                      "merge, and plan 173 lets a stopped child export its stop copy by the shell door too.", section)

    def test_s1_docs_private_child_plans_174_and_175(self):
        """s1.docs.private-child (plan 176): the rows of plan 174 (the stop copy reached the store by the MCP tool; the
        shell door stays proven by its unit test only) and plan 175 (a child of the private Aegis ran from its setup
        to the merge, AISDLC public); item 11 no longer says a private repository is not proven."""
        text = read_handover()
        row174 = text[text.index("| aegis #14-#16 | Plan 174"):].split("\n")[0]
        for part in ("`welcome` (Haiku, aegis #16, $0.19, not sent back)", "the autopilot merged it at ecaf4bb",
                     "by the MCP tool (`ledger export`, reason stop), not by the shell door, and nothing refused it",
                     "it joined the memory (205 rows)", "the shell door of plan 173 stays proven by its unit test only",
                     "control #15 was merged by `plan.merge` at 35e5f05", "plan-close copy 235",
                     "release 76e1ebf", "plan-close copy 233"):
            self.assertIn(part, row174)
        row175 = text[text.index("| aegis #17-#19 | Plan 175"):].split("\n")[0]
        for part in ("the user made Aegis private for it", "`goodnight` (Haiku, aegis #19, $0.15, not sent back)",
                     "cloned the private repository", "the autopilot merged it at 08f0460",
                     "joined the memory at the close (160 rows)", "its 6 rule checks there are all allow",
                     "control #18 was merged by `plan.merge` at b817b69", "plan-close copy 238",
                     "orchestra works in a private repository other than AISDLC, with AISDLC public"):
            self.assertIn(part, row175)
        section = " ".join(what_comes_next(text).split())
        self.assertIn("Plan 175 ran a child of Aegis, made private by the user, from its setup to the merge: with "
                      "AISDLC public, a private repository works too.", section)
        self.assertNotIn("Not proven yet: the same in a private repository other than AISDLC.", section)


if __name__ == "__main__":
    unittest.main()
