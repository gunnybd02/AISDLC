"""Rules (plan 212, utils/sessions/rules.py): the user's standing rules, kept in the user's words, listed across the
ledger and the memory, ended by a drop row; nothing is deleted. The sessions.rule action is their door."""
import shutil
import unittest
from unittest import mock

from harness.assemble.engine.ports import LedgerPort
from harness.mcp.actions.sessions import Rule
from harness.tests.e2e import copy_tree
from harness.utils.contracts import ActionContext, ActionError
from harness.utils.ledger import activity
from harness.utils.ledger.join import memory_of
from harness.utils.sessions import rules


class RulesTest(unittest.TestCase):
    def setUp(self):
        self.port = LedgerPort(copy_tree(self))
        self.port.touch_session("s1")
        self.port.write(lambda con, rec: activity.turn_open(con, "s1", 10))

    def notes(self):
        return [(r["kind"], r["key"]) for r in self.port.rows("SELECT kind, key FROM pl_notes WHERE kind LIKE 'user.%' "
                                                              "ORDER BY at, rowid")]

    def test_s3_a_kept_rule_is_listed_and_a_dropped_one_is_not_and_both_rows_stay(self):
        """s3.rules.keep-drop: a kept rule is listed; a dropped one is not, and both rows stay."""
        first, new = rules.keep(self.port, "s1", "  Sonnet is the default   model ")
        self.assertTrue(new)
        self.assertEqual(rules.keep(self.port, "s1", "Sonnet is the default model"), (first, False))  # kept once
        second, _ = rules.keep(self.port, "s1", "Never share my email", turn=3)
        listed = rules.in_force(self.port)
        self.assertEqual([(r["id"], r["text"], r["turn"]) for r in listed],
                         [(first, "Sonnet is the default model", "1"), (second, "Never share my email", "3")])
        self.assertEqual(rules.drop(self.port, "s1", first), "Sonnet is the default model")
        self.assertEqual([r["id"] for r in rules.in_force(self.port)], [second])
        self.assertEqual(self.notes(), [(rules.RULE, first), (rules.RULE, second), (rules.DROPPED, first)])
        with self.assertRaises(ValueError):
            rules.drop(self.port, "s1", first)  # ended already
        for bad in ("   ", "x" * (rules.MOST + 1)):
            with self.assertRaises(ValueError):
                rules.keep(self.port, "s1", bad)

    def test_s3_rules_kept_in_the_same_second_list_in_the_order_they_were_kept(self):
        """s3.rules.keep-drop: rules kept in one second (a fast machine, as GitHub's runner) list in the order they were
        kept, never by their random ids."""
        texts = [f"Rule number {k}" for k in range(6)]
        with mock.patch.object(rules, "now", return_value=1_800_000_000):
            for text in texts:
                rules.keep(self.port, "s1", text)
        self.assertEqual([r["text"] for r in rules.in_force(self.port)], texts)

    def test_s3_a_rule_of_an_older_session_in_the_memory_is_in_force_and_can_be_ended_here(self):
        """s3.rules.keep-drop: a rule the memory holds (an older session's copy) is in force until a drop here."""
        old, _ = rules.keep(self.port, "s0", "Use Haiku where possible")
        shutil.copy(self.port.path, memory_of(self.port.path))  # the memory: as joined from that session's copy
        self.port.write(lambda con, rec: con.execute("DELETE FROM pl_notes WHERE kind LIKE 'user.%'"))
        self.assertEqual([r["text"] for r in rules.in_force(self.port)], ["Use Haiku where possible"])
        rules.drop(self.port, "s1", old)
        self.assertEqual(rules.in_force(self.port), [])
        self.assertEqual(rules.lines([]), ["(no standing rule is kept)"])

    def test_s3_the_rule_action_keeps_or_ends_one_rule_and_lists_those_in_force(self):
        """s3.rules.keep-drop: sessions.rule takes text or drop, one of them, and answers the rules in force."""
        ctx = ActionContext({"ledger": self.port, "session": lambda: "s1"})
        text = Rule().run(ctx, {"text": "Answer in simple English"})
        rid = text.split()[1]
        self.assertIn(f"- [{rid}] Answer in simple English", text)
        self.assertIn("nothing is added", Rule().run(ctx, {"text": "Answer in simple English"}))
        self.assertIn("(no standing rule is kept)", Rule().run(ctx, {"drop": rid}))
        for args in ({}, {"text": "a", "drop": rid}, {"drop": "r0000"}):
            with self.assertRaises(ActionError):
                Rule().run(ctx, args)


if __name__ == "__main__":
    unittest.main()
