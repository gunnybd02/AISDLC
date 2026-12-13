"""ci_trust: main's release skips the machine's own doctor only when every CI check of the clone's exact commit is green
and the clone has no change of its own; anything else runs the doctor as before."""
import subprocess
import unittest
from unittest import mock

from harness.assemble.engine import cli_live
from harness.assemble.engine.ci_trust import ci_green
from harness.tests import tree
from harness.utils.git.github import GitHubError

URL = "https://github.com/acme/shop.git"


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True).stdout.strip()


def github_says(runs=None, error=None, seen=None):
    """A fake GitHub: the check runs it answers, or the error it raises; the paths asked are kept in seen."""
    def call(method, path, fields=None):
        if seen is not None:
            seen.append(path)
        if error:
            raise GitHubError(error)
        return {"check_runs": runs or []} if "check-runs" in path else {"statuses": []}
    return call


def run(conclusion, status="completed"):
    return {"name": "tests", "status": status, "conclusion": conclusion}


class CiGreenTest(unittest.TestCase):
    def setUp(self):
        self.root = tree(self, {"a.txt": "one\n", ".claude/keep": "x\n"})
        for args in (("init", "-q", "-b", "main"), ("config", "user.name", "t"), ("config", "user.email", "t@t"),
                     ("add", "-A"), ("commit", "-q", "-m", "start"), ("remote", "add", "origin", URL)):
            git(self.root, *args)
        self.home = self.root / ".claude"

    def test_ci_trust_green_on_the_exact_commit_is_trusted(self):
        """ci.green: every check of HEAD green and a clean clone: trusted, and GitHub was asked about HEAD."""
        seen = []
        self.assertTrue(ci_green(self.home, github_says([run("success")], seen=seen)))
        self.assertTrue(any(git(self.root, "rev-parse", "HEAD") in path for path in seen), seen)

    def test_ci_trust_a_run_that_is_not_green_is_not_trusted(self):
        """ci.not-green: running, red, cancelled, or no check at all is not trusted."""
        for runs in ([run(None, "in_progress")], [run("failure")], [run("cancelled")], [run("success"), run("failure")]):
            with self.subTest(runs=runs):
                self.assertFalse(ci_green(self.home, github_says(runs)))

    def test_ci_trust_a_github_that_cannot_be_read_is_not_trusted(self):
        """ci.unreadable: an error from GitHub (no network, 403) is not trusted and is no error."""
        self.assertFalse(ci_green(self.home, github_says(error="403 Forbidden")))

    def test_ci_trust_a_local_origin_is_not_asked_about(self):
        """ci.local-origin: an origin that is a folder is not a web address: not trusted, GitHub never asked."""
        git(self.root, "remote", "set-url", "origin", str(self.root))
        seen = []
        self.assertFalse(ci_green(self.home, github_says([run("success")], seen=seen)))
        self.assertEqual(seen, [])

    def test_ci_trust_a_clone_with_a_change_of_its_own_is_not_trusted(self):
        """ci.dirty: green CI vouches for the commit, not for a tracked file changed here."""
        (self.root / "a.txt").write_text("two\n", encoding="utf-8")
        self.assertFalse(ci_green(self.home, github_says([run("success")])))

    def test_ci_trust_a_given_sha_is_asked_about_whatever_the_clone_holds(self):
        """ci.sha: for a copy of origin's main the sha is what counts: the clone's own change does not matter."""
        (self.root / "a.txt").write_text("two\n", encoding="utf-8")
        seen = []
        self.assertTrue(ci_green(self.home, github_says([run("success")], seen=seen), sha="f" * 40))
        self.assertTrue(any("f" * 40 in path for path in seen), seen)
        self.assertFalse(ci_green(self.home, github_says([run("failure")]), sha="f" * 40))

    def test_ci_trust_a_folder_that_is_no_clone_is_not_trusted(self):
        """ci.no-clone: with no repository the answer is False, never an error."""
        lone = tree(self, {".claude/keep": "x\n"})
        self.assertFalse(ci_green(lone / ".claude", github_says([run("success")])))


class DoctorSkippedTest(unittest.TestCase):
    def publish(self, green, healthy):
        """publish_main with the release machinery stood in: the answer, and whether the doctor ran."""
        doctor = mock.Mock(return_value=healthy)
        with mock.patch.object(cli_live, "build", return_value="abc123"), \
                mock.patch.object(cli_live, "current", return_value="old"), \
                mock.patch.object(cli_live, "bad", return_value=set()), \
                mock.patch.object(cli_live, "release_dir", return_value="/nowhere"), \
                mock.patch.object(cli_live, "publish") as published, \
                mock.patch.object(cli_live, "ci_green", return_value=green), \
                mock.patch.object(cli_live, "healthy", doctor):
            code, text = cli_live.publish_main("/home")
        return code, text, doctor.called, published.called

    def test_ci_trust_green_ci_puts_main_in_force_without_the_doctor(self):
        """ci.skip: trusted CI: in force, the doctor never ran."""
        code, text, doctor_ran, published = self.publish(green=True, healthy=False)
        self.assertEqual(code, 0, text)
        self.assertFalse(doctor_ran)
        self.assertTrue(published)

    def test_ci_trust_a_copy_of_main_asks_about_main_s_sha(self):
        """ci.copy: built from a copy, CI is asked about origin's main sha, not about the clone."""
        with mock.patch.object(cli_live, "build", return_value="abc123"), \
                mock.patch.object(cli_live, "current", return_value="old"), \
                mock.patch.object(cli_live, "bad", return_value=set()), \
                mock.patch.object(cli_live, "release_dir", return_value="/nowhere"), \
                mock.patch.object(cli_live, "publish"), \
                mock.patch.object(cli_live, "healthy", return_value=False), \
                mock.patch.object(cli_live, "ci_green", return_value=True) as asked:
            code, text = cli_live.publish_main("/home", "/copy", "c" * 40)
        self.assertEqual(code, 0, text)
        asked.assert_called_once_with("/home", sha="c" * 40)

    def test_ci_trust_without_green_ci_the_doctor_decides(self):
        """ci.doctor: not trusted: the doctor ran; clean puts it in force, a problem refuses and keeps the old one."""
        code, _, doctor_ran, published = self.publish(green=False, healthy=True)
        self.assertEqual((code, doctor_ran, published), (0, True, True))
        code, text, doctor_ran, published = self.publish(green=False, healthy=False)
        self.assertEqual((code, doctor_ran, published), (1, True, False))
        self.assertIn("stays in force", text)


if __name__ == "__main__":
    unittest.main()
