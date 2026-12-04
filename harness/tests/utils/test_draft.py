"""Sessions part 5, the draft pull request (utils/orchestra/draft.py): spawn makes the child's branch from the base with
one empty start commit, opens one draft pull request into the base (a fake GitHub here, a real origin), and gives the
call that watches it. The plan is registered by its issues alone."""
import json
import unittest
from unittest import mock

from harness.mcp.actions.orchestra import Spawn, Tickets
from harness.utils.contracts import ActionContext
from harness.utils.forge import fill
from harness.utils.orchestra import draft, talk
from harness.utils.plan import home as homes
from harness.utils.plan import tickets as plan_tickets
from harness.tests import tree
from harness.tests.utils.test_review import LOCKED_UNITS, UNITS, LockedScenario, Scenario, git


class FakeGitHub:
    """GitHub REST as tickets and spawn call it: issues are numbered from 41, a pull request is #5."""

    def __init__(self):
        self.calls = []

    def __call__(self, method, path, fields=None):
        self.calls.append((method, path, dict(fields or {})))
        if path.endswith("/pulls"):
            return {"number": 5, "html_url": "https://github.com/o/r/pull/5", "node_id": "PR_kw5"}
        n = 40 + len([c for c in self.calls if c[1].endswith("/issues")])
        return {"number": n, "html_url": f"https://github.com/o/r/issues/{n}"}

    def pulls(self):
        """The children's drafts (the control pull request, from branch plan/p<N>, is not one)."""
        return [c for c in self.calls if c[1].endswith("/pulls") and c[2]["head"].startswith("orch/")]

    def controls(self):
        return [c for c in self.calls if c[1].endswith("/pulls") and c[2]["head"].startswith("plan/")]


class DraftScenario(LockedScenario):
    """A plan whose child has its issue and has not started yet."""

    def setUp(self):
        super().setUp()
        self.port.write(lambda con, rec: plan_tickets.save(con, {**self.port.ticket("s1"), "crew": {}, "drafts": {}}))
        self.github = FakeGitHub()
        Tickets().run(self.ctx_of(), {"into": str(tree(self, {}))})

    def ctx_of(self):
        return ActionContext({"plans": self.port, "session": lambda: "s1", "units": lambda: LOCKED_UNITS,
                              "github": self.github, "limits": lambda: {"children": 3, "rounds": 3}})

    def spawn(self):
        """Spawn's answer, its short call shown as the hook sends it: the whole call kept behind the fill tag."""
        text = Spawn().run(self.ctx_of(), {"name": "hello"})
        head = text[:text.index("\n{")]
        return head + "\n" + json.dumps(fill.call_in(self.port, text), ensure_ascii=False, indent=1)


FEATURE_MAP = """\
repo: https://github.com/o/r
modules:
  orch-probe:
    features:
      hello:
        does: greets a person by name
        why: the probe proves a child's work end to end
        ac: [hello with an empty name raises ValueError]
        code: [orch-probe/hello.py]
"""


