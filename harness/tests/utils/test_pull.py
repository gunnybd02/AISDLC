"""pull: main is brought into a clone by a fast-forward when the clone is on main and clean; otherwise a copy of origin's
main is exported beside it and the clone is left as it is."""
import subprocess
import unittest
from pathlib import Path

from harness.tests import tree
from harness.utils.gateway.release import stamp
from harness.utils.git.pull import Blocked, PullError, bring, drop_incoming, fast_forward, incoming

CODE = {"harness/__init__.py": "", "harness/a.py": "A = 1\n", "harness/sub/b.py": "B = 1\n", ".claude/project.json": "{}\n",
        "other.txt": "not code\n"}


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True).stdout.strip()


class PullTest(unittest.TestCase):
    def setUp(self):
        self.origin = tree(self, {**CODE, ".gitignore": ".claude/state/\n"})
        for args in (("init", "-q", "-b", "main"), ("config", "user.name", "t"), ("config", "user.email", "t@t"),
                     ("add", "-A"), ("commit", "-q", "-m", "start")):
            git(self.origin, *args)
        self.clone = tree(self, {}) / "clone"
        subprocess.run(["git", "clone", "-q", str(self.origin), str(self.clone)], check=True, capture_output=True)
        self.home = self.clone / ".claude"

    def merge_on_origin(self):
        (self.origin / "harness" / "a.py").write_text("A = 2\n", encoding="utf-8")
        git(self.origin, "commit", "-q", "-am", "A is two")

    def test_pull_a_clean_clone_on_main_is_fast_forwarded(self):
        """pull.ff: nothing exported; the clone holds main."""
        self.merge_on_origin()
        before, after, source = bring(self.home)
        self.assertIsNone(source)
        self.assertNotEqual(before, after)
        self.assertEqual(after, git(self.clone, "rev-parse", "HEAD"))
        self.assertEqual((self.clone / "harness" / "a.py").read_text(encoding="utf-8"), "A = 2\n")

    def test_pull_a_clone_off_main_gets_a_copy_of_main_and_stays_as_it_is(self):
        """pull.off-main: the copy holds main's harness folder and only it; the clone's branch and files do not move."""
        git(self.clone, "checkout", "-q", "-b", "mine")
        self.merge_on_origin()
        head = git(self.clone, "rev-parse", "HEAD")
        before, after, source = bring(self.home)
        self.assertEqual(before, head)
        self.assertEqual(after, git(self.origin, "rev-parse", "HEAD"))
        self.assertEqual((source / "harness" / "a.py").read_text(encoding="utf-8"), "A = 2\n")
        self.assertEqual((source / "harness" / "sub" / "b.py").read_text(encoding="utf-8"), "B = 1\n")
        self.assertEqual(sorted(p.name for p in source.iterdir()), ["harness"])
        self.assertEqual(git(self.clone, "rev-parse", "--abbrev-ref", "HEAD"), "mine")
        self.assertEqual(git(self.clone, "rev-parse", "HEAD"), head)
        self.assertEqual((self.clone / "harness" / "a.py").read_text(encoding="utf-8"), "A = 1\n")

    def test_pull_a_local_change_or_a_loose_file_is_left_alone_and_main_is_still_taken(self):
        """pull.dirty: both stop the fast-forward, neither stops the copy; the files stay."""
        self.merge_on_origin()
        (self.clone / "harness" / "b2.py").write_text("x = 1\n", encoding="utf-8")  # loose
        self.assertRaises(Blocked, fast_forward, self.home)
        _, _, source = bring(self.home)
        self.assertEqual((source / "harness" / "a.py").read_text(encoding="utf-8"), "A = 2\n")
        self.assertTrue((self.clone / "harness" / "b2.py").is_file())
        (self.clone / "harness" / "a.py").write_text("A = 7\n", encoding="utf-8")  # a change of its own
        _, _, source = bring(self.home)
        self.assertEqual((source / "harness" / "a.py").read_text(encoding="utf-8"), "A = 2\n")
        self.assertEqual((self.clone / "harness" / "a.py").read_text(encoding="utf-8"), "A = 7\n")

    def test_pull_the_copy_has_the_sha_of_the_code_of_main_and_is_deleted_on_request(self):
        """pull.drop: a release built from the copy equals main's own; drop_incoming leaves nothing in state."""
        git(self.clone, "checkout", "-q", "-b", "mine")
        self.merge_on_origin()
        _, source = incoming(self.home)
        git(self.clone, "checkout", "-q", "main")
        git(self.clone, "pull", "-q", "--ff-only")
        self.assertEqual(stamp(source), stamp(self.home))
        drop_incoming(source)
        self.assertFalse(Path(source).exists())
        self.assertFalse((self.home / "state" / "incoming" / Path(source).name).exists())

    def test_pull_no_clone_is_an_error_not_a_crash(self):
        """pull.none: a home in no clone says why."""
        lone = tree(self, {".claude/project.json": "{}\n"})
        self.assertRaises(PullError, bring, lone / ".claude")


if __name__ == "__main__":
    unittest.main()
