"""places: the working folder a session's copies and ticket files are written into (utils/ledger/places.py)."""
import unittest

from harness.assemble.engine.ports import LedgerPort
from harness.tests import tree
from harness.utils.ledger import places


class OuterFolderTest(unittest.TestCase):
    def setUp(self):
        self.port = LedgerPort(tree(self, {}))
        self.work = (tree(self, {"w/harness/gear/x.py": ""}) / "w").resolve()
        self.other = (tree(self, {"o/y": ""}) / "o").resolve()

    def test_s1_a_subfolder_keeps_the_outer_folder_and_a_folder_outside_replaces_it(self):
        """s1.places.outer (plan 150): a working folder inside the one kept does not replace it, so a cd into
        harness/ does not move the copies; a folder outside the kept one still replaces it, as before."""
        places.keep_working(self.port, "s1", str(self.work))
        places.keep_working(self.port, "s1", str(self.work / "harness"))
        places.keep_working(self.port, "s1", str(self.work / "harness" / "gear"))
        self.assertEqual(places.working(self.port, "s1"), str(self.work))
        places.keep_working(self.port, "s1", str(self.other))
        self.assertEqual(places.working(self.port, "s1"), str(self.other))

    def test_a_session_that_starts_in_a_subfolder_moves_out_to_its_parent(self):
        """The first folder seen is kept until a folder outside it comes: a parent of the kept folder is outside it."""
        places.keep_working(self.port, "s1", str(self.work / "harness"))
        self.assertEqual(places.working(self.port, "s1"), str(self.work / "harness"))
        places.keep_working(self.port, "s1", str(self.work))
        self.assertEqual(places.working(self.port, "s1"), str(self.work))

    def test_each_session_keeps_its_own_folder(self):
        places.keep_working(self.port, "s1", str(self.work))
        places.keep_working(self.port, "s2", str(self.work / "harness"))
        self.assertEqual(places.working(self.port, "s2"), str(self.work / "harness"))
        self.assertEqual(places.working(self.port, "s1"), str(self.work))


class RepoNameTest(unittest.TestCase):
    def test_s1_a_clone_is_named_by_its_origin_and_a_clone_with_none_by_its_folder(self):
        """s1.places.repo-name (plan 214): a clone in a folder named .harness whose origin is .../AISDLC.git names its
        project AISDLC; a clone with no origin keeps its folder name."""
        import shutil
        import subprocess
        from unittest import mock
        from harness.tests.e2e import git_repo
        from harness.utils.ledger import copies
        made = git_repo(self, {"a.txt": "x\n"})
        home = tree(self, {}) / ".harness"  # inside a temp folder of this test, removed with it
        shutil.move(str(made), str(home))
        self.assertEqual(places.repo_name(home), ".harness")  # no origin yet: its folder's name
        for url, name in (("https://github.com/gunnybd02/AISDLC.git", "AISDLC"),
                          ("http://local_proxy@127.0.0.1:9/git/gunnybd02/AISDLC", "AISDLC"),
                          ("git@github.com:gunnybd02/Aegis.git", "Aegis")):
            subprocess.run(["git", "-C", str(home), "remote", "remove", "origin"], capture_output=True)
            subprocess.run(["git", "-C", str(home), "remote", "add", "origin", url], check=True, capture_output=True)
            self.assertEqual(places.repo_name(home), name, url)
        self.assertEqual(copies.where(home), {"repo": "Aegis", "branch": "work"})
        with mock.patch.object(places, "top", return_value=str(home)):
            self.assertEqual(places.harness_project(), "Aegis")  # the home clone's name is its origin's
        self.assertEqual(places.project(""), places.harness_project())


if __name__ == "__main__":
    unittest.main()
