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


class ForgetUnstartedTest(unittest.TestCase):
    def test_s2_orchestra_forget_unstarted_a_card_that_never_started_is_forgotten_and_close_goes_on(self):
        """s2.orchestra.forget-unstarted: forget on a card that never started marks it forgotten with its reason and
        stops nothing; close then passes the children (it waits for no copy of it), here on to the parent's files."""
        from harness.assemble.engine.ports import LedgerPort
        from harness.tests.e2e import copy_tree, git_repo
        from harness.utils.contracts import YES
        from harness.utils.orchestra import crew, land, review, synced
        from harness.utils.plan import desk
        from harness.utils.plan.approval import approvals
        port, repo = LedgerPort(copy_tree(self)), git_repo(self, {"a.txt": "r\n"})
        port.touch_session("s1")
        card = {"name": "later", "unit": "home", "goal": "Add a greeting module",
                "ac": ["hello('Ann') returns 'Hello, Ann'"], "change": ["hello.py"]}
        items = {**desk.normalize(desk.clean({"title": "Greet people", "what": ["w"], "files": ["notes.txt"],
                                              "children": [card]})), "root": str(repo)}
        _, _, q = port.present(items, sid="s1")
        approvals(port, "s1", {q: YES})
        with self.assertRaisesRegex(review.ReviewError, "neither merged nor forgotten: later"):
            land.close(port, "s1")
        text = review.forget(port, "s1", "later", "the plan ends before it starts")
        self.assertIn("never started, so nothing is stopped", text)
        entry = port.ticket("s1")["crew"]["later"]
        self.assertEqual((entry["state"], entry["forgotWhy"]), (crew.FORGOTTEN, "the plan ends before it starts"))
        self.assertEqual(synced.missing(port, port.ticket("s1")), [])
        self.assertIn("Every child is merged or forgotten", land.close(port, "s1"))


if __name__ == "__main__":
    unittest.main()
