"""Touch it, clean it (harness/utils/plan/clean.py): a step that changes a source file of the harness owes the rewording of
every note of a plan's number in it; tests and other repositories owe nothing."""
import unittest

from harness.tests import tree
from harness.utils.plan import clean, steps

MARK = {"harness/nets/history_net.py": "x = 1\n"}


class FakePort:
    """The two reads owed makes: no registry rows, no green verify yet."""

    def registry(self, plan):
        return {}

    def receipt(self, plan):
        return None


class CleanTest(unittest.TestCase):
    def test_s2_plan_touch_clean_a_touched_harness_file_owes_its_notes(self):
        """s2.plan.touch-clean: a changed harness source file holding notes of a plan's number owes their rewording; a
        clean file, a test file, a gone file and a file of another repository owe nothing."""
        root = tree(self, {**MARK, "harness/utils/a.py": "# made in plan 12, fixed in plans 14\n",
                           "harness/utils/b.py": "x = 2\n", "harness/tests/utils/test_a.py": "# plan 3\n"})
        files = ["harness/utils/a.py", "harness/utils/b.py", "harness/tests/utils/test_a.py", "harness/utils/gone.py",
                 "notes.txt"]
        self.assertEqual(clean.notes_in(root, files), [("harness/utils/a.py", 2), ("harness/utils/b.py", 0)])
        other = tree(self, {"harness/utils/a.py": "# plan 12\n"})  # no history net: another repository
        self.assertEqual(clean.notes_in(other, ["harness/utils/a.py"]), [])

        plan = {"root": str(root), "plan_id": "pd-x", "behaviors": [], "steps": [{"commit": "c", "files": files}]}
        debts = steps.owed(FakePort(), plan, 0, files)
        self.assertIn("harness/utils/a.py holds 2 note(s) of a plan's number: reword them (history lives in the pull "
                      "request)", debts)
        self.assertFalse([d for d in debts if "b.py" in d or "test_a.py" in d])


if __name__ == "__main__":
    unittest.main()