class DraftTest(DraftScenario):
    def test_s2_orchestra_brief_features_spawn_gives_a_card_its_features_both_layers(self):
        """s2.orchestra.brief-features: the real spawn of a card that names features puts each one's meaning and
        code layer, and what to run before the handback, in the child's brief, from the context folder and the
        parent's clone; a card without features gets no such part."""
        bare = fill.call_in(self.port, Spawn().run(self.ctx_of(), {"name": "hello"}))["prompt"]
        self.assertNotIn("Your features", bare)
        ticket = self.port.ticket("s1")
        plan = {**ticket["plan"], "children": [{**c, "features": ["hello"]} for c in ticket["plan"]["children"]]}
        self.port.write(lambda con, rec: plan_tickets.save(con, {**ticket, "plan": plan, "crew": {}}))
        context = tree(self, {"repos.yaml": "probe:\n  url: https://github.com/o/r\n", "probe/semantic.yaml": FEATURE_MAP})
        named = {"probe": {**LOCKED_UNITS["probe"], "repo": "https://github.com/o/r"}}  # a unit named by its URL
        ctx = ActionContext({**self.ctx_of().ports, "units": lambda: named})
        with mock.patch.object(homes, "clone_of", return_value=str(self.repo)):  # the parent's clone of that URL
            text = Spawn().run(ctx, {"name": "hello", "path": str(context)})
        prompt = fill.call_in(self.port, text)["prompt"]
        for line in ("Your features: what each is for", "orch-probe.hello: greets a person by name",
                     "  why: the probe proves a child's work end to end", "  code: orch-probe/hello.py",
                     "  ac: hello with an empty name raises ValueError",
                     "  Tests a change reaches (0 of 0 test modules): none", "Before your handback: run('context', "
                     "'impact', {}) on your branch."):
            self.assertIn(line, prompt)

    def test_spawn_opens_one_draft_after_an_empty_start_commit_and_gives_the_watch_call(self):
        """p141.lockparent.ac4: AC4: the start commit is cut from the base and is always empty; then one draft into
        the base, kept. No plan branch. The brief holds no locks."""
        text = self.spawn()
        ref, into = f"orch/p{self.plan}/hello", "work"
        self.assertEqual(git(self.origin, "log", "--format=%s", f"{into}..{ref}").splitlines(), ["#41 hello: start"])
        self.assertEqual(git(self.origin, "show", "--name-only", "--format=", ref).split(), [])  # empty
        from harness.utils.orchestra.brief import CARD_CLOSE, CARD_OPEN
        prompt = json.loads(text[text.index("\n{") + 1:])["prompt"]
        block = json.loads(prompt[prompt.index(CARD_OPEN) + len(CARD_OPEN):prompt.index(CARD_CLOSE)])
        self.assertTrue("locks" not in block and "locked" not in prompt)  # p141.lockparent.ac2: AC2: no locks
        self.assertIn("Issue #41: https://github.com/o/r/issues/41", git(self.origin, "log", "-1", "--format=%B", ref))
        (method, path, fields), = self.github.pulls()
        self.assertEqual((method, path), ("POST", "repos/o/r/pulls"))
        self.assertEqual((fields["head"], fields["base"], fields["draft"]), (ref, into, True))
        self.assertTrue(fields["title"].startswith(f"[p{self.plan}] hello: Add a hello module"))
        self.assertTrue(text.startswith("Child hello of plan"))  # AC3: no watch call for the child's draft
        self.assertNotIn(draft.WATCH, text)
        self.assertEqual(json.loads(text[text.index("\n{") + 1:])["title"], f"Orchestra p{self.plan}: hello")
        self.assertEqual(self.port.ticket("s1")[draft.DRAFTS]["hello"],
                         {"repo": "o/r", "number": 5, "url": "https://github.com/o/r/pull/5", "node": "PR_kw5"})
        self.spawn()  # a second spawn reuses the draft: no new pull request, no new start commit
        self.assertEqual(len(self.github.pulls()), 1)
        self.assertEqual(len(git(self.origin, "log", "--format=%s", f"{into}..{ref}").splitlines()), 1)

    def test_a_child_with_no_issue_gets_a_draft_into_its_base(self):
        """s2.start.empty: no issue: the empty start is "<name>: start" and the draft goes into the base."""
        from harness.tests.utils.test_review import LOCKED_UNITS
        from harness.utils.orchestra.issues import ISSUES
        ticket = self.port.ticket("s1")
        self.port.write(lambda con, rec: plan_tickets.save(con, {**ticket, ISSUES: {}}))
        card = {"name": "hello", "goal": "Add a hello module", "change": ["hello.py"]}
        pr = draft.open_draft(self.port, "s1", card, LOCKED_UNITS["probe"], self.github)
        ref = f"orch/p{self.plan}/hello"
        self.assertEqual(git(self.origin, "log", "--format=%s", f"work..{ref}").splitlines(), ["hello: start"])
        self.assertEqual(git(self.origin, "show", "--name-only", "--format=", ref).split(), [])
        (_, _, fields), = self.github.pulls()
        self.assertEqual((fields["head"], fields["base"], fields["draft"]), (ref, "work", True))
        self.assertNotIn("issue", fields["body"])
        self.assertEqual(pr["number"], 5)

    def test_a_plan_is_registered_by_its_issues_alone(self):
        """p141.lockparent.ac4: AC4: draft.unwatched reads the issues alone, never ticket[lock]."""
        ticket = self.port.ticket("s1")
        self.assertIn("has no draft pull request yet", draft.unwatched(ticket, "hello"))  # an issue registers it
        self.assertEqual(draft.unwatched({**ticket, "lock": {"units": []}, draft.ISSUES: {}}, "hello"), "")

    def test_register_takes_on_origin_from_fetch(self):
        """p147.lockchild.ac5: fetch.py owns in_unit and on_origin; locked.py is gone."""
        from harness.utils.orchestra import fetch, register
        self.assertIs(register.on_origin, fetch.on_origin)

    def watch(self, response, number=5, repo="r"):
        """The hook's Act on the answer of the watch call in the parent's session."""
        from harness.assemble.engine.runner import Act
        from harness.utils.contracts import Event, Verdict
        event = Event("PostToolUse", draft.WATCH, {"owner": "o", "repo": repo, "pullNumber": number}, "s1", "/w", response)
        return Act(self.port).run(event, {}, Verdict("allow"))

    def started(self):
        from harness.mcp.actions.orchestra import Started
        return Started().run(self.ctx_of(), {"name": "hello", "sid": "session_child0001"})

    def test_ac3_started_neither_waits_for_nor_asks_for_a_watch_of_the_draft(self):
        """AC3: spawn's answer gives no watch call for the child's draft, started and autostart neither wait for nor
        ask for one"""
        text = self.spawn()
        self.assertNotIn(draft.WATCH, text)
        answer = self.started()  # the draft is not watched, and started takes the child all the same
        self.assertIn("runs in session session_child0001", answer)
        self.assertNotIn(draft.WATCH, answer)
        self.assertNotIn("watched", self.port.ticket("s1")[draft.DRAFTS]["hello"])

    def test_ac1_tickets_opens_the_control_branch_and_a_draft_pull_request(self):
        """AC1: tickets opens branch plan/p<N> from the base with one empty start commit and a draft PR into it, kept
        in the ticket"""
        ref = f"plan/p{self.plan}"
        self.assertEqual(len(git(self.origin, "log", "--format=%s", f"work..{ref}").splitlines()), 1)  # one commit
        self.assertEqual(git(self.origin, "show", "--name-only", "--format=", ref).split(), [])  # empty
        (method, path, fields), = self.github.controls()
        self.assertEqual((method, path), ("POST", "repos/o/r/pulls"))
        self.assertEqual((fields["head"], fields["base"], fields["draft"]), (ref, "work", True))
        held = self.port.ticket("s1")[draft.CONTROL]
        self.assertEqual((held["repo"], held["number"], held["branch"]), ("o/r", 5, ref))

    def test_ac2_tickets_answer_begins_with_the_watch_of_the_control_pr_and_opens_no_second(self):
        """AC2: tickets' answer begins with the subscribe_pr_activity call for that control PR, tickets again opens no
        second one"""
        watch = {"owner": "o", "repo": "r", "pullNumber": 5}
        again = Tickets().run(self.ctx_of(), {"into": str(tree(self, {}))})
        self.assertTrue(again.startswith("First watch the control pull request #5"))
        self.assertIn(f"mcp__claude-code-remote__subscribe_pr_activity {json.dumps(watch)}. Then ", again)
        self.assertEqual(len(self.github.controls()), 1)  # none again

    def test_the_brief_and_the_record_of_the_child_name_its_draft(self):
        """s1.child.pr: spawn opens the draft first; the brief says it, and the child's role keeps it."""
        from harness.utils.orchestra import child
        text = self.spawn()
        prompt = json.loads(text[text.index("\n{") + 1:])["prompt"]
        self.assertIn("Your draft pull request is #5 (https://github.com/o/r/pull/5)", prompt)
        self.assertEqual(child.parse(prompt)["record"]["pr"],
                         {"repo": "o/r", "number": 5, "url": "https://github.com/o/r/pull/5"})


