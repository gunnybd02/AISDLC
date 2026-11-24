"""Acceptance tests of the mapdir child (locked): verify keeps the fast runner's map in the git folder of the clone
(utils/plan/verify.map_path), never as a file in the work tree, and passes it to the runner (verify.fast_of)."""
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

from harness.utils.plan import verify
from harness.tests import tree

DISCOVER = ["{python}", "-m", "unittest", "discover", "-s", "tests", "-t", "."]


def git(repo, *args):
    """The output of git in repo."""
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True).stdout


class VerifyMapAcceptanceTest(unittest.TestCase):
    def setUp(self):
        self.repo = tree(self, {"a.py": "1\n", "sub/b.py": "1\n", "tests/__init__.py": ""})
        for args in (("init", "-q", "-b", "main"), ("config", "user.name", "t"), ("config", "user.email", "t@t"),
                     ("add", "-A"), ("commit", "-q", "-m", "start")):
            git(self.repo, *args)
        self.git_dir = (self.repo / ".git").resolve()

    def test_ac1_the_map_is_in_the_git_folder_of_the_clone(self):
        for folder in (self.repo, self.repo / "sub"):
            with self.subTest(folder=folder):
                path = verify.map_path(str(folder))
                self.assertTrue(Path(path).is_absolute(), path)
                self.assertEqual(Path(path).resolve(), self.git_dir / "harness-fast-map.json")

    def test_ac2_a_folder_in_no_clone_keeps_the_old_name(self):
        loose = tree(self, {"x.py": ""})
        self.assertEqual(Path(verify.map_path(str(loose))).resolve(), (loose / "fast_map.json").resolve())

    def test_ac3_fast_of_passes_the_map_path_to_the_runner(self):
        runner = tree(self, {"fast.py": ""}) / "fast.py"  # a runner that exists, so verify goes through it
        command = [sys.executable if w == "{python}" else w for w in DISCOVER]
        with mock.patch.object(verify, "FAST", str(runner)):
            words = verify.fast_of({"root": str(self.repo)}, command)
        self.assertEqual(words[:2], [sys.executable, str(runner)])
        self.assertEqual(Path(words[words.index("--map") + 1]).resolve(), self.git_dir / "harness-fast-map.json")
        self.assertFalse((self.repo / "fast_map.json").exists())


if __name__ == "__main__":
    unittest.main()
