"""Acceptance tests of the runner child (locked): utils/plan/fast.py, a standalone runner. It runs the test modules
under --start (dotted from --top) on workers, keeps in --map the files each module used, and with --changed runs only
the modules a change touches. It runs in the repository root (the cwd); the paths of --changed are from there."""
import json
import subprocess
import sys
import unittest

from harness.tests import CLAUDE_DIR, tree

FAST = CLAUDE_DIR / "harness" / "utils" / "plan" / "fast.py"
PASS = "import unittest\n\n\nclass D(unittest.TestCase):\n    def test_it(self):\n        pass\n"
FAIL = "import unittest\n\n\nclass E(unittest.TestCase):\n    def test_wrong(self):\n        self.assertEqual(1, 2)\n"
FILES = {
    "pkg/__init__.py": "",
    "pkg/a.py": "X = 1\n",
    "pkg/b.py": "Y = 2\n",
    "pkg/data.json": '{"n": 3}\n',
    "pkg/tests/__init__.py": "",
    "pkg/tests/test_a.py": "import unittest\n\nfrom pkg import a\n\n\nclass A(unittest.TestCase):\n"
                           "    def test_x(self):\n        self.assertEqual(a.X, 1)\n",
    "pkg/tests/test_b.py": "import json\nimport unittest\nfrom pathlib import Path\n\n\nclass B(unittest.TestCase):\n"
                           "    def test_n(self):\n        data = Path(__file__).resolve().parents[1] / 'data.json'\n"
                           "        self.assertEqual(json.loads(data.read_text())['n'], 3)\n",
    "pkg/tests/test_c.py": "import subprocess\nimport sys\nimport unittest\n\n\nclass C(unittest.TestCase):\n"
                           "    def test_process(self):\n        subprocess.run([sys.executable, '-c', 'pass'], check=True)\n",
}


class FastAcceptanceTest(unittest.TestCase):
    def setUp(self):
        self.root = tree(self, FILES)
        self.map = self.root / "map.json"

    def fast(self, *more):
        """Run fast.py in the root on two workers; (exit code, all its output, the last line of its stdout)."""
        p = subprocess.run([sys.executable, str(FAST), "--top", str(self.root), "--start",
                            str(self.root / "pkg" / "tests"), "--map", str(self.map), "-j", "2", *more],
                           cwd=self.root, capture_output=True, text=True, timeout=180)
        return p.returncode, p.stdout + p.stderr, (p.stdout.strip().splitlines() or [""])[-1]

    def first(self):
        """The first run, which keeps the map."""
        code, out, _ = self.fast()
        self.assertEqual(code, 0, out)

    def test_ac1_a_first_run_runs_every_module_and_keeps_the_map(self):
        code, out, last = self.fast()
        self.assertEqual(code, 0, out)
        self.assertIn("Ran 3 tests", out)
        self.assertEqual(last, "OK", out)
        json.loads(self.map.read_text(encoding="utf-8"))  # the map is JSON

    def test_ac2_a_changed_module_picks_its_user_the_process_module_and_a_new_module(self):
        self.first()
        (self.root / "pkg" / "tests" / "test_d.py").write_text(PASS, encoding="utf-8")
        code, out, _ = self.fast("--changed", "pkg/a.py")
        self.assertEqual(code, 0, out)
        self.assertIn("Picked 3 of 4 modules", out)
        self.assertIn("Ran 3 tests", out)

    def test_ac3_a_changed_data_file_picks_the_module_that_read_it(self):
        self.first()
        code, out, _ = self.fast("--changed", "pkg/data.json")
        self.assertEqual(code, 0, out)
        self.assertIn("Picked 2 of 3 modules", out)
        self.assertIn("Ran 2 tests", out)

    def test_ac4_an_unused_file_picks_only_the_process_module_and_full_runs_all(self):
        self.first()
        code, out, _ = self.fast("--changed", "pkg/b.py")
        self.assertEqual(code, 0, out)
        self.assertIn("Picked 1 of 3 modules", out)
        self.assertIn("Ran 1 test", out)
        code, out, _ = self.fast("--full", "--changed", "pkg/b.py")
        self.assertEqual(code, 0, out)
        self.assertNotIn("Picked", out)
        self.assertIn("Ran 3 tests", out)

    def test_ac5_a_failing_module_exits_1_and_is_shown_whole(self):
        (self.root / "pkg" / "tests" / "test_e.py").write_text(FAIL, encoding="utf-8")
        code, out, last = self.fast("--full")
        self.assertEqual(code, 1, out)
        self.assertIn("=== pkg.tests.test_e ===", out)
        self.assertIn("test_wrong", out)
        self.assertEqual(last, "FAILED (failures=1)", out)


if __name__ == "__main__":
    unittest.main()
