"""plan steps (mcp/actions/steps.py): test_add registers a test of a behaviour of the caller's plan (plan 195); undo
deletes a file the caller made outside its plan (plan 199)."""
import os
import subprocess
import unittest
from unittest import mock

from harness.assemble.engine.ports import LedgerPort
from harness.mcp.actions import steps
from harness.mcp.actions.steps import StepDone, TestAdd, map_sync_line
from harness.utils.context import checkpoints, semantic, sync
from harness.utils.contracts import ActionContext, ActionError
from harness.tests import tree
from harness.tests.e2e import copy_tree, git_repo


class TestAddTest(unittest.TestCase):
    def setUp(self):
        self.port = LedgerPort(copy_tree(self))
        self.repo = git_repo(self, {"app.py": "X = 1\n", "tests/test_app.py": "def test_x():\n    pass\n"})

    def run_it(self, sid, **args):
        ports = {"plans": self.port, "session": lambda: sid}
        return TestAdd().run(ActionContext(ports), args)

    def test_s2_steps_test_add_registers_a_test_of_the_callers_plan(self):
        """s2.steps.test-add: a path from the plan's root or absolute is registered for the behaviour, active when the
        file exists and pending when not; no plan, a bad id or no what is refused."""
        self.port.present({"title": "lane card", "files": ["app.py"], "root": str(self.repo)}, sid="s1~thanks")
        self.port.approve("s1~thanks", self.port.waiting()[0])
        said = self.run_it("s1~thanks", file="tests/test_app.py", behavior="p195.thanks.ac1", what="AC1: x is 1")
        self.assertEqual(said, "behaviour p195.thanks.ac1: test tests/test_app.py added (active).")
        later = self.run_it("s1~thanks", file=str(self.repo / "tests/test_more.py"), behavior="p195.thanks.ac2",
                            what="AC2: later")
        self.assertIn("added (pending)", later)
        registry = self.port.registry(self.port.approved("s1~thanks"))
        self.assertEqual(registry["p195.thanks.ac1"]["tests"], ["tests/test_app.py"])
        with self.assertRaises(ActionError):
            self.run_it("s2", file="tests/test_app.py", behavior="p195.thanks.ac1", what="AC1")  # no plan in force
        for bad in ({"behavior": "Not An Id", "what": "AC1"}, {"behavior": "p195.thanks.ac1", "what": " "}):
            with self.assertRaises(ActionError):
                self.run_it("s1~thanks", file="tests/test_app.py", **bad)

    def test_s3_steps_undo_deletes_the_callers_own_leftover_and_records_it(self):
        """s3.steps.undo (plan 199): plan.undo deletes a file the caller's session (a lane's too) made outside its plan
        and records the delete as its write; a file another session wrote, or no plan in force, is refused."""
        from harness.mcp.actions.steps import Undo
        from harness.utils.ledger import writes
        self.port.present({"title": "lane card", "files": ["app.py"], "root": str(self.repo)}, sid="s1~hug")
        self.port.approve("s1~hug", self.port.waiting()[0])
        pyc = self.repo / "__pycache__" / "app.cpython-313.pyc"
        pyc.parent.mkdir()
        pyc.write_bytes(b"bytes")
        self.port.write(lambda con, rec: writes.wrote(con, "s1~hug", str(pyc)))

        def undo_it(sid, files):
            return Undo().run(ActionContext({"plans": self.port, "session": lambda: sid}), {"files": files})
        with self.assertRaises(ActionError):
            undo_it("s2", [str(pyc)])  # no plan in force
        said = undo_it("s1~hug", ["__pycache__/app.cpython-313.pyc"])
        self.assertIn("Deleted 1 file(s) this session made outside plan", said)
        self.assertFalse(pyc.exists())
        self.assertIn("", self.port.written("s1~hug")[writes.real(str(pyc))])  # the delete is the lane's write
        (self.repo / "notes.txt").write_text("not the lane's\n")
        with self.assertRaises(ActionError) as e:
            undo_it("s1~hug", ["notes.txt"])
        self.assertIn("not one this session wrote", str(e.exception))


