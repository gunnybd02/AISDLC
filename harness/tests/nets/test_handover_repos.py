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


if __name__ == "__main__":
    unittest.main()
