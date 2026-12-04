"""The doctext net (harness/nets/doctext_net.py): tests that check the wording of a doc or skill stay within the
budget."""
import unittest
from unittest import mock

from harness.nets import doctext_net
from harness.tests import CODE_DIR, tree

ONE = ("    def test_{n}(self):\n"
       "        self.assertIn('a word', open('harness/mcp/skill_docs/x/SKILL' + '.md').read())\n")
PLAIN = "    def test_{n}(self):\n        self.assertIn(1, [1])\n"


class DoctextNetTest(unittest.TestCase):
    def test_s3_nets_doctext_wording_tests_stay_within_the_budget(self):
        """s3.nets.doctext: the real tree is within the budget; one doc-wording test more than the budget is reported;
        a test that names no doc, or names one with no text assert, is not counted; code outside tests is not read."""
        self.assertLessEqual(doctext_net.count(CODE_DIR), doctext_net.BUDGET)
        self.assertEqual(doctext_net.check(CODE_DIR), [])
        with mock.patch.object(doctext_net, "BUDGET", doctext_net.BUDGET + 1):  # s2.nets.budget-exact: a gain is locked in
            below = doctext_net.check(CODE_DIR)
        self.assertEqual(len(below), 1)
        self.assertTrue(below[0].endswith(f"lower BUDGET to {doctext_net.count(CODE_DIR)} in harness/nets/doctext_net.py "
                                          "(it only goes down)"))
        over = "class T:\n" + "".join(ONE.format(n=n) for n in range(doctext_net.BUDGET + 1))
        found = doctext_net.check(tree(self, {"harness/tests/utils/test_a.py": over}))
        self.assertEqual(len(found), 1)
        self.assertTrue(found[0].startswith(
            f"doctext: {doctext_net.BUDGET + 1} tests check the wording of a doc or skill, at most {doctext_net.BUDGET}"))
        plain = "class T:\n" + PLAIN.format(n=1) + "    def test_2(self):\n        self.assertEqual('docs/a', 'docs/a')\n"
        self.assertEqual(doctext_net.count(tree(self, {"harness/tests/utils/test_a.py": plain})), 0)
        self.assertEqual(doctext_net.count(tree(self, {"harness/utils/test_a.py": over})), 0)


if __name__ == "__main__":
    unittest.main()
