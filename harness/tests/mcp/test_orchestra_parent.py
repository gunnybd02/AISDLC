"""accept syncs the repository's map at the merge commit (harness/mcp/actions/orchestra_parent.py)."""
import subprocess
import unittest
from types import SimpleNamespace
from unittest import mock

from harness.mcp.actions import orchestra_parent as op
from harness.tests import tree
from harness.utils.context import semantic, sync

URL = "https://github.com/acme/shop"
MAP = """\
repo: https://github.com/acme/shop
modules:
  src:
    path: src/
    does: the shop
    features:
      cart:
        does: Holds items.
        why: ""
        ac: []
        code: [src/cart.py]
        tests: [tests/test_cart.py]
"""
CODE = {"src/cart.py": '"""Holds items."""\nX = 1\n', "tests/test_cart.py": "from src import cart\n"}
CARD = {"name": "mergesync", "goal": "sync the map", "ac": ["a cart keeps its items"], "unit": "home",
        "tests": ["tests/test_cart.py"]}
HOME = {"home": {"repo": URL, "base": "main"}}
GIVEN = [{"id": "p7.mergesync.ac1", "what": "a cart keeps its items", "why": "sync the map [from p7.mergesync]",
          "tests": ["tests/test_cart.py"]}]


def git(folder, *words):
    return subprocess.run(["git", "-C", str(folder), "-c", "user.name=t", "-c", "user.email=t@example.com", *words],
                          check=True, capture_output=True, text=True).stdout


class MergeSyncTest(unittest.TestCase):
    def setUp(self):
        self.context = tree(self, {"repos.yaml": f"shop:\n  url: {URL}\n", "shop/semantic.yaml": "# draft\n" + MAP})
        self.clone = tree(self, CODE)
        git(self.clone, "init", "-q", "-b", "main")
        git(self.clone, "remote", "add", "origin", str(self.clone))
        git(self.clone, "add", "-A")
        git(self.clone, "commit", "-q", "-m", "base")
        sync.sync(self.rmap(), str(self.clone), URL, "tester")
        (self.clone / "src/cart.py").write_text('"""Holds items."""\nX = 2\n')
        git(self.clone, "add", "-A")
        git(self.clone, "commit", "-q", "-m", "merge")
        self.sha = git(self.clone, "rev-parse", "HEAD").strip()

    def rmap(self):
        return semantic.repo_map(str(self.context), URL)

    def after(self, **more):
        args = dict(path=str(self.context), url=URL, clone=str(self.clone), sha=self.sha, by="p7.mergesync",
                    given=GIVEN)
        return sync.after_merge(**{**args, **more})

    def test_p246_mergesync_ac1_the_childs_ac_is_drafted_into_the_feature_it_touched(self):
        """AC1: accept with a map drafts the child's ACs [from p<plan>.<name>.ac<n>] into the features it touched."""
        self.after()
        self.assertIn("a cart keeps its items [from p7.mergesync.ac1]",
                      semantic.feature(self.rmap(), "src.cart")["ac"])

    def test_p246_mergesync_ac2_an_empty_why_gets_the_childs_goal(self):
        """AC2: an empty why of a touched feature gets the child's goal [from p<plan>.<name>]."""
        self.after()
        self.assertEqual("sync the map [from p7.mergesync]", semantic.feature(self.rmap(), "src.cart")["why"])

    def test_p246_mergesync_ac3_the_checkpoint_row_is_the_merge_commit_by_the_plan_and_child(self):
        """AC3: checkpoints.csv gets a row whose commit is the merge commit and whose by names the plan and child."""
        self.after()
        text = (self.context / "checkpoints.csv").read_text()
        last = text.strip().splitlines()[-1]
        self.assertIn(self.sha, last)
        self.assertIn("p7.mergesync", last)

    def test_p246_mergesync_ac4_no_map_answers_as_before_and_an_error_is_one_line(self):
        """AC4: with no context folder or map accept answers as before; a sync error is one line, never undoing it."""
        self.assertEqual("", self.after(path=str(self.context / "none")))
        empty = tree(self, {"repos.yaml": ""})
        self.assertEqual("", self.after(path=str(empty)))
        line = self.after(sha="0" * 40)
        self.assertTrue(line.startswith("Map sync failed after the merge"))
        self.assertNotIn("\n", line)
        card = dict(CARD)
        ctx = SimpleNamespace(ports={"plans": object(), "github": object(), "units": lambda: {}, "session": lambda: "s"})
        ticket = {"rootId": 7}
        entry = {"merged": {"sha": "0" * 40}}
        with mock.patch.object(op, "units", return_value=HOME), mock.patch.object(op.land, "accept", return_value="done."), \
                mock.patch.object(op.review, "child_of", return_value=(ticket, card, entry)), \
                mock.patch.object(op.home, "clone_of", return_value=str(self.clone)):
            said = op.accept_and_sync(ctx, "s", "mergesync", str(self.context))
        self.assertTrue(said.startswith("done.\nMap sync failed after the merge"))
        with mock.patch.object(op, "units", return_value=HOME), mock.patch.object(op.land, "accept", return_value="done."), \
                mock.patch.object(op.review, "child_of", return_value=(ticket, card, {"merged": {"sha": self.sha}})), \
                mock.patch.object(op.home, "clone_of", return_value=str(self.clone)):
            self.assertEqual("done.", op.accept_and_sync(ctx, "s", "mergesync", str(self.context / "none")))

    def test_p246_mergesync_ac5_the_autopilots_accept_syncs_from_the_setting(self):
        """AC5: the shell autopilot's accept syncs the same way, from HARNESS_CONTEXT (the empty path)."""
        ctx = SimpleNamespace(ports={"plans": object(), "github": object(), "units": lambda: {}, "session": lambda: "s",
                                     "limits": lambda: {}, "verify_command": lambda: ["x"]})
        with mock.patch.object(op, "run_limits", return_value={"rounds": 3}), mock.patch.object(op, "in_force"), \
                mock.patch.object(op, "session_of", return_value="s"), mock.patch.object(op, "units", return_value={}), \
                mock.patch.object(op.review, "check", return_value="green"), \
                mock.patch.object(op.autopilot, "green", return_value=True), mock.patch.object(op, "gate_of", return_value=False), \
                mock.patch.object(op, "card_of"), \
                mock.patch.object(op, "accept_and_sync", return_value="merged.") as accepted:
            out = op.Doorbell.drive(ctx, "s", "mergesync", op.autopilot.CHECK, "")
        accepted.assert_called_once_with(ctx, "s", "mergesync", "")
        self.assertIn("merged.", out)


