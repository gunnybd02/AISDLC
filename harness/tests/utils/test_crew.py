"""orchestra, part 1: the card rules (docs/05-orchestra.md 5.1), the delegated opening (section 6), the brief (10) and
the parent's spawn, started and status, through the real ledger port and the real actions."""
import json
import subprocess
import time
import unittest
from unittest import mock

from harness.assemble.engine.ports import LedgerPort
from harness.mcp.actions.orchestra import Spawn, Started, Status, source_url
from harness.mcp.actions.plan import PlanPresent
from harness.utils.contracts import YES, ActionContext, ActionError, Event
from harness.utils.forge import fill, merges, sessions
from harness.utils.orchestra import autopilot, brief, card, crew, doorbell, draft
from harness.utils.plan import desk, tickets
from harness.utils.plan.approval import approvals
from harness.tests.e2e import copy_tree, git_repo
from harness.tests.utils import test_doorbell as bell  # its fixtures (a module name: its tests are not run twice)

TOOL = "mcp__claude-code-remote__create_session"
GOOD = {"name": "api", "unit": "home", "goal": "List the orders of a user",
        "ac": ["GET /orders returns the user's orders", "an unknown user gets 404"],
        "change": ["app/orders.py"], "tests": ["tests/test_orders.py"]}
PLAN = {"title": "Split the work", "what": ["w"], "files": ["notes.md"]}


def children(n):
    """n good cards named c1..cn."""
    return [{**GOOD, "name": f"c{i}"} for i in range(1, n + 1)]


class CardTest(unittest.TestCase):
    def test_a_criterion_of_filler_words_names_no_case(self):
        faults = card.card_problems([{**GOOD, "ac": ["It works as expected"]}])
        self.assertEqual(len(faults), 1)
        self.assertIn(card.NO_CASE, faults[0])

    def test_every_fault_is_named_at_once(self):
        bad = [{**GOOD, "goal": "x" * 201, "unit": "nowhere"}, {**GOOD, "session": "Main"},
               {**GOOD, "name": "b", "session": "main", "actions": ["merge"]}, {"name": "Bad Name"}]
        text = " | ".join(card.card_problems(bad))
        for part in ("goal is one sentence", "unit 'nowhere'", "two children have this name",
                     "named by another card", "only action a child may take is push", "each child has a name"):
            self.assertIn(part, text)

    def test_several_children_may_share_a_unit_in_the_cloud(self):
        self.assertEqual(card.card_problems(children(3)), [])

    def test_a_card_is_cleaned(self):
        got = card.clean_card({**GOOD, "goal": "a | b", "ac": ["one thing; other | third"],
                               "read": ["x.py", "x.py", "y.py"]})
        self.assertEqual((got["goal"], got["ac"], got["read"]), ("a / b", ["one thing, other, third"], ["x.py", "y.py"]))

    def test_the_grant_and_the_card_files(self):
        items = {**PLAN, "children": [GOOD, {**GOOD, "name": "web", "change": ["web/a.js"], "actions": ["push"]}]}
        g = card.grant(items)
        self.assertEqual((g["units"], g["count"], g["actions"]), ([], 2, {"api": [], "web": ["push"]}))
        wide = card.with_card_files(items)
        self.assertEqual(wide["files"], ["notes.md", "app/orders.py", "web/a.js"])
        self.assertEqual(wide["tests"], ["tests/test_orders.py"])
        self.assertIs(card.with_card_files(PLAN), PLAN)

    def test_ac1_the_card_type_has_no_acTests_and_an_old_card_is_only_read(self):
        """p141.lockshape.ac1: Card has no acTests field; a card dict that still holds one is only read, never required."""
        self.assertNotIn("acTests", card.Card.__annotations__)
        self.assertEqual(len(card.card_problems([{**GOOD, "acTests": ["tests/ac/test_orders_ac.py"]}])), 1)

    def test_ac2_card_paths_and_the_plan_tests_never_hold_acTests(self):
        """p141.lockshape.ac2: card.PATHS holds no acTests, and with_card_files adds no acTests to the plan's tests."""
        self.assertNotIn("acTests", card.PATHS)
        wide = card.with_card_files({**PLAN, "children": [{**GOOD, "acTests": ["tests/ac/test_orders_ac.py"]}]})
        self.assertEqual(wide["tests"], ["tests/test_orders.py"])

    def test_ac3_a_card_that_names_acceptance_tests_is_refused_with_the_way_now(self):
        """p141.lockshape.ac3: a card that names acTests is still refused at plan_present with the way now (plan 140)."""
        fault = card.card_problems([{**GOOD, "acTests": ["tests/ac/test_orders_ac.py"]}])[0]
        self.assertIn("acTests (tests the parent writes and locks) is the old way", fault)
        self.assertIn("the child writes its tests and names one for each AC", fault)


