"""The request rule: a request action in a turn whose origin holds peer or trigger is refused (request.from_peer);
plan-covered work and every other origin refuse nothing new."""
import unittest
from pathlib import Path

from harness.assemble.engine.plan_state import children_of, kept_call
from harness.assemble.engine.ports import LedgerPort
from harness.gear.decide.arbiter import Decide
from harness.gear.translate.request import RequestCalls
from harness.tests import CODE_DIR
from harness.tests.e2e import copy_tree
from harness.utils.contracts import Event
from harness.utils.forge import fill

JUDGE = Decide.load(CODE_DIR)
CREATE = "mcp__claude-code-remote__create_session"
SEND = "mcp__claude-code-remote__send_message"
ARCHIVE = "mcp__claude-code-remote__archive_session"
CHILD, OTHER = "session_child0001", "session_other0001"
CALL = {"title": "t", "prompt": "the brief", "model": "claude-sonnet-5-5"}


def act(block, action, **args):
    return "mcp__harness__run", {"block": block, "action": action, "args": args, "effect": "write"}


def found(origins, tool, given, kept=False):
    facts = {"turn_origins": lambda: list(origins), "kept_call": lambda t, g: kept,
             "plan_children": lambda: {CHILD}}
    actions = RequestCalls().translate(Event("PreToolUse", tool, given, "s1"), facts).get("rule_actions", [])
    return [f.kind for f in JUDGE.matched(actions)]


class RequestRuleTest(unittest.TestCase):
    def test_a_request_in_a_peer_or_trigger_turn_is_refused(self):
        """AC1: peer or trigger in the origin refuses a request action: request.from_peer."""
        for origins in (["peer"], ["trigger"], ["user", "peer"], ["task", "trigger"]):
            with self.subTest(origins=origins):
                self.assertEqual(found(origins, *act("sessions", "start", brief="b", title="t")),
                                 ["request.from_peer"])
        self.assertEqual(JUDGE.codes["request.from_peer"]["verdict"], "refuse")
        self.assertEqual(RequestCalls().translate(Event("PostToolUse", *act("sessions", "start")), {}), {})

    def test_each_request_action_is_refused(self):
        """AC2: start, handover, release, secret.expect, and a create_session the harness did not keep."""
        for tool, given in (act("sessions", "start"), act("sessions", "handover", sid=CHILD),
                            act("orchestra", "release", name="x"), act("secret", "expect"), (CREATE, CALL)):
            with self.subTest(tool=tool, action=given.get("action")):
                self.assertEqual(found(["peer"], tool, given), ["request.from_peer"])
        self.assertEqual(found(["peer"], "mcp__other__create_session", CALL, kept=True), [])

    def test_a_message_or_archive_to_a_stranger_is_refused(self):
        """AC3: message, close, send_message, archive_session to a session no child of the plan."""
        for tool, given in (act("sessions", "message", sid=OTHER, text="hi"), act("sessions", "close", sid=OTHER),
                            (SEND, {"session_id": OTHER, "message": "hi"}), (ARCHIVE, {"session_id": OTHER})):
            with self.subTest(tool=tool):
                self.assertEqual(found(["peer"], tool, given), ["request.from_peer"])

    def test_plan_covered_work_stays_allowed(self):
        """AC4: spawn and its kept call, check, accept, orders to and archive of children, in any turn."""
        for tool, given in (act("orchestra", "spawn", name="x"), act("orchestra", "check", name="x"),
                            act("orchestra", "accept", name="x"), act("orchestra", "reject", name="x"),
                            act("sessions", "message", sid=CHILD, text="go"), act("sessions", "close", sid=CHILD),
                            (SEND, {"session_id": CHILD, "message": "go"}), (ARCHIVE, {"session_id": CHILD}),
                            ("Bash", {"command": "ls"})):
            with self.subTest(tool=tool, action=given.get("action")):
                self.assertEqual(found(["peer", "trigger"], tool, given), [])
        self.assertEqual(found(["peer"], CREATE, CALL, kept=True), [])

    def test_other_origins_refuse_nothing_new(self):
        """AC5: user, checkin, github and task turns pass; the why says to ask the user in a turn they type."""
        for origin in ("user", "checkin", "github", "task"):
            with self.subTest(origin=origin):
                self.assertEqual(found([origin], *act("sessions", "start")), [])
                self.assertEqual(found([origin], CREATE, CALL), [])
        self.assertEqual(found([], *act("sessions", "start")), [])
        self.assertIn("ask the user, in a turn they type", JUDGE.codes["request.from_peer"]["why"])

    def test_the_facts_the_rule_reads(self):
        """AC6: plan_state gives kept_call and children_of; the skill names the rule; files stay under 400 lines."""
        port = LedgerPort(copy_tree(self))
        tag = fill.keep(port, "s1", "create_session", CALL)
        self.assertTrue(tag.startswith("harness-fill:"))
        self.assertTrue(kept_call(port, "s1", CREATE, CALL))
        self.assertFalse(kept_call(port, "s2", CREATE, CALL))
        self.assertFalse(kept_call(port, "s1", CREATE, {**CALL, "prompt": "other"}))
        self.assertEqual(children_of({"crew": {"a": {"sid": CHILD, "sessions": ["session_old00001"]}}}),
                         {CHILD, "session_old00001"})
        self.assertEqual(children_of(None), set())
        root = Path(CODE_DIR) / "harness"
        self.assertIn("request.from_peer", (root / "mcp/skill_docs/refused/SKILL.md").read_text(encoding="utf-8"))
        for name in ("gear/translate/request.py", "gear/rules/request.json", "assemble/engine/plan_state.py",
                     "mcp/skill_docs/refused/SKILL.md", "tests/gear/test_request.py"):
            self.assertLessEqual(len((root / name).read_text(encoding="utf-8").splitlines()), 400, name)


if __name__ == "__main__":
    unittest.main()
