"""orchestra part 2: a brief as a session's first prompt makes it a child (never a later prompt, never a brief whose
parts disagree); the card plan made from the card; a child never presents or closes a plan, nor asks for the maint
grant."""
import json
import unittest

from harness.assemble.engine.ports import LedgerPort
from harness.assemble.engine.runner import Act
from harness.mcp.actions.maint import Grant
from harness.mcp.actions.plan import PlanPresent
from harness.mcp.actions.steps import PlanClose
from harness.utils.contracts import ActionContext, ActionError, Event, Verdict
from harness.utils.orchestra import brief, chain, child, orders
from harness.tests.e2e import copy_tree
from harness.tests.utils.test_draft import DraftScenario
from harness.tests.utils.test_orders import check, order
from harness.tests.utils.watching import watch_event

CARD = {"name": "api", "unit": "home", "goal": "List the orders of a user",
        "ac": ["GET /orders returns the user's orders", "an unknown user gets 404"],
        "change": ["app/orders.py"], "tests": ["tests/test_orders.py"]}
BRIEF = brief.brief(7, "pd-x", CARD, "session_parent01", rounds=3)


class ChildTest(unittest.TestCase):
    def setUp(self):
        self.port = LedgerPort(copy_tree(self))

    def prompt(self, sid, text):
        return Act(self.port).run(Event("UserPromptSubmit", "", {"prompt": text}, sid, "/w"), {}, Verdict("allow"))

    def test_the_first_prompt_that_is_a_brief_makes_a_child(self):
        notes = self.prompt("c1", BRIEF)
        self.assertIn("child api of the delegated plan 7", " ".join(notes))
        role = child.role_of(self.port.ticket("c1"))
        self.assertEqual((role["name"], role["plan"], role["parent"], role["branch"], role["behaviours"]),
                         ("api", 7, "session_parent01", "orch/p7/api", ["p7.api.ac1", "p7.api.ac2"]))
        self.prompt("c1", BRIEF.replace('"api"', '"web"'))  # a later brief changes nothing
        self.assertEqual(child.role_of(self.port.ticket("c1"))["name"], "api")

    def test_ac1_a_brief_naming_the_control_pr_keeps_its_repo_and_number_as_record_control(self):
        control = {"repo": "o/ctl", "number": 9, "url": "https://github.com/o/ctl/pull/9"}
        role = child.parse(brief.brief(7, "pd-x", CARD, "session_parent01", rounds=3, control=control))
        self.assertEqual(role["record"]["control"], {"repo": "o/ctl", "number": 9})
        self.assertNotIn("control", child.parse(BRIEF)["record"])

    def test_a_later_prompt_or_a_brief_that_disagrees_makes_no_child(self):
        self.prompt("s2", "hello")
        self.prompt("s2", BRIEF)  # a message from another session comes later than the first prompt
        self.assertIsNone(child.role_of(self.port.ticket("s2")))
        self.assertIsNone(child.parse(BRIEF.replace('"orch/p7/api"', '"orch/p8/api"')))
        self.assertIsNone(child.parse(BRIEF.replace("of the delegated plan 7", "of the delegated plan 9")))
        self.assertIsNone(child.parse(BRIEF.split(brief.CARD_OPEN)[0]))

    def test_the_card_plan(self):
        items = child.card_plan(child.parse(BRIEF), "/repo")
        self.assertEqual((items["title"], items["files"], items["tests"], items["services"], items["branch"],
                          items["root"]), ("api: List the orders of a user", ["app/orders.py"],
                                           ["tests/test_orders.py"], ["agent-code"], "orch/p7/api", "/repo"))
        self.assertEqual([(b["id"], b["what"], b["test"]) for b in items["behaviors"]],
                         [("p7.api.ac1", "AC1: GET /orders returns the user's orders", "tests/test_orders.py"),
                          ("p7.api.ac2", "AC2: an unknown user gets 404", "tests/test_orders.py")])
        self.assertEqual(items["steps"][0]["commit"], "List the orders of a user")

    def test_the_card_plan_frees_every_test_file_of_the_unit_and_holds_no_locked_tests(self):
        """p96.freetests.ac1: p147.lockchild.ac1: AC1: a child's card plan frees every test file of its unit; it has no
        lockedTests, drifted is gone, and an old brief's acTests are read and ignored."""
        from harness.utils.plan import desk, files
        text = brief.brief(7, "pd-x", {**CARD, "acTests": ["tests/test_orders_ac.py"]}, "session_parent01", rounds=3)
        items = child.card_plan(child.parse(text), "/repo")
        self.assertIs(items["freeTests"], True)
        self.assertNotIn("lockedTests", items)
        self.assertFalse(hasattr(child, "drifted") or hasattr(child, "drift_text"))
        self.assertTrue(files.allows(items, "harness/tests/utils/test_old.py"))
        self.assertTrue(files.allows(items, "tests/test_orders_ac.py"))
        self.assertFalse(files.allows(items, "harness/utils/x.py"))
        self.assertNotIn("freeTests", desk.clean({"title": "x", "freeTests": True, "lockedTests": []}))  # a model cannot set it

    def test_a_child_never_presents_or_closes_a_plan_nor_asks_for_the_grant(self):
        self.prompt("c1", BRIEF)
        ctx = ActionContext({"plans": self.port, "session": lambda: "c1", "limits": lambda: {"children": 3, "rounds": 3}})
        with self.assertRaisesRegex(ActionError, "never presents a plan of its own"):
            PlanPresent().run(ctx, {"plan": {"title": "Other work", "what": ["w"], "files": ["x.py"]}})
        with self.assertRaisesRegex(ActionError, "never closes its plan"):
            PlanClose().run(ctx, {})
        with self.assertRaisesRegex(ActionError, "never asks to turn the guards off"):
            Grant().run(ctx, {"minutes": 5, "why": "w"})
        other = ActionContext({"plans": self.port, "session": lambda: "s9", "limits": lambda: {"children": 3, "rounds": 3}})
        self.assertIn("Turn guards off", Grant().run(other, {"minutes": 5, "why": "w"}))


