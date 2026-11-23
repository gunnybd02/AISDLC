"""The parallel runner (tests/parallel.py), run as a program on a small tree of fake test modules: it runs every module,
counts as unittest does, shows a failing module whole and exits 1; all green exits 0."""
import unittest
from pathlib import Path

from harness.tests import tree
from harness.tests.e2e import run

RUNNER = Path(__file__).resolve().parents[1] / "parallel.py"
PASS = "import unittest\n\nclass A(unittest.TestCase):\n    def test_one(self):\n        pass\n\n    def test_two(self):\n" \
       "        pass\n"
FAIL = "import unittest\n\nclass B(unittest.TestCase):\n    def test_fine(self):\n        pass\n\n" \
       "    def test_broken(self):\n        self.assertEqual(1, 2)\n\n    @unittest.skip('later')\n" \
       "    def test_later(self):\n        pass\n"


class ParallelTest(unittest.TestCase):
    def fake(self, files):
        top = tree(self, {"fakepkg/__init__.py": "", "fakepkg/tests/__init__.py": "", "fakepkg/tests/sub/__init__.py": "",
                          **{f"fakepkg/tests/{k}": v for k, v in files.items()}})
        return top

    def runner(self, top, *more):
        return run(RUNNER, "", ["--top", str(top), "--start", str(top / "fakepkg" / "tests"), *more])

    def test_every_module_runs_and_a_failure_exits_1(self):
        """s2.parallel.red: four modules on two workers; the failing one is shown whole; the counts are unittest's."""
        top = self.fake({"test_a.py": PASS, "sub/test_b.py": PASS, "test_c.py": PASS, "sub/test_d.py": FAIL})
        code, out, err = self.runner(top, "-j", "2")
        self.assertEqual(code, 1, out + err)
        self.assertIn("=== fakepkg.tests.sub.test_d ===", out)
        self.assertIn("test_broken", out)
        self.assertIn("Ran 9 tests in", out)
        self.assertIn("on 2 workers (4 modules)", out)
        self.assertTrue(out.rstrip().endswith("FAILED (failures=1, skipped=1)"), out)

    def test_all_green_exits_0(self):
        """s2.parallel.green: OK, and no module is shown."""
        code, out, err = self.runner(self.fake({"test_a.py": PASS, "sub/test_b.py": PASS}))
        self.assertEqual(code, 0, out + err)
        self.assertNotIn("===", out)
        self.assertIn("Ran 4 tests in", out)
        self.assertTrue(out.rstrip().endswith("OK"), out)

    def test_a_module_that_does_not_import_is_an_error(self):
        """s2.parallel.import: a broken module is counted as an error, never skipped."""
        code, out, _ = self.runner(self.fake({"test_a.py": PASS, "test_bad.py": "import no_such_module_x\n"}))
        self.assertEqual(code, 1)
        self.assertIn("no_such_module_x", out)
        self.assertTrue(out.rstrip().endswith("FAILED (errors=1)"), out)


if __name__ == "__main__":
    unittest.main()
