"""wip: a child's question keeps its changed card files on its branch (plan 116, card wipsave). The unit tests split the
changed files by the card; the acceptance tests run a child's question on a real repository with a bare origin, and
a fresh session of the child on a clone of it. The helpers (the fake GitHub, the brief, the card) come from test_work."""
import unittest
from pathlib import Path

from harness.assemble.engine.ports import LedgerPort
from harness.utils.contracts import Event
from harness.utils.orchestra import brief, talk, wip, work
from harness.utils.plan import steps
from harness.utils.plan.verify import verify
from harness.tests import tree
from harness.tests.e2e import copy_tree, git_repo
from harness.tests.utils.test_work import ALLOW, CARD, PR, Talk, git
from harness.tests.utils.watching import bound


def recorder(judged):
    """A commit judge that allows every commit and keeps the files of each one in judged."""
    def judge(repo, files, message):
        judged.append(list(files))
        return ALLOW
    return judge


class WipTest(unittest.TestCase):
    """The card's files apart from every other changed file."""

    def setUp(self):
        self.repo = str(git_repo(self, {"a.py": "X = 1\n"}))

    def write(self, rel, text="x\n"):
        path = Path(self.repo) / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def test_card_paths_are_from_the_repository_root_through_the_unit_folder(self):
        self.assertEqual(wip.card_paths({"unit": {"path": "."}, "card": {"change": ["app/orders.py"]}}),
                         ["app/orders.py"])
        self.assertEqual(wip.card_paths({"unit": {"path": "services/api"}, "card": {"change": ["app/orders.py"]}}),
                         ["services/api/app/orders.py"])
        self.assertEqual(wip.card_paths({"card": {"change": []}}), [])

    def test_changed_lists_modified_and_untracked_files_once_and_no_ignored_ones(self):
        self.write("a.py", "X = 2\n")
        self.write("app/orders.py")
        self.write("new/deep/z.py")
        self.assertEqual(sorted(wip.changed(self.repo)), ["a.py", "app/orders.py", "new/deep/z.py"])

    def test_split_puts_the_card_files_apart_from_every_other_changed_file(self):
        self.write("app/orders.py")
        self.write("notes.txt")
        self.assertEqual(wip.split(self.repo, {"unit": {"path": "."}, "card": {"change": ["app/orders.py"]}}),
                         (["app/orders.py"], ["notes.txt"]))

    def test_split_takes_the_test_files_of_the_unit_with_the_card_and_not_another_units(self):
        role = {"unit": {"path": "services/api"}, "card": {"change": ["app/orders.py"]}}
        self.write("services/api/app/orders.py")
        self.write("services/api/tests/test_orders.py")  # a test file of the unit: committed with the card
        self.write("tests/test_other.py")  # a test file of another unit: outside
        self.write("services/api/notes.txt")  # neither the card's nor a test: outside
        self.assertEqual(wip.split(self.repo, role), (
            ["services/api/app/orders.py", "services/api/tests/test_orders.py"],
            ["services/api/notes.txt", "tests/test_other.py"]))

    def test_split_of_a_clean_tree_is_empty(self):
        self.assertEqual(wip.split(self.repo, {"card": {"change": ["app/orders.py"]}}), ([], []))

    def test_outside_text_names_each_file_or_is_empty(self):
        self.assertEqual(wip.outside_text([]), "")
        self.assertIn("Not committed, outside your card: a.py, b.py.", wip.outside_text(["a.py", "b.py"]))


