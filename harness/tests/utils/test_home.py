"""Home (utils/plan/home.py): the harness home's clone, where harness files are committed, is found for the repository
it was cloned from, and only for it."""
import subprocess
import unittest
from pathlib import Path
from unittest import mock

from harness.utils.plan import home
from harness.tests import tree
from harness.tests.e2e import git_repo

HARNESS = "https://github.com/Owner/Harness.git"


class HomeTest(unittest.TestCase):
    def setUp(self):
        self.clone = git_repo(self, {".claude/harness/a.py": "X = 1\n"})
        subprocess.run(["git", "-C", str(self.clone), "remote", "add", "origin", HARNESS], check=True)

    def found(self, urls, where=None):
        """home_clone with HARNESS_HOME set to where (the clone's .claude folder by default)."""
        with mock.patch.dict("os.environ", {home.HOME_ENV: str(self.clone / ".claude") if where is None else where}):
            return home.home_clone(urls)

    def test_the_home_clone_is_found_for_its_own_repository_only(self):
        """s1.home.clone: any form of its URL finds the clone; another repository, no home, or a home in no clone
        finds none."""
        for url in ("https://github.com/owner/harness", "git@github.com:Owner/Harness.git", HARNESS + "/"):
            with self.subTest(url=url):
                self.assertEqual(Path(self.found([url])).resolve(), self.clone.resolve())
        self.assertEqual(Path(self.found(["https://github.com/owner/shop", HARNESS])).resolve(), self.clone.resolve())
        self.assertIsNone(self.found(["https://github.com/owner/shop"]))
        self.assertIsNone(self.found([]))
        self.assertIsNone(self.found([HARNESS], where=""))
        self.assertIsNone(self.found([HARNESS], where=str(tree(self, {}))))

    def test_only_the_homes_own_files_need_the_home(self):
        """s1.work.own-checkout: a card of .claude/ files needs the home's clone; harness code and others do not."""
        self.assertTrue(home.needs_home(["harness/a.py", ".claude/docs/x.md"]))
        self.assertTrue(home.needs_home(["./.claude/project/behaviors.json"]))
        self.assertTrue(home.needs_home([".claude\\settings.json"]))
        self.assertFalse(home.needs_home(["harness/utils/plan/fast.py", "harness/tests/e2e/test_fast_ac.py"]))
        self.assertFalse(home.needs_home(["src/.claude.py", "docs/a.md"]))
        self.assertFalse(home.needs_home([]))

    def test_origin_of_reads_the_clone_remote(self):
        """The origin of a folder in a clone, and "" outside any clone."""
        self.assertEqual(home.origin_of(str(self.clone / ".claude")), HARNESS)
        self.assertEqual(home.origin_of(str(tree(self, {}))), "")


if __name__ == "__main__":
    unittest.main()