class BriefTest(unittest.TestCase):
    def test_the_brief_talks_through_the_branch_never_by_message(self):
        text = brief.brief(7, "pd-x", GOOD, "session_parent01", rounds=3)
        self.assertNotIn("send_message", text)
        self.assertIn("your branch, CI and your draft pull request are how you talk", text)
        self.assertIn("Each send-back and answer is also a comment of the orchestrator on your draft pull request", text)
        self.assertNotIn(".harness/notes", text)  # the talk is comments, never files on the branch

    def test_the_brief_and_started_say_question_and_handback_are_comments(self):
        """s3.brief.comments-words: live run 7 found two sentences of the old talk on the branch."""
        text = " ".join(brief.brief(7, "pd-x", GOOD, "session_parent01", rounds=3).split())
        self.assertIn("The harness posts it as a comment on your draft pull request and pushes an empty commit", text)
        self.assertIn("the harness posts your report and its receipt as a comment on your draft pull request", text)
        claude_dir = copy_tree(self)
        port = LedgerPort(claude_dir)
        port.touch_session("s1")
        repo = git_repo(self, {"notes.md": "n\n"})
        items = {**desk.normalize(desk.clean({**PLAN, "children": children(1)})), "root": str(repo)}
        _, _, q = port.present(items, sid="s1")
        approvals(port, "s1", {q: YES})
        started = " ".join(Started().run(ActionContext({"plans": port, "session": lambda: "s1", "limits": lambda: {
            "children": 3, "rounds": 3}}), {"name": "c1", "sid": "session_child0001"}).split())
        self.assertIn("It talks by comments its harness posts on its draft", started)
        self.assertIn("a handback or a question comment", started)
        for old in ("pushed on your branch", "writes your receipt on your branch", "It talks only through its branch",
                    "it pushes its receipt"):
            self.assertNotIn(old, text + started)

    def test_the_brief_sends_the_child_to_the_ledger_door_not_the_file(self):
        text = brief.brief(7, "pd-x", GOOD, "session_parent01", rounds=3)
        self.assertIn("run('ledger', 'db_query', {sql})", text)
        self.assertIn("Never open the ledger file (harness.db)", text)

    def test_the_brief_says_who_it_is_and_that_send_backs_are_its_plan(self):
        text = brief.brief(7, "pd-x", GOOD, "session_parent01", rounds=3)
        self.assertTrue(text.startswith('You are child session "api" of the delegated plan 7, approved by the user in '
                                        "the orchestrator session session_parent01."))
        for part in ("never call AskUserQuestion", "orch/p7/api", "Each send-back and answer", "act on it",
                     "AC1: GET /orders returns the user's orders  (behaviour p7.api.ac1)", "p7.api.ac2",
                     "run('orchestra', 'take')", "Change: app/orders.py"):
            self.assertIn(part, text)
        block = text[text.index(brief.CARD_OPEN) + len(brief.CARD_OPEN):text.index(brief.CARD_CLOSE)]
        body = json.loads(block)
        self.assertEqual((body["parent"], body["branch"], body["card"]["name"], body["draft"]),
                         ("session_parent01", "orch/p7/api", "api", "pd-x"))

    def test_the_brief_and_the_card_block_name_the_issue_and_the_ticket_file(self):
        """s5.brief.issue: what part 4 checks from the child."""
        issue = {"repo": "o/r", "number": 41, "url": "https://github.com/o/r/issues/41", "sha": "a" * 64}
        made = {"title": "pd-x__0123456789ab.csv", "sha256": "b" * 64, "path": "/w/x.csv"}
        text = brief.brief(7, "pd-x", GOOD, "session_parent01", rounds=3, start="plan/p7", issue=issue, ticket_file=made)
        self.assertIn("issue #41 (https://github.com/o/r/issues/41)", text)
        self.assertIn("ticket file pd-x__0123456789ab.csv", text)
        self.assertIn("Every commit names #41", text)
        block = text[text.index(brief.CARD_OPEN) + len(brief.CARD_OPEN):text.index(brief.CARD_CLOSE)]
        body = json.loads(block)
        self.assertEqual(body["issue"], issue)
        self.assertEqual(body["ticket"], {"title": made["title"], "sha256": made["sha256"]})  # never its local path
        self.assertNotIn("issue", json.loads(brief.card_block(7, GOOD, "s", "pd-x").splitlines()[1]))

    def test_the_create_session_call(self):
        call = brief.create_call(7, GOOD, "the brief", "https://github.com/o/r")
        self.assertEqual(call, {"title": "Orchestra p7: api", "prompt": "the brief", "tags": ["orchestra",
                                "orchestra:p7"], "source_url": "https://github.com/o/r", "model": "claude-sonnet-5-5"})
        self.assertNotIn("source_url", brief.create_call(7, GOOD, "b", ""))

    def test_a_child_opens_on_the_model_type_its_card_names(self):
        """s2.spawn.card-model: no model type on the card gives sonnet; a card's type gives its model id."""
        self.assertEqual(brief.create_call(7, GOOD, "b", "")["model"], "claude-sonnet-5-5")
        self.assertEqual(brief.create_call(7, {**GOOD, "model": "haiku"}, "b", "")["model"], "claude-haiku-5-5")
        self.assertEqual(brief.create_call(7, {**GOOD, "model": "opus"}, "b", "")["model"], "claude-opus-5-5")

    def test_the_source_url_has_no_user_part_and_no_loopback(self):
        repo = git_repo(self, {"a.py": "X = 1\n"})
        subprocess.run(["git", "-C", str(repo), "remote", "add", "origin", "https://tok:x@github.com/o/r"], check=True)
        self.assertEqual(source_url(str(repo)), "https://github.com/o/r")
        subprocess.run(["git", "-C", str(repo), "remote", "set-url", "origin", "http://127.0.0.1:9/git/o/r"], check=True)
        self.assertEqual(source_url(str(repo)), "")