class OrderKeyTest(DraftScenario):
    """Part 6: each child gets its own order key at spawn, in its card block with the parent's cloud id and rounds."""

    def test_spawn_puts_a_key_of_its_own_in_the_card_block_and_the_role_reads_it(self):
        """s2.brief.order-key"""
        out = self.spawn()
        prompt = json.loads(out[out.index("\n{") + 1:])["prompt"]
        held = orders.of_role(child.parse(prompt))
        seed = self.port.ticket("s1")[orders.KEYS]["hello"]  # the parent keeps the seed; the brief holds the anchor only
        self.assertEqual(held["anchor"], chain.link(seed, 0))
        self.assertEqual((held["rounds"], set(held)), (3, {"anchor", "from", "cloud", "rounds"}))
        self.assertNotIn(seed, prompt)
        text = brief.brief(7, "pd-x", CARD, "330e-harness", rounds=2, cloud="session_01abc", key="k" * 32)
        self.assertEqual(orders.of_role(child.parse(text)), {"key": "k" * 32, "cloud": "session_01abc", "rounds": 2})
        self.assertEqual(orders.of_role(child.parse(BRIEF)), {})  # a brief without a key: no orders

    def test_a_fresh_session_of_the_same_child_gets_the_same_key(self):
        """s2.brief.key-kept"""
        first = orders.key_for(self.port, "s1", "hello")
        self.assertEqual(orders.key_for(self.port, "s1", "hello"), first)
        self.assertNotEqual(orders.key_for(self.port, "s1", "web"), first)
        self.assertEqual(set(self.port.ticket("s1")[orders.KEYS]), {"hello", "web"})


class OrdersBriefTest(unittest.TestCase):
    def test_the_brief_names_signed_orders_and_the_wait(self):
        """s2.brief.orders: orders come signed in the notifications; after a question or the handback the child waits."""
        self.assertIn("each a signed message in your notifications", BRIEF)
        self.assertIn("an order that does not check out is ignored", BRIEF)
        self.assertIn("stop and wait: the orchestrator's answer comes as an order", BRIEF)
        self.assertIn("Then stop and wait for the orchestrator's order", BRIEF)
        self.assertNotIn("a fresh session goes on once the orchestrator has answered", BRIEF)
        self.assertNotIn("send_message", BRIEF)


