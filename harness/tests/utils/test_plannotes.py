"""s4.lookback.notes (plan 188): lookback.notes lists a plan's notes by kind in a few words each (those its session
kept while it ran, and its merges) and its reviews (utils/ledger/plannotes.py); the harness's own kinds are counted, not
shown; with no review it gives the ledger.annotate call; every close answer asks for one review (plan.merge,
plan_close's form, orchestra close)."""
import json
import time
import unittest

from harness.assemble.engine.ports import LedgerPort
from harness.mcp.actions import lookback
from harness.utils.contracts import YES, ActionContext
from harness.utils.ledger import plannotes, story
from harness.utils.ledger.store import note
from harness.utils.orchestra import land, review
from harness.utils.plan import tickets
from harness.utils.plan.approval import approvals
from harness.utils.plan.closing import close_answers
from harness.tests import tree
from harness.tests.e2e import copy_tree
from harness.tests.utils import test_ship
from harness.tests.utils.test_review import Scenario
from harness.tests.utils.test_story import StoryBase


class NotesTest(StoryBase):
    def test_a_plans_notes_by_kind_and_its_reviews(self):
        now = int(time.time() * 1000)
        self.port.write(lambda con, rec: [note(con, kind, target, key, text, "s1", now) for kind, target, key, text in (
            ("order.sent", "kid", 1, json.dumps({"kind": "stop", "to": "review of #31"})),
            ("child.cost", "3/kid", "session_kid", json.dumps({"cost_usd": 0.16})),
            ("ci.result", "o/r#31", "abc:none", json.dumps({"child": "kid", "state": "none"})),
            ("shell.before", "ls", "1", ""), ("shell.before", "pwd", "2", ""))])
        found = story.find(self.port.path, plan=3)
        text = plannotes.notes(self.port.path, found)
        for part in ('Notes of plan 3 "Greet people with children"', "read from the ledger",
                     "- order.sent (1): stop round 1 to kid", "- child.cost (1): 3/kid: $0.16",
                     "- ci.result (1): o/r#31 none", "Also kept, not shown: shell.before 2",
                     "Reviews: none yet.", '"unit": "plan"', f'"ref": "{self.parent}"', '"identifier": "plan-3"'):
            self.assertIn(part, text)
        self.assertFalse(self.port.annotate(lambda: "s1", {"unit": "plan", "ref": self.parent, "name": "review",
                                                    "identifier": "plan-3", "label": "went well", "score": 0.9,
                                                    "explanation": "the stop order reached the child"}))
        text = lookback.Notes().run(ActionContext({"ledger": self.port}), {"plan": 3})
        self.assertIn("Reviews (1):", text)
        self.assertIn("- review by LLM", text)
        self.assertIn("went well, score 0.9: the stop order reached the child", text)
        merged = plannotes.notes(self.port.path, story.find(self.port.path, plan=1))
        self.assertIn("- mr.merged (1): #7 Add the export door", merged)  # its merge, kept before its window


class CloseAsksForReviewTest(unittest.TestCase):
    def test_the_close_forms_answer_asks_for_a_review(self):
        port = LedgerPort(copy_tree(self))
        port.touch_session("s1")
        root = tree(self, {"a.py": "X = 1\n"})
        desk, _, q = port.present({"title": "Close me", "files": ["a.py"], "root": str(root)}, sid="s1")
        approvals(port, "s1", {q: YES})
        ticket = port.ticket("s1")
        notes = close_answers(port, "s1", {f'Close plan "Close me" ({desk}) [{ticket["id"]}]?\nfacts': "Delivered"})
        self.assertIn(plannotes.review_call(desk, tickets.number(ticket)), notes)

    def test_plan_merge_asks_for_a_review(self):
        case = test_ship.MergeTest("test_ac2_green_ci_merges_at_the_last_commit_and_closes_the_plan")
        case.setUp()
        try:
            text = case.merge()
            ticket = case.port.ticket("s1")
            self.assertIn("is delivered", text)
            self.assertIn(plannotes.review_call(ticket["draft"], tickets.number(ticket)), text)
        finally:
            case.doCleanups()


class OrchestraCloseAsksForReviewTest(Scenario):
    def test_orchestra_close_asks_for_a_review(self):
        review.forget(self.port, "s1", "hello", "it will not come back")
        self.port.write(lambda con, rec: tickets.save(con, {**tickets.latest(con, "s1"), "phase": "deliver"}))
        text = land.close(self.port, "s1")
        ticket = self.port.ticket("s1")
        self.assertIn("is delivered", text)
        self.assertIn(plannotes.review_call(ticket["draft"], tickets.number(ticket)), text)


if __name__ == "__main__":
    unittest.main()
