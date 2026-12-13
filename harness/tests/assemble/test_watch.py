"""watch: the watcher looks at origin's main while a session is active and prepares the release of a new, fit main as
next; it never puts anything in force and never touches the clone."""
import os
import subprocess
import unittest
from pathlib import Path
from unittest import mock

from harness.assemble.engine import watch
from harness.tests import tree
from harness.utils.gateway.release import current, read_live, waiting

CODE = {"harness/__init__.py": "", "harness/a.py": "A = 1\n", ".claude/project.json": "{}\n"}


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True).stdout.strip()


class WatchTest(unittest.TestCase):
    def setUp(self):
        self.origin = tree(self, {**CODE, ".gitignore": ".claude/state/\n"})
        for args in (("init", "-q", "-b", "main"), ("config", "user.name", "t"), ("config", "user.email", "t@t"),
                     ("add", "-A"), ("commit", "-q", "-m", "start")):
            git(self.origin, *args)
        self.clone = tree(self, {}) / "clone"
        subprocess.run(["git", "clone", "-q", str(self.origin), str(self.clone)], check=True, capture_output=True)
        self.home = self.clone / ".claude"
        (self.home / "state" / "live").mkdir(parents=True)

    def merge_on_origin(self, value=2):
        (self.origin / "harness" / "a.py").write_text(f"A = {value}\n", encoding="utf-8")
        git(self.origin, "commit", "-q", "-am", f"A is {value}")

    def prepare(self, green=True, doctor=True):
        with mock.patch.object(watch, "ci_green", return_value=green), mock.patch.object(watch, "healthy", return_value=doctor):
            return watch.prepare(self.home)

    def test_watch_a_new_fit_main_is_built_and_named_next_and_the_clone_stays(self):
        """s2.prepare: next names the release of main; nothing is in force; the clone, its branch and the copy are left."""
        self.merge_on_origin()
        head = git(self.clone, "rev-parse", "HEAD")
        note = self.prepare()
        self.assertIn("is next", note)
        self.assertIsNotNone(waiting(self.home))
        self.assertIsNone(current(self.home))
        self.assertEqual(read_live(self.home, "main"), git(self.origin, "rev-parse", "HEAD"))
        self.assertEqual(git(self.clone, "rev-parse", "HEAD"), head)
        self.assertEqual((self.clone / "harness" / "a.py").read_text(encoding="utf-8"), "A = 1\n")
        self.assertFalse((self.home / "state" / "incoming").exists())
        self.assertEqual(read_live(self.home, "watch-note"), note)
        self.assertIn("already", self.prepare())  # the same main is not taken twice

    def test_watch_a_main_that_does_not_go_on_from_the_last_is_not_taken(self):
        """s2.refuse: a rewritten history is refused and the reason is kept; next stays the one before."""
        self.merge_on_origin()
        self.prepare()
        taken = waiting(self.home)
        (self.origin / "harness" / "a.py").write_text("A = 3\n", encoding="utf-8")
        git(self.origin, "commit", "-q", "-a", "--amend", "-m", "Rewritten")
        note = self.prepare()
        self.assertIn("rewritten", note)
        self.assertEqual(waiting(self.home), taken)
        self.assertEqual(read_live(self.home, "watch-note"), note)

    def test_watch_an_author_the_machine_does_not_list_is_not_taken(self):
        """s2.refuse: with state/trusted-authors, the author must be in it; the web's committer is allowed."""
        trusted = self.home / "state" / "trusted-authors"
        trusted.write_text("# who may change main\nsomeone@else\n", encoding="utf-8")
        self.merge_on_origin()
        self.assertIn("not in state/trusted-authors", self.prepare())
        self.assertIsNone(waiting(self.home))
        trusted.write_text("t@t\n", encoding="utf-8")
        self.assertIn("is next", self.prepare())

    def test_watch_a_main_with_no_green_ci_and_a_failing_doctor_is_not_taken(self):
        """s2.refuse: CI red and the doctor bad: refused; CI red but the doctor clean: taken."""
        self.merge_on_origin()
        self.assertIn("doctor finds problems", self.prepare(green=False, doctor=False))
        self.assertIsNone(waiting(self.home))
        self.merge_on_origin(3)
        self.assertIn("is next", self.prepare(green=False, doctor=True))

    def test_watch_a_release_that_failed_once_is_not_taken(self):
        """s2.refuse: a sha in state/live/bad is never named next."""
        self.merge_on_origin()
        self.prepare()
        release = waiting(self.home)
        (self.home / "state" / "live" / "next").unlink()
        (self.home / "state" / "live" / "main").unlink()
        (self.home / "state" / "live" / "bad").write_text(f"{release}\n", encoding="utf-8")
        self.assertIn("failed once", self.prepare())
        self.assertIsNone(waiting(self.home))

    def test_watch_it_looks_only_while_a_session_is_active_and_stops_when_idle(self):
        """s2.active: idle under 10 min: a look; 20 min: no look but it goes on; past 3 h: it stops and the pid goes."""
        idle = iter([0, 5 * 60_000, 20 * 60_000, 4 * 60 * 60_000])
        slept = []
        with mock.patch.object(watch, "idle_ms", side_effect=lambda home, now: next(idle)), \
                mock.patch.object(watch, "prepare") as looked:
            watch.run(self.home, sleep=slept.append, clock=lambda: 1.0)
        self.assertEqual(looked.call_count, 2)
        self.assertEqual(len(slept), 3)
        self.assertFalse((self.home / "state" / "watch.pid").exists())

    def test_watch_a_look_that_fails_does_not_stop_the_loop(self):
        """s2.active: an error in one look is reported and the next poll tries again."""
        idle = iter([0, 0, 4 * 60 * 60_000])
        with mock.patch.object(watch, "idle_ms", side_effect=lambda home, now: next(idle)), \
                mock.patch.object(watch, "prepare", side_effect=[RuntimeError("boom"), "ok"]) as looked:
            watch.run(self.home, sleep=lambda s: None, clock=lambda: 1.0)
        self.assertEqual(looked.call_count, 2)

    def test_watch_one_process_runs_at_a_time(self):
        """s2.active: a live pid blocks a second start; a dead one does not; the process is detached and quiet."""
        started = []

        def spawn(words, **kwargs):
            started.append((words, kwargs))
            return mock.Mock(pid=os.getpid())

        self.assertTrue(watch.ensure(self.home, spawn))
        self.assertFalse(watch.ensure(self.home, spawn))  # the pid is alive (this process)
        words, kwargs = started[0]
        self.assertEqual(words[1], "-c")
        self.assertTrue(kwargs["start_new_session"])
        self.assertEqual(kwargs["env"]["HARNESS_HOME"], str(self.home))
        Path(self.home / "state" / "watch.pid").write_text("999999999", encoding="utf-8")  # no such process
        self.assertTrue(watch.ensure(self.home, spawn))
        self.assertEqual(len(started), 2)

    def test_watch_the_poll_is_the_setting_and_falls_back_to_the_default(self):
        """s2.active: HARNESS_WATCH_SECONDS, 240 s when unset, not a number or not above zero."""
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("HARNESS_WATCH_SECONDS", None)
            self.assertEqual(watch.poll_seconds(), 240.0)
            os.environ["HARNESS_WATCH_SECONDS"] = "90"
            self.assertEqual(watch.poll_seconds(), 90.0)
            os.environ["HARNESS_WATCH_SECONDS"] = "-1"
            self.assertEqual(watch.poll_seconds(), 240.0)


if __name__ == "__main__":
    unittest.main()