class CloudIdTest(unittest.TestCase):
    """The brief names the parent's cloud session (live run 2: the child saw only the harness id)."""

    def test_a_cloud_parent_is_named_by_its_session_id_and_its_harness_id(self):
        """s3.brief.cloud-id: cse_<id> is session_<id>; the card block keeps the harness id for the receipt."""
        cloud = brief.cloud_id({brief.CLOUD: "cse_01EXL6xW2pvoe3ouq71pxrEU"})
        self.assertEqual(cloud, "session_01EXL6xW2pvoe3ouq71pxrEU")
        text = brief.brief(7, "pd-x", CARD, "330e9430-harness", rounds=3, cloud=cloud)
        self.assertIn("orchestrator session session_01EXL6xW2pvoe3ouq71pxrEU (harness id 330e9430-harness).", text)
        self.assertIn("(session session_01EXL6xW2pvoe3ouq71pxrEU (harness id 330e9430-harness))", text)
        self.assertEqual(child.parse(text)["parent"], "330e9430-harness")

    def test_without_the_cloud_the_brief_names_the_harness_id_only(self):
        """s3.brief.no-cloud: no variable, or a value that is no cloud id, changes nothing."""
        for env in ({}, {brief.CLOUD: ""}, {brief.CLOUD: "local-123"}):
            self.assertEqual(brief.cloud_id(env), "")
        self.assertEqual(brief.cloud_id({brief.CLOUD: "session_01abc"}), "session_01abc")
        self.assertEqual(brief.brief(7, "pd-x", CARD, "session_parent01", rounds=3, cloud=""), BRIEF)
        self.assertIn("orchestrator session session_parent01.", BRIEF)
        self.assertEqual(brief.brief(7, "pd-x", CARD, "session_parent01", rounds=3, cloud="session_parent01"), BRIEF)


class BriefTestsRuleTest(unittest.TestCase):
    """The brief's test-file rule: free test files without locked tests, locked ones kept, code outside the change refused."""
    NAMED = {**CARD, "name": "brieftests", "unit": "harness", "ac": ["the brief names the rule"],
             "change": ["harness/utils/orchestra/brief.py"], "tests": ["harness/tests/utils/test_child.py"]}

    def test_ac1_a_card_without_actests_lets_the_child_change_any_test_file_with_no_question(self):
        """p98.brieftests.ac1: a card with no acTests says the child may write and change any test file of its unit, no question."""
        text = brief.brief(98, "pd-x", self.NAMED, "session_parent01", rounds=3)
        self.assertIn("You may write and change any test file of your unit with no question.", text)
        self.assertNotIn("locked", text)

    def test_ac2_the_brief_names_what_a_test_file_is(self):
        """p98.brieftests.ac2: the brief names what a test file is: a tests, test or __tests__ folder, or test_*, *_test.*, *.test.*, *.spec.*."""
        for locked in ({}, {"acTests": ["harness/tests/utils/test_ac.py"]}):
            text = brief.brief(98, "pd-x", {**self.NAMED, **locked}, "session_parent01", rounds=3)
            self.assertIn("A test file is one in a tests, test or __tests__ folder, or named test_*, *_test.*, "
                          "*.test.* or *.spec.*.", text)

    def test_ac3_the_brief_says_a_code_file_outside_the_change_is_refused(self):
        """p98.brieftests.ac3: the brief says a code file outside the card's change is refused."""
        for locked in ({}, {"acTests": ["harness/tests/utils/test_ac.py"]}):
            text = brief.brief(98, "pd-x", {**self.NAMED, **locked}, "session_parent01", rounds=3)
            self.assertIn("A code file outside your card's change is refused: the harness refuses that edit.", text)

    def test_ac4_a_card_with_actests_gets_the_same_one_wording(self):
        """p141.lockparent.ac2: the brief of an old card with acTests says no locked test and no locks."""
        text = brief.brief(98, "pd-x", {**self.NAMED, "acTests": ["harness/tests/utils/test_ac.py"]},
                           "session_parent01", rounds=3)
        self.assertNotIn("locked", text)
        self.assertIn("You may write and change any test file of your unit with no question.", text)


class ExpectedAfterTest(unittest.TestCase):
    """No catch-up: the parent never writes on a child's branch after the start, so step_done follows only the
    child's own empty signal commits (child.expected_after)."""

    def test_only_the_childs_own_signal_commits_move_what_step_done_expects(self):
        """s5.catchup.gone: a question then a handback, each on its parent, are followed in time order; a commit
        nobody of these made is no move; no catch-up module is left."""
        import importlib.util
        import subprocess
        from harness.tests.e2e import git_repo
        repo = git_repo(self, {"a.py": "X = 1\n"})

        def run(*args):
            return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True,
                                  text=True).stdout.strip()
        base = run("rev-parse", "HEAD")
        run("commit", "-q", "--allow-empty", "-m", "Question 1 of api")
        asked = run("rev-parse", "HEAD")
        run("commit", "-q", "--allow-empty", "-m", "Handback of api")
        handed = run("rev-parse", "HEAD")
        ticket = {"asks": [{"n": 1, "sha": asked, "at": 1}], "handback": {"sha": handed, "at": 2}}
        self.assertEqual(child.expected_after(str(repo), ticket, base), handed)
        self.assertEqual(child.expected_after(str(repo), {"handback": {"sha": handed, "at": 2}}, base), base)
        self.assertEqual(child.expected_after(str(repo), {}, base), base)
        self.assertEqual(child.expected_after(str(repo), {"asks": [{"sha": "f" * 40, "at": 1}]}, base), base)
        self.assertIsNone(importlib.util.find_spec("harness.utils.orchestra.catchup"))


