"""Acceptance tests of the restop child (locked): a merged child whose stop order the hook never saw sent gets it again
from the doorbell (live run of plan 93: a doorbell answer lost to the 60 s limit held two stop orders); once the hook
saw it sent, nothing; a forgotten child gets no order."""
import json
import re
import unittest

from harness.assemble.engine.ports import LedgerPort
from harness.utils.contracts import Event
from harness.utils.orchestra import doorbell, orders
from harness.utils.orchestra.draft import DRAFTS
from harness.utils.orchestra.issues import ISSUES
from harness.utils.plan import tickets
from harness.tests import tree

SEND = "mcp__claude-code-remote__send_message"
RUN = {"children": [{"name": "api"}], "repos": {"h": {"url": "https://github.com/o/r"}}}


def plan():
    """An approved delegated plan, number 7, with one child api."""
    return {"id": 7, "plan_id": "pd-a", "rev": 1, "base": "abc", "title": "t", "files": ["a.py"], "tests": [],
            "root": "/r", **RUN}


def no_github(*_):
    """The doorbell needs no GitHub for an ended child."""
    raise AssertionError("an ended child is not read on GitHub")


class RestopAcceptanceTest(unittest.TestCase):
    def setUp(self):
        self.port = LedgerPort(tree(self, {}))
        self.port.write(lambda con, rec: tickets.open_plan(con, "s1", plan()))
        self.child("accepted")

    def child(self, state):
        """Set api's state, with its key, session, issue and draft, as spawn and accept leave them."""
        self.port.write(lambda con, rec: tickets.save(con, {
            **tickets.latest(con, "s1"), orders.KEYS: {"api": "k" * 32},
            ISSUES: {"children": {"api": {"repo": "o/r", "number": 41, "sha": "da3ecf478b89" + "0" * 28}}},
            DRAFTS: {"api": {"repo": "o/r", "number": 5, "url": "https://github.com/o/r/pull/5", "watched": 1}},
            "crew": {"api": {"sid": "session_child0001", "state": state}}}))

    def ring(self):
        return doorbell.ring(self.port, "s1", no_github)

    def test_ac1_and_ac2_an_unsent_stop_order_is_given_until_the_hook_sees_it_sent(self):
        text = self.ring()
        self.assertIn("kind stop", text)
        call = json.loads(re.search(re.escape(SEND) + r" (\{.*?\})(?:\.|\s|$)", text).group(1))
        self.assertEqual(call["session_id"], "session_child0001")
        sent = Event("PostToolUse", SEND, call, "s1", "/w")
        self.assertTrue(orders.sent_seen(self.port, sent))  # the hook sees the order sent
        self.assertEqual(self.ring(), "api: accepted; nothing to do.")

    def test_ac3_a_forgotten_child_gets_no_order(self):
        self.child("forgotten")
        self.assertEqual(self.ring(), "api: forgotten; nothing to do.")


if __name__ == "__main__":
    unittest.main()