URL = "https://github.com/acme/shop"
MAP = """\
repo: https://github.com/acme/shop
modules:
  src/plan:
    path: src/plan/
    does: the plan
    features:
      steps:
        does: Ends a step.
        why: ""
        ac: []
        code: [src/plan/steps.py]
        tests: [tests/test_steps.py]
"""
CODE = {"src/plan/__init__.py": "", "src/plan/steps.py": '"""Ends a step."""\nX = 1\n',
        "tests/test_steps.py": "from plan import steps\n"}
GIVEN = [{"id": "p246.stepsync.ac2", "what": "a step is proven", "why": "every step is proven",
          "tests": ["tests/test_steps.py"]}]


def run_git(folder, *words):
    return subprocess.run(["git", "-C", str(folder), "-c", "user.name=t", "-c", "user.email=t@t", *words],
                          check=True, capture_output=True, text=True).stdout.strip()


class MapSyncTest(unittest.TestCase):
    def setUp(self):
        self.context = tree(self, {"repos.yaml": f"shop:\n  url: {URL}\n", "shop/semantic.yaml": "# draft\n" + MAP})
        self.clone = tree(self, CODE)
        run_git(self.clone, "init", "-q", "-b", "main")
        run_git(self.clone, "remote", "add", "origin", URL + ".git")
        run_git(self.clone, "add", "-A")
        run_git(self.clone, "commit", "-q", "-m", "base")
        sync.sync(semantic.repo_map(str(self.context), URL), str(self.clone), URL, "setup")
        (self.clone / "src/plan/steps.py").write_text('"""Ends a step."""\nX = 2\n')
        run_git(self.clone, "add", "-A")
        run_git(self.clone, "commit", "-q", "-m", "step")
        self.env = mock.patch.dict(os.environ, {"HARNESS_CONTEXT": str(self.context)})
        self.env.start()
        self.addCleanup(self.env.stop)

    def test_p246_stepsync_ac1_step_done_answers_the_sync_line_and_checkpoints_gets_the_commit(self):
        """AC1: with HARNESS_CONTEXT mapping the repository the sync line is answered and checkpoints.csv gets the
        step's commit."""
        line = map_sync_line(str(self.clone), GIVEN, "session-abc")
        self.assertTrue(line.startswith("Map synced at "), line)
        rows = checkpoints.rows(self.context / checkpoints.FILE)
        self.assertEqual(rows[-1]["commit"], run_git(self.clone, "rev-parse", "HEAD"))
        self.assertEqual(len(rows), 2)

    def test_p246_stepsync_ac2_the_steps_behaviours_are_drafted_into_the_features_its_files_touched(self):
        """AC2: the finished step's behaviours are drafted '[from <id>]' into the features its files touched."""
        map_sync_line(str(self.clone), GIVEN, "session-abc")
        entry = semantic.feature(semantic.repo_map(str(self.context), URL), "steps")
        self.assertEqual(entry["ac"], ["a step is proven [from p246.stepsync.ac2]"])

    def test_p246_stepsync_ac3_no_context_or_no_map_answers_as_before_and_an_error_is_one_line(self):
        """AC3: with no HARNESS_CONTEXT or no map nothing is added; a sync error is one line and the step stays done."""
        with mock.patch.dict(os.environ, {"HARNESS_CONTEXT": ""}):
            self.assertEqual(map_sync_line(str(self.clone), GIVEN, "s"), "")
        run_git(self.clone, "remote", "set-url", "origin", "https://github.com/acme/other.git")
        self.assertEqual(map_sync_line(str(self.clone), GIVEN, "s"), "")  # a repository the context does not map
        run_git(self.clone, "remote", "set-url", "origin", URL + ".git")
        with mock.patch.object(sync, "sync", side_effect=semantic.ContextError("boom\nsecond line")):
            line = map_sync_line(str(self.clone), GIVEN, "s")
        self.assertEqual(line, "Map sync failed (the step stays done): boom")
        ports = {"plans": mock.Mock(), "session": lambda: "s", "commit_judge": None, "git_judge": None}
        with mock.patch.object(steps, "step_owed", return_value=(GIVEN, str(self.clone))), \
                mock.patch.object(steps, "step_done", return_value="Committed abc."), \
                mock.patch.object(steps, "map_sync_line", return_value=line):
            said = StepDone().run(ActionContext(ports), {"message": "m"})
        self.assertEqual(said, f"Committed abc.\n{line}")


if __name__ == "__main__":
    unittest.main()