class CrewTest(unittest.TestCase):
    def setUp(self):
        self.claude_dir = copy_tree(self)
        self.repo = git_repo(self, {"notes.md": "n\n"})
        self.port = LedgerPort(self.claude_dir)
        self.port.touch_session("s1")
        self.ctx = ActionContext({"plans": self.port, "session": lambda: "s1", "limits": lambda: {"children": 3, "rounds": 3}, "units": dict,
                                  "github": lambda *a: {}})
        draft = {"repo": "o/r", "number": 5, "url": "https://github.com/o/r/pull/5"}  # every child gets a draft; its
        stub = mock.patch("harness.utils.orchestra.draft.open_draft", return_value=draft)  # own tests are test_draft's
        stub.start()
        self.addCleanup(stub.stop)

    def approve(self, extra=None, n=2):
        items = {**desk.normalize(desk.clean({**PLAN, "children": children(n), **(extra or {})})),
                 "root": str(self.repo)}
        plan_id, _, q = self.port.present(items, sid="s1")
        return plan_id, approvals(self.port, "s1", {q: YES})

    def test_approval_makes_a_delegated_ticket_with_a_pending_row_per_child(self):
        _, note = self.approve()
        ticket = self.port.ticket("s1")
        self.assertEqual((ticket["grant"]["count"], ticket["crew"]), (2, {}))
        self.assertIn("app/orders.py", note[0])  # the approval note names the card files too
        self.assertIn("app/orders.py", ticket["plan"]["files"])
        rows = self.port.rows("SELECT name, state FROM pl_children ORDER BY name")
        self.assertEqual([(r["name"], r["state"]) for r in rows], [("c1", "pending"), ("c2", "pending")])

    def test_spawn_answers_the_call_and_writes_nothing(self):
        self.approve()
        text = Spawn().run(self.ctx, {"name": "c1"})
        call = fill.call_in(self.port, text)  # the whole call, kept behind the tag
        self.assertTrue(call["prompt"].startswith('You are child session "c1" of the delegated plan'))
        short = json.loads(text[text.index("\n{") + 1:])  # what the model sends: the title and the fill tag
        self.assertEqual(set(short), {"title", "prompt"})
        self.assertRegex(short["prompt"], fill.TAG)
        self.assertNotIn("You are child session", text)  # the brief is not in the answer: nothing to copy
        self.assertIn("make no started call", text)
        self.assertEqual(self.port.ticket("s1")["crew"], {})

    def test_spawn_opens_the_model_the_plan_approved_with_no_form(self):
        """s2.spawn.plan-pass: the card's model type was approved with the plan: spawn keeps a pass for exactly the
        call it answers, says no form is asked, and started records that model; a different model given to spawn or
        started is refused and names the card's type; a sonnet child needs no pass."""
        self.approve(extra={"children": [{**GOOD, "name": "c1", "model": "haiku"}, {**GOOD, "name": "c2"}]})
        text = Spawn().run(self.ctx, {"name": "c1"})
        call = fill.call_in(self.port, text)  # the whole call, kept behind the tag
        self.assertEqual(call["model"], "claude-haiku-5-5")
        self.assertIn("It opens on haiku (claude-haiku-5-5), approved with the plan: no form is asked.", text)
        self.assertIn("make no started call", text)
        self.assertTrue(merges.held(self.port, sessions.call_code(call)))
        self.assertFalse(merges.held(self.port, sessions.call_code({**call, "prompt": "another"})))
        for given in ("claude-haiku-5-5", "Haiku"):
            self.assertIn("approved with the plan", Spawn().run(self.ctx, {"name": "c1", "model": given}))
        with self.assertRaisesRegex(ActionError, "c1 runs on haiku, the model type its card names"):
            Spawn().run(self.ctx, {"name": "c1", "model": "claude-opus-5-5"})
        with self.assertRaisesRegex(ActionError, "c1 runs on haiku"):
            Started().run(self.ctx, {"name": "c1", "sid": "session_child0001", "model": "opus"})
        Started().run(self.ctx, {"name": "c1", "sid": "session_child0001"})
        self.assertEqual(self.port.ticket("s1")["crew"]["c1"]["model"], "claude-haiku-5-5")
        sonnet = Spawn().run(self.ctx, {"name": "c2"})
        self.assertNotIn("no form is asked", sonnet)

    def test_spawn_gives_a_declared_unit_to_the_child(self):
        self.approve(extra={"children": [{**GOOD, "name": "c1", "unit": "api"}]})
        units = {"api": {"repo": "https://github.com/me/shop", "path": "services/api", "verify": ["npm", "test"],
                         "base": "develop"}}
        ctx = ActionContext({"plans": self.port, "session": lambda: "s1", "limits": lambda: {"children": 3, "rounds": 3}, "units": lambda: units,
                             "github": lambda *a: {}})
        text = Spawn().run(ctx, {"name": "c1"})
        call = fill.call_in(self.port, text)  # the whole call, kept behind the tag
        self.assertEqual(call["source_url"], "https://github.com/me/shop")
        self.assertIn("Work only in the unit api, in the folder services/api of its repository. Once the orchestrator "
                      "accepts it, your branch becomes a pull request into develop.", call["prompt"])
        block = call["prompt"][call["prompt"].index(brief.CARD_OPEN) + len(brief.CARD_OPEN):
                               call["prompt"].index(brief.CARD_CLOSE)]
        self.assertEqual(json.loads(block)["unit"], units["api"])

    def test_started_records_a_running_child_once(self):
        self.approve()
        started = Started().run(self.ctx, {"name": "c1", "sid": "session_child0001"})
        self.assertIn("1 of 3 running", started)
        self.assertNotIn("digest", started)  # digest reads no branch
        self.assertIn("To look at it, run `" + autopilot.SHELL_CALL + "`: it reads its draft", started)
        self.assertIn("Orchestra check-in: run `" + autopilot.SHELL_CALL, started)  # the autopilot's call
        self.assertNotIn("'check'", started)
        entry = self.port.ticket("s1")["crew"]["c1"]
        self.assertEqual((entry["state"], entry["sid"], entry["reportSid"]), ("running", "session_child0001", "s1"))
        with self.assertRaisesRegex(ActionError, "has started already"):
            Spawn().run(self.ctx, {"name": "c1"})
        with self.assertRaisesRegex(ActionError, "one session is one child"):
            Started().run(self.ctx, {"name": "c2", "sid": "session_child0001"})
        with self.assertRaisesRegex(ActionError, "no session id"):
            Started().run(self.ctx, {"name": "c2", "sid": "abc"})
        self.assertIn("- c1 | home | running | session session_child0001", Status().run(self.ctx, {}))
        self.assertIn("- c2 | home | pending", Status().run(self.ctx, {}))

    def test_no_more_than_three_run_at_once(self):
        self.approve(n=4)
        for i in range(1, 4):
            Started().run(self.ctx, {"name": f"c{i}", "sid": f"session_child000{i}"})
        with self.assertRaisesRegex(ActionError, "3 children run already"):
            Spawn().run(self.ctx, {"name": "c4"})

    def test_the_children_cap_comes_from_the_limits(self):
        self.approve()
        one = ActionContext({"plans": self.port, "session": lambda: "s1", "units": dict,
                             "limits": lambda: {"children": 1, "rounds": 3}})
        Started().run(one, {"name": "c1", "sid": "session_child0001"})
        with self.assertRaisesRegex(ActionError, "1 children run already"):
            Spawn().run(one, {"name": "c2"})
        self.assertIn("1 of 1 may run", Status().run(one, {}).replace("0 of 1 accepted; ", ""))

    def test_a_cloud_child_needs_change_paths(self):
        items = {**desk.normalize(desk.clean({**PLAN, "children": [{k: v for k, v in GOOD.items() if k != "change"}]})),
                 "root": str(self.repo)}
        _, _, q = self.port.present(items, sid="s1")
        approvals(self.port, "s1", {q: YES})
        with self.assertRaisesRegex(ActionError, "names no files to change"):
            Spawn().run(self.ctx, {"name": "api"})

    def test_spawn_needs_an_approved_delegated_plan_and_a_child_of_it(self):
        with self.assertRaisesRegex(ActionError, "no delegated plan"):
            Spawn().run(self.ctx, {"name": "c1"})
        self.approve()
        with self.assertRaisesRegex(ActionError, "no child of plan"):
            Spawn().run(self.ctx, {"name": "zz"})

    def test_no_other_plan_while_a_delegated_plan_runs(self):
        draft, _ = self.approve()
        with self.assertRaisesRegex(ActionError, "delegated plan .* runs in this session"):
            PlanPresent().run(self.ctx, {"plan": {"title": "Other", "what": ["w"], "files": ["x.py"]}})
        other, _, q = self.port.present({**desk.normalize(desk.clean({**PLAN, "title": "Other"})),
                                         "root": str(self.repo)}, sid="")
        self.assertIn("was not opened", " ".join(approvals(self.port, "s1", {q: YES})))
        self.assertEqual(self.port.ticket("s1")["draft"], draft)
        self.assertEqual(crew.blocks_other(self.port.ticket("s1"), draft), "")