class WatchTest(unittest.TestCase):
    """p106.childwake: a child watches its own draft before take registers it or opens a plan."""

    def setUp(self):
        from harness.tests import tree
        from harness.tests.e2e import git_repo
        from harness.tests.utils.test_work import git
        self.port, self.repo = LedgerPort(copy_tree(self)), git_repo(self, {"a.py": "X = 1\n"})
        origin = tree(self, {})
        git(origin, "init", "-q", "--bare")
        git(self.repo, "remote", "add", "origin", str(origin))

    def start(self, **kw):
        text = brief.brief(7, "pd-x", CARD, "session_parent01", rounds=3, **kw)
        Act(self.port).run(Event("UserPromptSubmit", "", {"prompt": text}, "c1", str(self.repo)), {}, Verdict("allow"))

    def take(self):
        from harness.utils.orchestra import work
        return work.take(self.port, "c1", str(self.repo))

    def watch(self, response="Subscribed to activity on o/r#5."):
        return Act(self.port).run(watch_event("c1", self.repo, response), {}, Verdict("allow"))

    def test_ac2_a_question_and_a_handback_each_post_one_review_on_the_control_pr_of_the_brief(self):
        """No mocked parse: the brief is parsed by the real hook, its control PR comes from the brief text."""
        from harness.utils.orchestra import work
        from harness.tests.utils.test_work import REPORT, Talk
        reviews, allow = [], lambda *a: Verdict("allow")

        class Github(Talk):
            def __call__(self, method, path, fields=None):
                if path == "repos/o/ctl/pulls/9/reviews":
                    reviews.append((method, fields))
                    return {"html_url": "https://github.com/o/ctl/pull/9#review-1"}
                return super().__call__(method, path, fields)
        self.start(pr={"repo": "o/r", "number": 5, "url": "u"}, control={"repo": "o/ctl", "number": 9})
        self.watch()
        self.take()
        github = Github()
        text = work.ask(self.port, "c1", "Which code?", allow, allow, github)
        self.assertEqual([(m, f["event"], f["body"].split(" at ")[0]) for m, f in reviews],
                         [("POST", "COMMENT", "question of api")])
        self.assertIn("The control review https://github.com/o/ctl/pull/9#review-1 is posted.", text)
        work.handback(self.port, "c1", REPORT, allow, allow, github)
        self.assertEqual([f["body"].split(" at ")[0] for _, f in reviews], ["question of api", "handback of api"])

    def test_ac3_take_before_the_watch_answers_with_the_watch_call_and_opens_no_plan(self):
        self.start(pr={"repo": "o/r", "number": 5, "url": "u"})
        text = self.take()
        self.assertIn('mcp__claude-code-remote__subscribe_pr_activity {"owner": "o", "repo": "r", "pullNumber": 5}', text)
        self.assertIsNone(self.port.approved("c1"))

    def test_ac4_the_hook_records_the_watch_and_take_then_opens_the_plan(self):
        self.start(pr={"repo": "o/r", "number": 5, "url": "u"})
        self.assertIn("recorded your watch", " ".join(self.watch()))
        self.assertIn("approved by the grant of plan 7", self.take())
        self.assertIsNotNone(self.port.approved("c1"))

    def test_ac5_an_answer_that_another_session_watches_records_nothing_and_take_holds(self):
        self.start(pr={"repo": "o/r", "number": 5, "url": "u"})
        notes = self.watch("Already watched: another Claude session is watching this pull request.")
        self.assertIn("another session or agent", " ".join(notes))
        self.assertNotIn("watched", self.port.ticket("c1")["child"]["record"])
        self.assertIn("subscribe_pr_activity", self.take())
        self.assertIsNone(self.port.approved("c1"))

    def test_ac6_a_child_whose_brief_names_no_draft_is_not_held(self):
        self.start()
        self.assertIn("approved by the grant of plan 7", self.take())


