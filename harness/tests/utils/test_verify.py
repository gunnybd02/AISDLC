"""h7.approval: verify runs the test command of the plan in force (its repo's, set by the server; else one the caller
gives) and keeps the receipt; a plan with no tests runs nothing and still keeps its receipt; a plan with tests and no
command is refused."""
import os
import unittest
import unittest.mock
from pathlib import Path

from harness.utils.plan.verify import verify
from harness.assemble.engine.ports import LedgerPort
from harness.tests.e2e import copy_tree, git_repo

PLAN = {"title": "Add a greeting", "files": ["hello.py"], "tests": ["test_hello.py"]}


class VerifyBlockTest(unittest.TestCase):
    def approved(self, files, **items):
        """The port and the desk id of an approved plan on a new repository holding files."""
        port = LedgerPort(copy_tree(self))
        repo = git_repo(self, files)
        plan_id, _, _ = port.present({"title": "t", "files": list(files), "root": str(repo), **items})
        port.approve("s1", port.waiting()[0])
        return port, plan_id

    def test_a_file_changed_while_the_tests_ran_is_no_pass(self):
        port, plan_id = self.approved({"a.py": "X = 1\n"}, tests=[])
        touch = ["{python}", "-c", "open('a.py', 'a').write('# touched')"]
        self.assertIn("changed while", verify(port, touch, plan_id))
        self.assertEqual(port.receipt(port.approved("s1"))["ok"], 0)

    def test_a_plan_without_tests_verifies_with_nothing_to_run(self):
        port, plan_id = self.approved({"a.md": "one\n"})  # a docs plan: no tests, no command
        self.assertIn("passed", verify(port, [], plan_id))
        self.assertEqual(port.receipt(port.approved("s1"))["ok"], 1)

    def test_a_plan_with_tests_and_no_command_is_refused(self):
        port, plan_id = self.approved({"a.py": "X = 1\n", "test_a.py": ""}, tests=["test_a.py"])
        with self.assertRaises(ValueError) as caught:
            verify(port, [], plan_id)
        self.assertIn("no test command", str(caught.exception))

    def test_a_projects_tests_never_see_the_harness_in_force(self):
        """A child's verify once ran the harness's suite with HARNESS_HOME set, and its tests wrote to the live ledger."""
        check = "import os, sys; sys.exit(1 if any(os.environ.get(k) for k in %r) else 0)" % (
            ("HARNESS_HOME", "HARNESS_CODE", "HARNESS_SESSION"),)
        port, plan_id = self.approved({"a.md": "one\n"})
        live = {"HARNESS_HOME": "/live/.claude", "HARNESS_CODE": "/live/code", "HARNESS_SESSION": "s-live"}
        with unittest.mock.patch.dict(os.environ, live):
            self.assertIn("passed", verify(port, ["{python}", "-c", check], plan_id))

    def test_the_tests_leave_no_bytecode_files(self):
        """s4.verify.no-pycache: a project without .gitignore keeps no __pycache__ after verify (a child's check counted
        it as uncommitted in the Aegis live run)."""
        port, plan_id = self.approved({"a.md": "one\n", "mod.py": "X = 1\n"})
        root = port.approved("s1")["root"]
        self.assertIn("passed", verify(port, ["{python}", "-c", "import mod"], plan_id))
        self.assertEqual([p.name for p in Path(root).rglob("__pycache__")], [])

    def test_the_tests_get_no_ledger_and_no_copy_is_made(self):
        """The copy verify once made in HARNESS_DB was read by nothing; a test that records builds its own home."""
        check = "import os, sys, tempfile; sys.exit(1 if 'HARNESS_DB' in os.environ else 0)"
        port, plan_id = self.approved({"a.md": "one\n"})
        with unittest.mock.patch("tempfile.TemporaryDirectory") as made:
            self.assertIn("passed", verify(port, ["{python}", "-c", check], plan_id))
        made.assert_not_called()

    def test_the_test_command_of_the_plan_runs_before_the_one_given(self):
        port, plan_id = self.approved({"a.md": "one\n"}, verify=["{python}", "-c", "pass"])  # set by the server
        self.assertIn("passed", verify(port, ["{python}", "-c", "raise SystemExit(1)"], plan_id))



class KeptLinesTest(unittest.TestCase):
    def test_s2_verify_failing_lines_each_failed_test_is_kept_ahead_of_the_last_lines(self):
        """s2.verify.failing-lines: each FAIL: or ERROR: line of the whole output (at most 10) is kept with its first
        error line, ahead of the last lines, even when the run printed far more than those last lines."""
        from harness.utils.plan.verify import LAST, MAX_FAILS, kept_lines
        blocks = []
        for n in range(12):
            blocks += ["=" * 70, f"FAIL: test_{n} (pkg.mod.Case.test_{n})", "-" * 70, "Traceback (most recent call last):",
                       f'  File "x.py", line {n}, in test_{n}', f"AssertionError: {n} != 0"]
        out = "\n".join(blocks + [f"noise {n}" for n in range(100)] + ["Ran 12 tests", "FAILED (failures=12)"])
        kept = kept_lines(out)
        named = [k for k in kept if k.startswith("FAIL: ")]
        self.assertEqual(named, [f"FAIL: test_{n} (pkg.mod.Case.test_{n})" for n in range(MAX_FAILS)])
        self.assertEqual(kept[kept.index(named[0]) + 1], "AssertionError: 0 != 0")
        self.assertEqual(kept[-1], "FAILED (failures=12)")
        self.assertEqual(kept[-LAST:], out.splitlines()[-LAST:])
        quiet = "\n".join([f"line {n}" for n in range(40)])
        self.assertEqual(kept_lines(quiet), quiet.splitlines()[-LAST:])


if __name__ == "__main__":
    unittest.main()