class AutostartTest(unittest.TestCase):
    def setUp(self):
        self.claude_dir = copy_tree(self)
        self.repo = git_repo(self, {"notes.md": "n\n"})
        self.port = LedgerPort(self.claude_dir)
        self.port.touch_session("s1")
        self.ctx = ActionContext({"plans": self.port, "session": lambda: "s1", "units": dict,
                                  "limits": lambda: {"children": 3, "rounds": 3}, "github": lambda *a: {}})
        pr = {"repo": "o/r", "number": 5, "url": "https://github.com/o/r/pull/5"}
        stub = mock.patch("harness.utils.orchestra.draft.open_draft", return_value=pr)
        stub.start()
        self.addCleanup(stub.stop)
        items = {**desk.normalize(desk.clean({**PLAN, "children": children(2)})), "root": str(self.repo)}
        _, _, q = self.port.present(items, sid="s1")
        approvals(self.port, "s1", {q: YES})

    def spawn(self, name="c1"):
        """Spawn a child: (the answer, the kept call the hook sees as the call's input)."""
        text = Spawn().run(self.ctx, {"name": name})
        return text, fill.call_in(self.port, text)

    def answer(self, call, sid="session_child0001"):
        return Event("PostToolUse", TOOL, call, "s1", response=f"Session created: {sid}")

    def test_ac1_the_answer_of_a_filled_call_records_the_child_as_running(self):
        """AC1: after a create_session filled from spawn's kept call answers id session_X, the child runs with
        session_X"""
        _, call = self.spawn()
        notes = crew.autostart(self.port, self.answer(call))
        entry = self.port.ticket("s1")["crew"]["c1"]
        self.assertEqual((entry["state"], entry["sid"], entry["reportSid"]), ("running", "session_child0001", "s1"))
        self.assertIn("recorded child c1 as running in session session_child0001", notes[0])

    def test_ac2_a_call_not_filled_from_spawn_records_no_child(self):
        """AC2: a create_session not filled from a spawn's kept call records no child"""
        _, call = self.spawn()
        self.assertEqual(crew.autostart(self.port, self.answer({**call, "prompt": "by hand"})), [])
        self.assertEqual(crew.autostart(self.port, Event("PostToolUse", TOOL, call, "s1", response="failed")), [])
        self.assertEqual(crew.autostart(self.port, Event("PostToolUse", "Bash", call, "s1",
                                                         response="session_child0001")), [])
        self.assertEqual(self.port.ticket("s1")["crew"], {})

    def test_ac3_started_with_the_recorded_id_changes_nothing_another_id_is_refused(self):
        """AC3: started with the id already recorded says so and changes nothing, started with another id is refused"""
        _, call = self.spawn()
        crew.autostart(self.port, self.answer(call))
        before = self.port.ticket("s1")["crew"]
        said = Started().run(self.ctx, {"name": "c1", "sid": "session_child0001"})
        self.assertIn("recorded already", said)
        self.assertEqual(self.port.ticket("s1")["crew"], before)
        with self.assertRaisesRegex(ActionError, "has started already"):
            Started().run(self.ctx, {"name": "c1", "sid": "session_other0002"})
        self.assertEqual(crew.autostart(self.port, self.answer(call)), [])  # the same answer twice: nothing again

    def test_ac4_the_note_gives_the_first_checkin_and_never_a_watch_of_the_draft(self):
        """AC4: the hook's note gives the first check-in, as started did, and never asks to watch the child's draft
        (the parent watches only its control pull request)"""
        for name in ("c1", "c2"):
            _, call = self.spawn(name)
            ticket = self.port.ticket("s1")
            held = {"repo": "o/r", "number": 5, "url": "u"} if name == "c1" else {"repo": "o/r", "number": 6, "url": "u",
                                                                                  "watched": "now"}
            self.port.write(lambda con, rec: tickets.save(con, {**tickets.latest(con, "s1"),
                                                                draft.DRAFTS: {**(ticket.get(draft.DRAFTS) or {}), name: held}}))
            note = crew.autostart(self.port, self.answer(call, f"session_child000{name[1]}"))[0]
            if name == "c1":
                self.assertIn("Orchestra check-in: run `" + autopilot.SHELL_CALL, note)
            else:
                self.assertNotIn("check-in", note)  # a second child: no new check-in
            self.assertNotIn(draft.WATCH, note)  # watched or not, a draft is never asked for

    def test_ac5_spawn_says_the_hook_records_the_child_with_no_started_call(self):
        """AC5: spawn's answer says the hook records the child from the answer, with no started call"""
        text, _ = self.spawn()
        self.assertIn("The hook then records the child as running", text)
        self.assertIn("make no started call", text)
        self.assertNotIn("run('orchestra', 'started'", text)


