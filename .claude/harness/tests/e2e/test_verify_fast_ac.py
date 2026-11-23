"""Acceptance tests of the verify child (locked): verify runs a plan's plain unittest discover command through the fast
runner by itself (utils/plan/verify.fast_command), with the files the branch changed (utils/plan/verify.changed_files);
any other command runs as given."""
import subprocess
import unittest
from pathlib import Path

from harness.utils.plan import verify
from harness.tests import tree

FAST = str(Path(verify.__file__).with_name("fast.py"))
PY = "/usr/bin/python3"
DISCOVER = [PY, "-m", "unittest", "discover", "-s", ".claude/harness/tests", "-t", ".claude"]
HEAD = [PY, FAST, "--top", ".claude", "--start", ".claude/harness/tests", "--map", "/m.json"]


def git(repo, *args):
    """The output of git in repo."""
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True).stdout


class VerifyFastAcceptanceTest(unittest.TestCase):
    def test_ac1_a_unittest_discover_command_runs_through_the_fast_runner(self):
        self.assertEqual(verify.fast_command(DISCOVER, ["a.py", "b.py"], False, "/m.json"),
                         HEAD + ["--changed", "a.py", "b.py"])
        long = [PY, "-m", "unittest", "discover", "--start-directory", ".claude/harness/tests",
                "--top-level-directory", ".claude"]
        self.assertEqual(verify.fast_command(long, ["a.py", "b.py"], False, "/m.json"),
                         HEAD + ["--changed", "a.py", "b.py"])
        self.assertEqual(verify.fast_command([PY, "-m", "unittest", "discover", "-s", "tests"], [], False, "/m.json"),
                         [PY, FAST, "--top", "tests", "--start", "tests", "--map", "/m.json", "--changed"])

    def test_ac2_full_or_unknown_changes_run_every_module(self):
        self.assertEqual(verify.fast_command(DISCOVER, ["a.py"], True, "/m.json"), HEAD + ["--full"])
        self.assertEqual(verify.fast_command(DISCOVER, None, False, "/m.json"), HEAD + ["--full"])

    def test_ac3_any_other_command_runs_as_given(self):
        for command in (["npm", "test"], [PY, "-c", "pass"], [PY, "-m", "unittest", "tests.test_x"],
                        [PY, "-m", "unittest", "discover", "-s", "tests", "-p", "check_*.py"],
                        [PY, ".claude/harness/tests/parallel.py"]):
            with self.subTest(command=command):
                self.assertEqual(verify.fast_command(command, ["a.py"], False, "/m.json"), command)

    def test_ac4_the_changed_files_are_the_branch_the_uncommitted_and_the_new_files(self):
        repo = tree(self, {"a.py": "1\n", "b.py": "1\n", "c.py": "1\n", "sub/e.py": "1\n"})
        for args in (("init", "-q", "-b", "main"), ("config", "user.name", "t"), ("config", "user.email", "t@t"),
                     ("add", "-A"), ("commit", "-q", "-m", "start"), ("switch", "-q", "-c", "work")):
            git(repo, *args)
        (repo / "a.py").write_text("2\n")
        (repo / "sub" / "e.py").write_text("2\n")
        git(repo, "commit", "-q", "-am", "work")
        (repo / "b.py").write_text("2\n")  # not committed
        (repo / "d.py").write_text("1\n")  # new
        self.assertEqual(verify.changed_files(str(repo), "main"), ["a.py", "b.py", "d.py", "sub/e.py"])
        self.assertEqual(verify.changed_files(str(repo / "sub"), "main"), ["e.py"])
        self.assertIsNone(verify.changed_files(str(repo), "nowhere"))


if __name__ == "__main__":
    unittest.main()
