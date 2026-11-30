"""Undo (utils/plan/undo.py, plan 199): the harness deletes the files a session made outside its plan, and only those:
each one the repository does not track and the plan does not name, holding content the session wrote."""
import unittest
from pathlib import Path

from harness.utils.ledger.writes import content_hash, real
from harness.utils.plan import undo
from harness.tests.e2e import git_repo


class UndoTest(unittest.TestCase):
    def setUp(self):
        self.repo = Path(real(str(git_repo(self, {"hug.py": "X = 1\n", "tests/test_hug.py": "def test_x():\n    pass\n"}))))
        self.plan = {"root": str(self.repo), "files": ["hug.py"], "tests": ["tests/test_hug.py"], "plan_id": "pd-x"}

    def make(self, rel, text="bytes\n"):
        """A file the session made: it exists, and its content is in the session's writes."""
        path = self.repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return real(str(path))

    def test_s3_undo_own_leftover_deletes_the_sessions_files_and_the_empty_cache_folders(self):
        """s3.undo.own-leftover: files the repository does not track, whose content the session wrote, are deleted by
        a path from the plan's root or an absolute one, each once; the __pycache__ folders left empty go too."""
        pyc = self.make("__pycache__/hug.cpython-313.pyc")
        nested = self.make("tests/ac/__pycache__/test_hug_ac.cpython-313.pyc")
        stray = self.make("notes.txt", "a draft\n")
        written = {p: {content_hash(p)} for p in (pyc, nested, stray)}
        done = undo.undo(self.plan, written, ["__pycache__/hug.cpython-313.pyc", nested, nested, "notes.txt"])
        self.assertEqual(done, [pyc, nested, stray])
        for path in (pyc, nested, stray):
            self.assertFalse(Path(path).exists())
        self.assertFalse((self.repo / "__pycache__").exists())
        self.assertFalse((self.repo / "tests" / "ac" / "__pycache__").exists())
        self.assertTrue((self.repo / "tests" / "ac").is_dir())  # only the cache folder goes

    def test_s3_undo_refused_names_each_path_and_deletes_nothing(self):
        """s3.undo.refused: a tracked file, a plan file, a path outside the repository, a missing file, or content the
        session did not write is refused, each named; with one refused path nothing is deleted."""
        mine = self.make("__pycache__/hug.cpython-313.pyc")
        other = self.make("other.txt", "someone else's\n")
        (self.repo / "hug.py").write_text("X = 2\n")
        written = {mine: {content_hash(mine)}, other: {"0" * 40},
                   real(str(self.repo / "hug.py")): {content_hash(str(self.repo / "hug.py"))}}
        cases = {"hug.py": "a file of the plan", "tests/test_hug.py": "a file of the plan",
                 "other.txt": "not one this session wrote", "gone.txt": "no such file",
                 "/elsewhere/a.pyc": "not in the plan's repository"}
        for path, why in cases.items():
            with self.subTest(path=path):
                with self.assertRaises(undo.UndoError) as e:
                    undo.undo(self.plan, written, [mine, path])
                self.assertIn(why, str(e.exception))
                self.assertTrue(Path(mine).exists())  # nothing was deleted
        tracked = {**self.plan, "files": [], "tests": []}  # hug.py is no plan file here: the repository tracks it
        with self.assertRaises(undo.UndoError) as e:
            undo.undo(tracked, written, ["hug.py"])
        self.assertIn("the repository tracks it", str(e.exception))
        with self.assertRaises(undo.UndoError):
            undo.undo(self.plan, written, [])


if __name__ == "__main__":
    unittest.main()
