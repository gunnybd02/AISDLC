"""The layout net: every test file on disk follows the rule of utils/plan/testlayout.py (its one owner), which the plan
checks use too. Tests sit in harness/tests/<block>/ and are named after a module of that block."""
import unittest

from harness.tests import CODE_DIR
from harness.utils.plan.testlayout import problems


class TestsLayoutTest(unittest.TestCase):
    def test_each_test_file_is_named_after_a_module_of_its_block(self):
        tests = [p.relative_to(CODE_DIR).as_posix() for p in sorted((CODE_DIR / "harness" / "tests").rglob("test_*.py"))]
        self.assertEqual(problems(CODE_DIR, tests), [])


if __name__ == "__main__":
    unittest.main()
