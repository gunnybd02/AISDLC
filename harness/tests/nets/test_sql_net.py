"""The sql net (harness/nets/sql_net.py): SQL texts written in two or more source files stay within the budget; tests
and nets are not counted."""
import unittest
from unittest import mock

from harness.nets import sql_net
from harness.tests import CODE_DIR, tree


class SqlNetTest(unittest.TestCase):
    def test_s1_nets_sql_copies_stay_within_the_budget(self):
        """s1.nets.sql: the real tree is within the budget and the one-use pass has one owner; a small tree with more
        copied texts than the budget is reported; tests, nets and short pieces are not counted."""
        found = sql_net.copies(CODE_DIR)
        self.assertLessEqual(len(found), sql_net.BUDGET)
        self.assertEqual(sql_net.check(CODE_DIR), [])
        with mock.patch.object(sql_net, "BUDGET", sql_net.BUDGET + 1):  # s2.nets.budget-exact: a gain is locked in
            below = sql_net.check(CODE_DIR)
        self.assertEqual(len(below), 1)
        self.assertIn(f"lower BUDGET to {len(sql_net.copies(CODE_DIR))}", below[0])
        self.assertFalse([t for t in found if "pl_asks" in t])
        queries = [f'Q{n} = "SELECT a{n} FROM pl_notes WHERE kind = ?"\n' for n in range(sql_net.BUDGET + 1)]
        body = "".join(queries)
        over = tree(self, {"harness/utils/a.py": body, "harness/gear/b.py": body})
        lines = sql_net.check(over)
        self.assertEqual(len(lines), 1)
        self.assertIn(f"{sql_net.BUDGET + 1} SQL texts are written in two or more files, at most {sql_net.BUDGET}",
                      lines[0])
        self.assertEqual(sql_net.copies(tree(self, {"harness/utils/a.py": body, "harness/tests/utils/test_b.py": body,
                                                    "harness/nets/c.py": body})), {})
        short = 'S = "SELECT\\n"\n'
        self.assertEqual(sql_net.copies(tree(self, {"harness/utils/a.py": short, "harness/gear/b.py": short})), {})


if __name__ == "__main__":
    unittest.main()