MAP2 = """\
repo: https://github.com/acme/shop
modules:
  src:
    path: src/
    does: the shop
    features:
      cart:
        does: Holds items.
        why: ""
        ac: []
        code: [src/cart.py]
        tests: [tests/test_cart.py]
      other:
        does: Other.
        why: ""
        ac: []
        code: [src/other.py]
        tests: [tests/test_other.py]
"""
CODE2 = {"src/cart.py": '"""Holds items."""\nX = 1\n', "src/other.py": '"""Other."""\nY = 1\n',
         "tests/test_cart.py": "from src import cart\n", "tests/test_other.py": "from src import other\n",
         "tests/test_both.py": "from src import cart\nfrom src import other\n"}


class OwnChangesTest(unittest.TestCase):
    """The ACs go only to files the child itself changed, and the row names the merge's base."""

    def setUp(self):
        self.context = tree(self, {"repos.yaml": f"shop:\n  url: {URL}\n", "shop/semantic.yaml": "# draft\n" + MAP2})
        self.clone = tree(self, CODE2)
        git(self.clone, "init", "-q", "-b", "main")
        git(self.clone, "remote", "add", "origin", str(self.clone))
        git(self.clone, "add", "-A")
        git(self.clone, "commit", "-q", "-m", "base")
        sync.sync(semantic.repo_map(str(self.context), URL), str(self.clone), URL, "tester")
        git(self.clone, "checkout", "-q", "-b", "work")
        (self.clone / "src/other.py").write_text('"""Other."""\nY = 2\n')  # another child's merge, no checkpoint
        git(self.clone, "commit", "-q", "-am", "earlier child")
        (self.clone / "src/cart.py").write_text('"""Holds items."""\nX = 2\n')
        git(self.clone, "commit", "-q", "-am", "this child")
        self.sha = git(self.clone, "rev-parse", "HEAD").strip()

    def after(self, given):
        return sync.after_merge(str(self.context), URL, str(self.clone), self.sha, "p7.x", given, "main")

    def ac_of(self, name):
        return semantic.feature(semantic.repo_map(str(self.context), URL), name)["ac"]

    def test_p249_acexact_ac1_each_ac_goes_to_features_its_own_tests_import_and_the_child_changed(self):
        """AC1: an AC is drafted only into features whose files the child changed and its tests import."""
        self.after([{"id": "p7.x.ac1", "what": "cart", "why": "", "tests": ["tests/test_cart.py"]}])
        self.assertEqual(["cart [from p7.x.ac1]"], self.ac_of("src.cart"))

    def test_p249_acexact_ac2_an_ac_reaching_no_changed_file_is_drafted_nowhere_and_named(self):
        """AC2: an AC whose tests import none of the child's changed files is drafted nowhere and named."""
        line = self.after([{"id": "p7.x.ac2", "what": "o", "why": "", "tests": ["tests/test_other.py"]}])
        self.assertEqual([], self.ac_of("src.cart"))
        self.assertEqual([], self.ac_of("src.other"))
        self.assertIn("p7.x.ac2", line)
        self.assertIn("Drafted nowhere", line)

    def test_p249_acexact_ac3_files_another_child_merged_earlier_never_get_this_childs_acs(self):
        """AC3: a file merged by another child before this one gets none of this child's ACs, with no checkpoint."""
        self.after([{"id": "p7.x.ac3", "what": "both", "why": "", "tests": ["tests/test_both.py"]}])
        self.assertEqual(["both [from p7.x.ac3]"], self.ac_of("src.cart"))
        self.assertEqual([], self.ac_of("src.other"))

    def test_p249_acexact_ac4_the_checkpoint_row_names_the_merges_base_branch(self):
        """AC4: the checkpoint row of an accept names the merge's base branch, not the clone's branch."""
        self.after([])
        row = (self.context / "checkpoints.csv").read_text().strip().splitlines()[-1]
        self.assertTrue(row.split(",")[1] == "main", row)
        self.assertNotIn(",work,", row)


if __name__ == "__main__":
    unittest.main()