class NoLockScenario(Scenario):
    """A plan whose card names no acTests (the parent wrote no test first), with its issue and ticket file."""

    def setUp(self):
        super().setUp()
        self.port.write(lambda con, rec: plan_tickets.save(con, {**self.port.ticket("s1"), "crew": {}, "drafts": {}}))
        self.github = FakeGitHub()
        self.ctx = ActionContext({"plans": self.port, "session": lambda: "s1", "units": lambda: UNITS,
                                  "github": self.github, "limits": lambda: {"children": 3, "rounds": 3}})
        Tickets().run(self.ctx, {"into": str(tree(self, {}))})

    def prompt(self):
        text = Spawn().run(self.ctx, {"name": "hello"})
        return fill.call_in(self.port, text)["prompt"]


class NoAcTestsTest(NoLockScenario):
    def test_spawn_after_tickets_gives_a_brief_naming_its_issue_and_ticket_file(self):
        """p96.accheck.ac1: no lock is kept, yet the child is registered by its issue and its ticket file."""
        self.assertNotIn("lock", {k for k, v in self.port.ticket("s1").items() if v})
        prompt = self.prompt()
        title = self.port.ticket("s1")["issues"]["files"]["hello"]["title"]
        self.assertIn("Your task on record: issue #41 (https://github.com/o/r/issues/41)", prompt)
        self.assertIn(f"your ticket file {title}", prompt)
        self.assertIn('"issue": {"number": 41', prompt)
        self.assertEqual(git(self.origin, "log", "--format=%s", f"work..orch/p{self.plan}/hello").splitlines(),
                         ["#41 hello: start"])

    def test_the_orders_and_the_brief_of_that_child_name_the_same_issue(self):
        """p96.accheck.ac2: the order line's issue number is the brief's."""
        from harness.mcp.actions.orchestra import Started
        from harness.utils.orchestra import child, orders
        prompt = self.prompt()
        self.port.write(lambda con, rec: plan_tickets.save(con, {**plan_tickets.latest(con, "s1"), "drafts": {
            "hello": {**self.port.ticket("s1")["drafts"]["hello"], "watched": 1}}}))
        Started().run(self.ctx, {"name": "hello", "sid": "session_child0001"})
        held = orders.target_of(self.port.ticket("s1"), "hello")
        record = child.parse(prompt)["record"]
        self.assertEqual(held["issue"], record["issue"]["number"])
        self.assertEqual(held["sha"], record["issue"]["sha"][:12])
        self.assertIn(f"issue #{held['issue']} {held['sha']}",
                      orders.text(held["key"], held["plan"], "hello", held["issue"], held["sha"], 1, "fix", "x"))

    def test_started_does_not_wait_for_a_watch_of_the_draft(self):
        """p104.controlpr.ac3: with an issue, started no longer holds to a watch of the child's draft."""
        from harness.mcp.actions.orchestra import Started
        self.prompt()
        self.assertIn("runs in session session_child0001",
                      Started().run(self.ctx, {"name": "hello", "sid": "session_child0001"}))