class QuestionKeepsTheCardTest(unittest.TestCase):
    """AC1-AC4 of plan 116 card wipsave, on the card of test_work (api, app/orders.py)."""

    def setUp(self):
        self.port = LedgerPort(copy_tree(self))
        self.repo = git_repo(self, {"a.py": "X = 1\n"})
        self.origin = tree(self, {})
        git(self.origin, "init", "-q", "--bare")
        git(self.repo, "remote", "add", "origin", str(self.origin))
        bound(self.port, Event("UserPromptSubmit", "", {"prompt": brief.brief(7, "pd-x", CARD, "session_p1", rounds=3,
                                                                              pr=PR)}, "c1", str(self.repo)), {}, ALLOW)
        work.take(self.port, "c1", str(self.repo))

    def write(self, rel, text="def orders(): return []\n"):
        path = Path(self.repo) / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    def tip(self):
        return git(self.origin, "rev-parse", "orch/p7/api").strip()

    def files_of(self, repo, sha):
        return git(repo, "show", "--name-only", "--format=", sha).split()

    def test_ac1_a_question_commits_the_card_files_in_its_signal_commit(self):
        """AC1: a question commits the child's changed card files in its signal commit, with no verify, and pushes it."""
        self.write("app/orders.py")
        judged, github = [], Talk()
        work.ask(self.port, "c1", "Which status code?", recorder(judged), lambda *a: ALLOW, github)
        self.assertEqual(judged, [["app/orders.py"]])  # the rules judged exactly the card file
        self.assertEqual(self.files_of(self.origin, self.tip()), ["app/orders.py"])  # in the signal commit, pushed
        self.assertEqual(talk.read(github.posts[0])["sha"], self.tip())
        self.assertEqual(git(self.repo, "status", "--porcelain").strip(), "")  # nothing left behind

    def test_ac2_a_question_with_no_changed_file_still_makes_an_empty_signal_commit(self):
        """AC2: a question with no changed file still makes an empty signal commit, pushed."""
        before = git(self.repo, "rev-parse", "HEAD").strip()
        judged, github = [], Talk()
        work.ask(self.port, "c1", "Which status code?", recorder(judged), lambda *a: ALLOW, github)
        self.assertEqual(judged, [[]])
        self.assertEqual(self.files_of(self.origin, self.tip()), [])
        self.assertNotEqual(git(self.repo, "rev-parse", "HEAD").strip(), before)  # the empty commit was made
        self.assertEqual(talk.read(github.posts[0])["sha"], self.tip())

    def test_ac3_a_changed_file_outside_the_card_is_not_committed_and_the_comment_names_it(self):
        """AC3: a changed file outside the card is not committed, and the question's comment names it."""
        self.write("app/orders.py")
        self.write("notes.txt", "a draft\n")
        github = Talk()
        work.ask(self.port, "c1", "Which status code?", recorder([]), lambda *a: ALLOW, github)
        self.assertEqual(self.files_of(self.origin, self.tip()), ["app/orders.py"])  # notes.txt is not in the commit
        self.assertIn("Not committed, outside your card: notes.txt.", github.posts[0]["body"])
        self.assertIn("?? notes.txt", git(self.repo, "status", "--porcelain"))  # left in the work tree

    def test_a_question_commits_the_card_file_and_the_unit_test_file_and_names_only_the_third(self):
        """AC3 with a test: a changed card file, a new test file of the unit and a changed file outside both: the
        question commits the first two and its comment names the third."""
        self.write("app/orders.py")
        self.write("tests/test_orders_extra.py", "def test_extra():\n    assert True\n")
        self.write("notes.txt", "a draft\n")
        github = Talk()
        work.ask(self.port, "c1", "Which status code?", recorder([]), lambda *a: ALLOW, github)
        self.assertEqual(self.files_of(self.origin, self.tip()), ["app/orders.py", "tests/test_orders_extra.py"])
        self.assertIn("Not committed, outside your card: notes.txt.", github.posts[0]["body"])
        self.assertNotIn("test_orders_extra.py", github.posts[0]["body"].split("Not committed")[1])
        self.assertIn("?? notes.txt", git(self.repo, "status", "--porcelain"))

    def test_s2_wip_bytecode_out_a_question_leaves_bytecode_under_tests_out_and_names_it(self):
        """s2.wip.bytecode-out (plan 199): a question commits the card file and the unit's new test, but not the .pyc
        that running the test left under tests: its comment names it, and it stays in the work tree."""
        self.write("app/orders.py")
        self.write("tests/test_orders.py", "def test_orders():\n    assert True\n")
        self.write("tests/__pycache__/test_orders.cpython-313.pyc", "bytes\n")
        github = Talk()
        work.ask(self.port, "c1", "Which status code?", recorder([]), lambda *a: ALLOW, github)
        self.assertEqual(self.files_of(self.origin, self.tip()), ["app/orders.py", "tests/test_orders.py"])
        self.assertIn("Not committed, outside your card: tests/__pycache__/test_orders.cpython-313.pyc.",
                      github.posts[0]["body"])

    def test_ac4_a_new_session_takes_the_branch_with_those_files_and_its_first_step_done_commits_on_top(self):
        """AC4: a new session of that child takes its branch with those files, and its first step_done commits on top."""
        self.write("app/orders.py", "def orders(): return ['a']\n")
        work.ask(self.port, "c1", "Which status code?", recorder([]), lambda *a: ALLOW, Talk())
        tip = self.tip()
        fresh = tree(self, {})  # a new machine: a clone of origin and its own ledger
        git(fresh, "clone", "-q", str(self.origin), ".")
        port = LedgerPort(copy_tree(self))
        bound(port, Event("UserPromptSubmit", "", {"prompt": brief.brief(7, "pd-x", CARD, "session_p1", rounds=3,
                                                                         pr=PR)}, "c2", str(fresh)), {}, ALLOW)
        self.assertIn("you are on orch/p7/api (tracked)", work.take(port, "c2", str(fresh)))
        self.assertEqual(git(fresh, "rev-parse", "HEAD").strip(), tip)
        self.assertEqual((Path(fresh) / "app" / "orders.py").read_text(), "def orders(): return ['a']\n")
        (Path(fresh) / "app" / "orders.py").write_text("def orders(): return ['a', 'b']\n")
        (Path(fresh) / "tests").mkdir()
        (Path(fresh) / "tests" / "test_orders.py").write_text("def test_orders():\n    assert True\n")
        verify(port, ["{python}", "-c", "pass"], port.approved("c2")["plan_id"])
        steps.step_done(port, "c2", "Add the second status")
        self.assertEqual(git(fresh, "rev-parse", "HEAD^").strip(), tip)  # its commit is on top of the question's
        self.assertEqual(self.files_of(fresh, "HEAD"), ["app/orders.py", "tests/test_orders.py"])


if __name__ == "__main__":
    unittest.main()
