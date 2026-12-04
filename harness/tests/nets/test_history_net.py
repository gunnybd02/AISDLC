"""The history net (harness/nets/history_net.py): notes of a plan's number in the source may not grow past the budget;
tests are not counted."""
import unittest
from unittest import mock

from harness.nets import history_net
from harness.tests import CODE_DIR, tree


class HistoryNetTest(unittest.TestCase):
    def test_s2_nets_history_the_tree_is_within_the_budget_and_one_more_note_is_reported(self):
        """s2.nets.history: the real tree holds no more notes than the budget; a tree over the budget is reported; a
        test file's notes are not counted."""
        self.assertLessEqual(history_net.count(CODE_DIR), history_net.BUDGET)
        self.assertEqual(history_net.check(CODE_DIR), [])
        with mock.patch.object(history_net, "BUDGET", history_net.BUDGET + 1):  # s2.nets.budget-exact: a gain is locked in
            below = history_net.check(CODE_DIR)
        self.assertEqual(len(below), 1)
        self.assertIn(f"lower BUDGET to {history_net.count(CODE_DIR)}", below[0])
        over = "\n".join(f"# plan {n}" for n in range(history_net.BUDGET + 1)) + "\n"
        found = history_net.check(tree(self, {"harness/gear/a.py": over}))
        self.assertEqual(len(found), 1)
        self.assertIn(f"{history_net.BUDGET + 1} notes of a plan's number, at most {history_net.BUDGET}", found[0])
        self.assertEqual(history_net.count(tree(self, {"harness/tests/gear/test_a.py": over})), 0)


if __name__ == "__main__":
    unittest.main()