ONE = {"probe": {**UNITS["probe"], "verify": ["{python}", "{test}"]}}  # a command with {test}: one file per run
MAIN = "\n\nif __name__ == '__main__':\n    unittest.main()\n"
CODE = "def hello(name):\n    if not name:\n        raise ValueError('empty')\n    return f'Hello, {name}'\n"
WRONG = "def hello(name):\n    return f'Hello, {name}'\n"  # AC2 fails
T1 = ("import unittest\nfrom hello import hello\n\nclass T(unittest.TestCase):\n    def test_ac1(self):\n"
      "        self.assertEqual(hello('Ann'), 'Hello, Ann')\n" + MAIN)
T2 = ("import unittest\nfrom hello import hello\n\nclass T(unittest.TestCase):\n    def test_ac2(self):\n"
      "        self.assertRaises(ValueError, hello, '')\n" + MAIN)
OLD = "import unittest\n\nclass T(unittest.TestCase):\n    def test_old(self):\n        self.assertEqual(1, 1)\n" + MAIN


class NoAcTestsCheckTest(Scenario):
    """A card with no acTests: its check keeps what proved each AC, names older tests changed, names a red AC."""

    def setUp(self):
        super().setUp()
        (self.repo / "orch-probe").mkdir(exist_ok=True)
        (self.repo / "orch-probe" / "test_old.py").write_text(OLD, encoding="utf-8")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "an older test")
        git(self.repo, "push", "-q", "origin", "work")

    def split(self, code=CODE, old=None):
        """Hand back a branch with one test file per AC (and the older test as the child rewrote it)."""
        import time
        from harness.tests import tree
        child = tree(self, {})
        git(child, "clone", "-q", str(self.origin), ".")
        git(child, "config", "user.name", "c")
        git(child, "config", "user.email", "c@c")
        git(child, "switch", "-q", "-C", f"orch/p{self.plan}/hello", "origin/work")
        files = {"hello.py": code, "test_t1.py": T1, "test_t2.py": T2, **({"test_old.py": old} if old else {})}
        for path, text in files.items():
            (child / "orch-probe" / path).write_text(text, encoding="utf-8")
        git(child, "add", "-A")
        git(child, "commit", "-q", "-m", "work")
        git(child, "commit", "--allow-empty", "-q", "-m", "receipt")
        git(child, "push", "-q", "-f", "origin", f"orch/p{self.plan}/hello")
        seen = {f"p{self.plan}.hello.ac{n}": {"what": f"AC{n}: x", "status": "active",
                                              "tests": [f"orch-probe/test_t{n}.py"]} for n in (1, 2)}
        self.say("handback", git(child, "rev-parse", "HEAD").strip(), "Changed: hello", {
            "name": "hello", "parent": "s1", "at": int(time.time() * 1000), "verify": "ok", "uncommitted": [],
            "refused": [], "behaviours": seen})

    def check(self, units):
        from harness.utils.orchestra import review
        self.drafted()
        return review.check(self.port, "s1", "hello", units, [], self.gh)

    def test_check_keeps_the_text_and_hash_of_each_ac_test_in_the_parents_ledger(self):
        """p96.accheck.ac4: pl_notes of the parent hold each test's text and hash; the ticket maps each AC to them."""
        from harness.utils.ledger.writes import content_hash
        self.split()
        self.assertIn("Green", self.check(ONE))
        rows = {r["target"]: r for r in self.port.rows("SELECT target, key, text, sid FROM pl_notes "
                                                       "WHERE kind = 'proof.test'")}
        self.assertEqual(sorted(rows), ["orch-probe/test_t1.py", "orch-probe/test_t2.py"])
        self.assertEqual((rows["orch-probe/test_t1.py"]["text"], rows["orch-probe/test_t2.py"]["text"],
                          rows["orch-probe/test_t1.py"]["sid"]), (T1, T2, "s1"))
        (self.repo / "t.py").write_text(T1, encoding="utf-8")
        self.assertEqual(rows["orch-probe/test_t1.py"]["key"], content_hash(str(self.repo / "t.py")))
        kept = self.port.ticket("s1")["proof"]["hello"]
        self.assertEqual(kept, {"AC1": {"orch-probe/test_t1.py": rows["orch-probe/test_t1.py"]["key"]},
                                "AC2": {"orch-probe/test_t2.py": rows["orch-probe/test_t2.py"]["key"]}})

    def test_check_names_each_older_test_the_child_changed_and_runs_it_with_a_test_command(self):
        """p96.accheck.ac5: an edited older test is named; with {test} it runs too (red here), else the suite holds it."""
        self.split(old=OLD.replace("assertEqual(1, 1)", "assertEqual(1, 2)"))
        text = self.check(ONE)
        self.assertIn("older test files the child changed: orch-probe/test_old.py; they ran too", text)
        self.assertIn("Not green", text)
        self.assertIn("1 != 2", text)
        self.split()  # the child leaves the older test alone: nothing is named, and new test files are no older ones
        self.assertNotIn("older test files", self.check(ONE))
        self.split(old=OLD.replace("assertEqual(1, 1)", "assertEqual(2, 2)"))
        text = self.check(UNITS)
        self.assertIn("older test files the child changed: orch-probe/test_old.py; the unit's suite, which holds "
                      "them, ran", text)
        self.assertIn("Green", text)

    def test_check_is_red_when_an_ac_has_no_green_test_and_names_it(self):
        """p96.accheck.ac6: AC2's test fails, AC1's passes: red, and only AC2 is named (apart, and in a suite)."""
        for units in (ONE, UNITS):
            self.split(code=WRONG)
            text = self.check(units)
            self.assertIn("Not green", text)
            self.assertIn("AC2 has no green test: orch-probe/test_t2.py", text)
            self.assertNotIn("AC1 has no green test", text)
            self.assertFalse(self.port.ticket("s1")["crew"]["hello"]["lastCheck"]["green"])
        self.split()
        self.assertNotIn("has no green test", self.check(ONE))