class HeardStoryTest(bell.Drafts):
    def test_s1_doorbell_handback_row_a_childs_handback_or_question_is_a_story_row_at_its_github_time(self):
        """s1.doorbell.handback-row: a child's handback or question heard the first time adds a 'handed back' or 'asked'
        story row at the comment's GitHub time; a second ring adds none; the parent's or another login's comment adds
        none (plan 126; here, since crew owns the story and test_doorbell.py is at its size limit)."""
        self.port.write(lambda con, rec: tickets.save(con, {**tickets.latest(con, "s1"), "rootId": 7}))
        answer = bell.MARK.format(meta=json.dumps({"child": "api", "from": "orchestrator", "kind": "answer", "plan": 7}))
        comments = [{**bell.said(bell.QUESTION, 1), "created_at": "2026-01-01T23:30:00Z"},
                    {**bell.said(answer, 2), "created_at": "2026-01-01T23:40:00Z"},
                    {**bell.said(bell.HANDBACK, 3), "created_at": "2026-01-02T00:30:00Z"},
                    {**bell.said("Looks fine", 4), "user": {"login": "someone"}, "created_at": "2026-01-02T00:40:00Z"}]
        github = bell.FakeGitHub(bell.GREEN, comments=comments)
        self.ring(github)
        self.ring(github)  # heard again: no second row
        rows = self.port.rows("SELECT plan_id, name, state, sid, at FROM pl_children ORDER BY at")
        self.assertEqual([tuple(r.values()) for r in rows], [(7, "api", "asked", "session_child0001", 1767310200000),
                                                              (7, "api", "handed back", "session_child0001", 1767313800000)])
        before = int(time.time() * 1000)  # 23:30 and 00:30 UTC above: GitHub's times, not the ring's
        self.assertGreaterEqual(doorbell.posted({"id": 5}), before)  # GitHub gave no time: the time it was heard

if __name__ == "__main__":
    unittest.main()
