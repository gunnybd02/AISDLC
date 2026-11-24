"""fast: picking the test modules a change touches, and reading a path as the map keeps it."""
import unittest
from pathlib import Path

from harness.utils.plan.fast import may_read_tree, pick, relative, source_of, summary

KNOWN = {"t.a": {"reads": ["pkg/a.py"], "process": False}, "t.b": {"reads": ["pkg/b.py"], "process": False},
         "t.c": {"reads": [], "process": True}}


class FastTest(unittest.TestCase):
    def test_pick_a_reader_a_process_module_and_a_new_module(self):
        self.assertEqual(pick(["t.a", "t.b", "t.c", "t.d"], KNOWN, {"pkg/a.py"}), ["t.a", "t.c", "t.d"])

    def test_pick_an_unused_file_picks_only_the_process_module(self):
        self.assertEqual(pick(["t.a", "t.b", "t.c"], KNOWN, {"x.py"}), ["t.c"])

    def test_source_of_a_cached_file(self):
        self.assertEqual(source_of("/r/pkg/__pycache__/a.cpython-312.pyc"), str(Path("/r/pkg/a.py")))
        self.assertEqual(source_of("/r/pkg/a.py"), "/r/pkg/a.py")

    def test_relative_a_path_under_top(self):
        top = Path(__file__).resolve().parents[3]
        self.assertEqual(relative(str(top / "x" / "y.py"), top), "x/y.py")

    def test_a_process_may_read_the_tree_only_when_it_can(self):
        root = Path(__file__).resolve().parents[3]
        popen = "subprocess.Popen"
        self.assertTrue(may_read_tree(popen, ("python3", ["python3", "x.py"], None, None), root))
        self.assertTrue(may_read_tree(popen, ("ls", ["ls"], str(root), None), root))
        self.assertTrue(may_read_tree(popen, ("cat", ["cat", str(root / "a.py")], None, None), root))
        self.assertFalse(may_read_tree(popen, ("git", ["git", "init", "-q", "/nowhere/x"], None, None), root))
        self.assertTrue(may_read_tree("os.system", ("ls",), root))

    def test_summary_names_the_failures(self):
        row = {"run": 2, "failures": 1, "errors": 0, "skipped": 0, "ok": False}
        text, ok = summary([row], 0.1, 1)
        self.assertFalse(ok)
        self.assertEqual(text.splitlines()[-1], "FAILED (failures=1)")


if __name__ == "__main__":
    unittest.main()