class ReadyTest(LockedScenario):
    """accept makes the draft ready: GraphQL first, the cloud proxy's route when GraphQL is refused (live run 2)."""

    def refusing(self, *refused):
        calls = []

        def github(method, path, fields=None):
            calls.append((method, path))
            if any(path.startswith(r) for r in refused):
                raise draft.GitHubError(f"gh api {method} {path}: HTTP 403")
            return {}
        return github, calls

    def test_a_refused_graphql_call_falls_back_to_the_route(self):
        """s1.draft.ready-fallback: the draft is made ready through repos/o/r/pulls/5/ccr/ready_for_review."""
        github, calls = self.refusing("graphql")
        pr = draft.ready(self.port.ticket("s1"), "hello", github)
        self.assertEqual(pr, {"number": 5, "html_url": "https://github.com/o/r/pull/5"})
        self.assertEqual(calls, [("POST", "graphql"), ("POST", "repos/o/r/pulls/5/ccr/ready_for_review")])
        github, calls = self.refusing()
        draft.ready(self.port.ticket("s1"), "hello", github)
        self.assertEqual(calls, [("POST", "graphql")])  # GraphQL answers: no second call

    def test_both_refused_raise_and_accept_records_nothing(self):
        """s1.draft.ready-refused: the route's error comes up; accept refuses and the child is not accepted."""
        from harness.utils.orchestra import review
        github, calls = self.refusing("graphql", "repos/")
        with self.assertRaisesRegex(draft.GitHubError, "ccr/ready_for_review"):
            draft.ready(self.port.ticket("s1"), "hello", github)
        self.hand_back()
        self.assertIn("Green", self.check())
        with self.assertRaisesRegex(review.ReviewError, "was not merged"):
            review.accept(self.port, "s1", "hello", LOCKED_UNITS, github)
        entry = self.port.ticket("s1")["crew"]["hello"]
        self.assertNotEqual(entry["state"], "accepted")
        self.assertNotIn("pr", entry)


