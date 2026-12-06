"""The parallel runner (tests/parallel.py), run as a program on a small tree of fake test modules: it runs every module,
counts as unittest does, shows a failing module whole and exits 1; all green exits 0."""
import subprocess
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


def mover(marker, always):
    """A test module that commits to the repository: always, or only the first time (the marker file is then made)."""
    gate = "" if always else (f"        import os\n        if os.path.exists({str(marker)!r}):\n            return\n"
                              f"        open({str(marker)!r}, 'w').close()\n")
    return ("import subprocess, unittest\nfrom pathlib import Path\n\nclass M(unittest.TestCase):\n    def test_m(self):\n"
            f"{gate}        top = Path(__file__).resolve().parents[2]\n"
            "        subprocess.run(['git', '-c', 'user.name=x', '-c', 'user.email=x@x', 'commit', '--allow-empty',"
            " '-m', 'm'], cwd=top, check=True, capture_output=True)\n")


class AloneTest(unittest.TestCase):
    fake, runner = ParallelTest.fake, ParallelTest.runner

    def repo(self, files, mover_text=None):
        top = self.fake(files)
        if mover_text:
            (top / "fakepkg/tests/test_m.py").write_text(mover_text(top))
        for words in (["init", "-q"], ["add", "-A"],
                      ["-c", "user.name=x", "-c", "user.email=x@x", "commit", "-q", "-m", "i"]):
            subprocess.run(["git", *words], cwd=top, check=True, capture_output=True)
        return top

    def test_a_flagged_module_that_moves_nothing_alone_is_cleared(self):
        """p278.guardalone.ac1: moved in the pool, nothing alone: it passes and is named as cleared."""
        top = self.repo({"test_a.py": PASS}, lambda t: mover(t / "marker", False))
        code, out, err = self.runner(top, "-j", "2")
        self.assertEqual(code, 0, out + err)
        self.assertIn("cleared: fakepkg.tests.test_m", out)
        self.assertTrue(out.rstrip().endswith("OK"), out)

    def test_a_module_that_moves_again_alone_fails_naming_the_move(self):
        """p278.guardalone.ac2: moved in the pool and again alone: it fails, the output names the move."""
        top = self.repo({"test_a.py": PASS}, lambda t: mover(t / "unused", True))
        code, out, err = self.runner(top, "-j", "2")
        self.assertEqual(code, 1, out + err)
        self.assertIn("=== fakepkg.tests.test_m (alone) ===", out)
        self.assertIn("the test run moved the repository", out)
        # another module may be flagged too, as it ran beside the mover: it is cleared, but the mover never is
        self.assertNotIn("cleared: fakepkg.tests.test_m", out)

    def test_the_alone_result_replaces_the_pool_result_and_a_clean_run_is_as_before(self):
        """p278.guardalone.ac3: counts hold the alone run once; with no flagged module nothing is rerun or cleared."""
        top = self.repo({"test_a.py": PASS}, lambda t: mover(t / "marker", False))
        code, out, err = self.runner(top, "-j", "2")
        self.assertEqual(code, 0, out + err)
        self.assertIn("Ran 3 tests in", out)  # test_a 2 + test_m 1: the module is counted once
        self.assertIn("(2 modules)", out)
        code, out, err = self.runner(self.repo({"test_a.py": PASS}))
        self.assertEqual(code, 0, out + err)
        self.assertNotIn("cleared", out)
        self.assertNotIn("alone", out)


if __name__ == "__main__":
    unittest.main()
