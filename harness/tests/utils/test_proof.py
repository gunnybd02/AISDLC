"""proof.outside: the files a child's own commits changed outside its card (AC1-AC4 of p120.cardscope), on a real repo;
and review.check names them and is not green. proof.changed: the files the reach of the check starts from, and the
check action's reach."""
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from harness.utils.git.run import GitError

from harness.tests.utils import test_review as tr
from harness.utils.orchestra import proof, review

CARD = {"change": ["src/a.py"], "tests": ["tests/test_a.py"]}


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True).stdout.strip()


class OutsideTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.repo = Path(self.dir.name)
        git(self.repo, "init", "-q", "-b", "main")
        git(self.repo, "config", "user.name", "t")
        git(self.repo, "config", "user.email", "t@t")
        self.put("src/a.py", "1")
        self.put("src/b.py", "1")
        self.put("docs/x.md", "1")
        self.commit("base")
        git(self.repo, "switch", "-q", "-c", "child")

    def put(self, rel, text):
        (self.repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (self.repo / rel).write_text(text)

    def commit(self, msg):
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", msg)

    def outside(self, card=CARD, unit="."):
        return proof.outside(str(self.repo), "main", "child", card, unit)

    def test_ac1_an_added_changed_or_deleted_file_outside_the_card_is_named(self):
        self.put("src/new.py", "x")
        self.put("src/b.py", "2")
        (self.repo / "docs/x.md").unlink()
        self.commit("work")
        self.assertEqual(self.outside(), ["docs/x.md", "src/b.py", "src/new.py"])

    def test_ac2_the_cards_files_and_any_test_file_never_count(self):
        self.put("src/a.py", "2")
        self.put("tests/test_a.py", "x")
        self.put("tests/test_ac.py", "x")
        self.put("tests/helper.py", "x")
        self.put("src/test_other.py", "x")
        self.commit("work")
        self.assertEqual(self.outside(), [])

    def test_ac3_only_the_branchs_own_commits_count_not_the_bases(self):
        self.put("src/a.py", "2")
        self.commit("work")
        git(self.repo, "switch", "-q", "main")
        self.put("docs/x.md", "base moved")
        self.put("src/b.py", "base moved")
        self.commit("base moves on")
        self.assertEqual(self.outside(), [])

    def test_a_unit_folder_cuts_paths_and_a_file_outside_it_keeps_its_root_path(self):
        self.put("src/a.py", "2")
        self.put("src/b.py", "2")
        self.put("README.md", "2")
        self.commit("work")
        self.assertEqual(proof.outside(str(self.repo), "main", "child", {"change": ["a.py"]}, "src"), ["README.md", "b.py"])

    def test_ac4_an_acceptance_test_path_of_a_card_covers_no_file(self):
        """p141.lockshape.ac4: proof counts only change and tests as a card's own files, never acTests: a file named
        only as acTests of a card is outside it, and named."""
        self.put("src/ac.py", "x")
        self.commit("work")
        self.assertEqual(self.outside({"change": ["src/a.py"], "acTests": ["src/ac.py"]}), ["src/ac.py"])

    def test_git_that_cannot_list_the_files_fails_closed(self):
        self.assertEqual(proof.outside(str(self.repo), "nope", "child", CARD), [proof.UNLISTED])

    def test_s1_a_folder_path_of_a_card_covers_every_file_under_it(self):
        """s1.check.folder (plan 141): a card path ending in / covers every file under that folder, as at the door; a
        near name or a file elsewhere is still outside, and a file path covers only itself."""
        for rel in ("src/pkg/a.py", "src/pkg/deep/b.py", "src/pkgx/c.py", "src/pkg.py", "src/a.py2"):
            self.put(rel, "x")
        self.put("src/b.py", "2")
        self.commit("work")
        self.assertEqual(self.outside({"change": ["src/pkg/", "src/a.py"]}),
                         ["src/a.py2", "src/b.py", "src/pkg.py", "src/pkgx/c.py"])
        self.assertEqual(proof.outside(str(self.repo), "main", "child", {"change": ["pkg/"]}, "src"),
                         ["a.py2", "b.py", "pkg.py", "pkgx/c.py"])

    def test_changed_names_the_branchs_own_added_and_changed_files(self):
        """s3.orchestra.check-impact: proof.changed names the files the branch's own commits added or changed, cut to
        the unit's folder; a deleted file, the base's changes and a git error name none."""
        self.put("src/a.py", "2")
        self.put("src/new.py", "x")
        (self.repo / "docs/x.md").unlink()
        self.commit("work")
        git(self.repo, "switch", "-q", "main")
        self.put("src/b.py", "base moved")
        self.commit("base moves on")
        self.assertEqual(proof.changed(str(self.repo), "main", "child"), ["src/a.py", "src/new.py"])
        self.assertEqual(proof.changed(str(self.repo), "main", "child", "src"), ["a.py", "new.py"])
        self.assertEqual(proof.changed(str(self.repo), "nope", "child"), [])

    def test_the_check_actions_reach_is_the_layers_on_the_checkouts_origin(self):
        """s3.orchestra.check-impact: the check action (and the autopilot) give review.check a reach that reads the
        map of the checkout's origin from the context folder (utils/context/layers.check_impact)."""
        from harness.mcp.actions import orchestra_parent as parent
        with mock.patch.object(parent.home, "origin_of", return_value="https://github.com/o/r") as origin, \
                mock.patch.object(parent.layers, "check_impact", return_value=(["t.py"], ["line"])) as impact:
            self.assertEqual(parent.reach_of("/ctx")("/co", ["a.py"]), (["t.py"], ["line"]))
        origin.assert_called_once_with("/co")
        impact.assert_called_once_with("/ctx", "https://github.com/o/r", "/co", ["a.py"])

    def test_s1_the_check_matches_a_cards_paths_as_the_door_does(self):
        """s1.check.folder (plan 141): proof.outside uses files.matches, the matcher of the child's door (grants)."""
        from harness.utils.plan import files
        self.assertIs(proof.matches, files.matches)


class CheckOutsideTest(tr.Scenario):
    def test_a_branch_inside_its_card_stays_green(self):
        self.hand_back()
        green = self.check()
        self.assertIn("Check of hello: Green", green)
        self.assertNotIn("outside its card", green)

    def test_a_git_error_listing_the_files_is_named_and_not_green(self):
        self.hand_back()
        with mock.patch.object(proof, "git", side_effect=GitError("boom")):
            out = self.check()
        self.assertIn("Not green", out)
        self.assertIn(f"outside its card: {proof.UNLISTED}", out)

    def test_a_stray_file_in_the_branch_is_named_and_red(self):
        self.hand_back()
        # push a branch whose work commit also adds a file outside the card, then hand back from that tip
        child = tr.tree(self, {})
        tr.git(child, "clone", "-q", str(self.origin), ".")
        tr.git(child, "config", "user.name", "c")
        tr.git(child, "config", "user.email", "c@c")
        tr.git(child, "switch", "-q", "-C", f"orch/p{self.plan}/hello", f"origin/orch/p{self.plan}/hello")
        (child / "stray.txt").write_text("x")
        tr.git(child, "add", "-A")
        tr.git(child, "commit", "-q", "-m", "stray")
        tr.git(child, "push", "-q", "-f", "origin", f"orch/p{self.plan}/hello")
        sha = tr.git(child, "rev-parse", "HEAD").strip()
        body = {"name": "hello", "parent": "s1", "at": int(tr.time.time() * 1000), "verify": "ok", "uncommitted": [],
                "refused": [], "behaviours": {f"p{self.plan}.hello.ac{n}": {
                    "what": f"AC{n}: x", "status": "active", "tests": ["orch-probe/test_hello.py"]} for n in (1, 2)}}
        self.said.clear()
        self.say("handback", sha, "Changed: hello", body)
        out = self.check()
        self.assertIn("Not green", out)
        self.assertIn("outside its card: stray.txt", out)


class LockedOutsideTest(tr.LockedScenario):
    def test_ac4_a_locked_card_is_judged_by_the_rule_too(self):
        self.hand_back()
        self.assertIn("Check of hello: Green", self.check())
        child = tr.tree(self, {})
        tr.git(child, "clone", "-q", str(self.origin), ".")
        tr.git(child, "config", "user.name", "c")
        tr.git(child, "config", "user.email", "c@c")
        tr.git(child, "switch", "-q", "-C", f"orch/p{self.plan}/hello", f"origin/orch/p{self.plan}/hello")
        (child / "stray.txt").write_text("x")
        tr.git(child, "add", "-A")
        tr.git(child, "commit", "-q", "-m", "stray")
        tr.git(child, "push", "-q", "-f", "origin", f"orch/p{self.plan}/hello")
        self.said.clear()
        self.say("handback", tr.git(child, "rev-parse", "HEAD").strip(), "x", {
            "name": "hello", "parent": "s1", "at": int(tr.time.time() * 1000), "verify": "ok", "uncommitted": [],
            "refused": [], "behaviours": {}})
        out = self.check()
        self.assertIn("Not green", out)
        self.assertIn("outside its card: stray.txt", out)


if __name__ == "__main__":
    unittest.main()