if __name__ == "__main__":
    unittest.main()


class OrderWordsTest(unittest.TestCase):
    def test_words_travel_encoded_in_the_signed_line(self):
        """p119.orderfix.ac1: the words ride encoded in the line; the child decodes them before the mac check."""
        body = "AC2 still fails: hello('') returns 'Hello, '."
        text = order(body=body)
        self.assertIn(f" | words {orders.wrap(body)}", text.split("\n")[0])
        self.assertNotIn("AC2 still", text)
        (o,), (why,) = check(text)
        self.assertEqual((why, o["body"]), ("", body))

    def test_angle_brackets_braces_quotes_and_ampersands_check_out(self):
        """p119.orderfix.ac2: an order whose words hold <, >, {, }, quotes and & checks out at the child."""
        body = "Use <b>{\"a\": 1}</b> & 'x' &amp; &lt;y&gt; \"z\"\nsecond line"
        for said in (order(body=body), order(body=body).replace("&", "&amp;"), "  " + order(body=body)):
            (o,), (why,) = check(said)
            self.assertEqual((why, o["body"]), ("", body))

    def test_a_round_above_the_last_is_taken_even_when_rounds_were_skipped(self):
        """p119.orderfix.ac3: round 5 after 2 is taken, so is round 3 after a refused one."""
        self.assertEqual(check(order(n=5), last=2)[1], [""])
        self.assertEqual(check(order(n=3, kind="stop", body=""), last=1)[1], [""])

    def test_an_old_or_repeated_round_and_a_wrong_mac_are_refused(self):
        """p119.orderfix.ac4: round at or below the last, and a wrong mac, are refused."""
        self.assertIn("old or repeated", check(order(n=2), last=2)[1][0])
        self.assertIn("old or repeated", check(order(n=1), last=3)[1][0])
        self.assertIn("mac is wrong", check(order(n=5), last=2, key="f" * 32)[1][0])
        self.assertIn("mac is wrong", check(order(n=5).replace("round 5", "round 6"), last=2)[1][0])


class LockedWayGoneTest(unittest.TestCase):
    """p147.lockchild: the child's side of the locked-test way is gone (docs/locked-tests-removal.md)."""
    ROOT = __import__("pathlib").Path(__file__).resolve().parents[2]
    CHANGED = ("utils/orchestra/child.py", "utils/orchestra/work.py", "utils/plan/grants.py", "utils/plan/files.py",
               "utils/orchestra/register.py", "utils/orchestra/cardsync.py", "utils/shapes.py")

    def test_take_and_push_run_no_drift_check_and_the_doors_refuse_no_locked_test(self):
        """p147.lockchild.ac2: AC2: work.py names no drift check; grants.py names no locked test."""
        work = (self.ROOT / "utils/orchestra/work.py").read_text(encoding="utf-8")
        grants = (self.ROOT / "utils/plan/grants.py").read_text(encoding="utf-8")
        self.assertNotIn("drift", work)
        self.assertNotIn("acTests", grants)
        self.assertNotIn("locked", grants)

    def test_locked_py_and_its_test_are_deleted_and_nothing_imports_it(self):
        """p147.lockchild.ac5: AC5: locked.py and test_locked.py are gone; no harness file imports it."""
        self.assertFalse((self.ROOT / "utils/orchestra/locked.py").exists())
        self.assertFalse((self.ROOT / "tests/utils/test_locked.py").exists())
        for path in self.ROOT.rglob("*.py"):
            text = path.read_text(encoding="utf-8")
            if path != __import__("pathlib").Path(__file__).resolve():
                self.assertNotIn("orchestra.locked", text, str(path))
                self.assertNotIn("orchestra import locked", text, str(path))

    def test_shapes_and_grants_name_no_locked_py_and_every_changed_file_is_short(self):
        """p147.lockchild.ac6: AC6: shapes.py and grants.py do not name locked.py; each changed file has at most 400 lines."""
        for rel in ("utils/shapes.py", "utils/plan/grants.py"):
            self.assertNotIn("locked.py", (self.ROOT / rel).read_text(encoding="utf-8"))
        for rel in self.CHANGED:
            self.assertLessEqual(len((self.ROOT / rel).read_text(encoding="utf-8").splitlines()), 400, rel)