class SayTest(unittest.TestCase):
    """A child whose brief names its draft: question and handback reach the parent as comments the harness posts."""
    PR = {"repo": "o/r", "number": 5, "url": "https://github.com/o/r/pull/5"}
    REPORT = {"changed": ["app/orders.py lists orders"], "checked": ["tests pass"], "notChecked": [],
              "risks": ["paging is not done"], "testsChanged": []}

    def setUp(self):
        from harness.assemble.engine.ports import LedgerPort
        from harness.assemble.engine.runner import Act
        from harness.utils.contracts import Event, Verdict
        from harness.utils.orchestra import brief, work
        from harness.tests.e2e import copy_tree, git_repo
        from harness.tests.utils.test_work import CARD
        self.port, self.repo, origin = LedgerPort(copy_tree(self)), git_repo(self, {"a.py": "X = 1\n"}), tree(self, {})
        git(origin, "init", "-q", "--bare")
        git(self.repo, "remote", "add", "origin", str(origin))
        self.calls = []
        for sid, pr in (("c1", self.PR), ("c2", None)):
            prompt = brief.brief(7, "pd-x", CARD, "session_p1", rounds=3, pr=pr)
            Act(self.port).run(Event("UserPromptSubmit", "", {"prompt": prompt}, sid, str(self.repo)), {},
                               Verdict("allow"))
        from harness.tests.utils.watching import watch_event
        Act(self.port).run(watch_event("c1", self.repo), {}, Verdict("allow"))  # its draft is watched, then take
        work.take(self.port, "c1", str(self.repo))

    def github(self, method, path, fields=None):
        self.calls.append((method, path, dict(fields or {})))
        return {"id": 900 + len(self.calls), "html_url": f"https://github.com/o/r/pull/5#issuecomment-{len(self.calls)}"}

    def ctx(self, sid="c1"):
        allow = __import__("harness.utils.contracts", fromlist=["Verdict"]).Verdict("allow")
        return ActionContext({"plans": self.port, "session": lambda: sid, "commit_judge": lambda *a: allow,
                              "git_judge": lambda *a: allow, "store": lambda: "", "github": self.github})

    def test_question_and_handback_are_posted_on_the_draft_and_recorded(self):
        """s1.child.comment: each one comment with the harness marker; the child's ledger keeps its id and hash."""
        from harness.mcp.actions.orchestra import Handback, Question
        text = Question().run(self.ctx(), {"question": "Which status code for a closed account?"})
        self.assertIn("Question 1 is the comment https://github.com/o/r/pull/5#issuecomment-1 on your draft", text)
        Handback().run(self.ctx(), self.REPORT)
        (m1, p1, f1), (m2, p2, f2), (m3, p3, _) = self.calls  # the third: the handback makes its draft ready
        self.assertEqual((m1, p1, p2), ("POST", "repos/o/r/issues/5/comments", "repos/o/r/issues/5/comments"))
        self.assertEqual((m3, p3), ("POST", "repos/o/r/pulls/5/ccr/ready_for_review"))
        self.assertEqual(f1["body"].split("\n\n")[:2], ["**Question of api** (plan 7)",
                                                         "Which status code for a closed account?"])
        meta = talk.read({"body": f1["body"]})
        self.assertEqual((meta["kind"], meta["child"], meta["from"], meta["n"]), ("question", "api", "child", 1))
        self.assertIn("Changed: app/orders.py lists orders\n\nChecked: tests pass\n\nNot checked: none\n\n"
                      "Risks: paging is not done", f2["body"])
        rows = self.port.rows("SELECT key, target, text FROM pl_notes WHERE kind = 'talk.said' ORDER BY rowid")
        self.assertEqual([r["key"] for r in rows], ["question", "handback"])
        self.assertEqual(json.loads(rows[0]["text"])["id"], 901)
        self.assertEqual(len(self.calls), 3)


if __name__ == "__main__":
    unittest.main()
