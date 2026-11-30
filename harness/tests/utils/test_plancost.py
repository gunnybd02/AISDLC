"""s5.lookback.cost (plan 188): lookback.cost gives a plan's cost at list prices (utils/ledger/plancost.py): its own
session's tokens by type and USD, each child's USD (the platform's record first, else its handback's Usage line), and
the sum; the numbers are the cost page's (costs.report on the same ledger), one owner of the sums."""
import json
import unittest

from harness.mcp.actions import lookback
from harness.utils.contracts import ActionContext
from harness.utils.ledger import costs, plancost, story
from harness.utils.ledger.store import note
from harness.tests.utils.test_story import StoryBase


class CostTest(StoryBase):
    def setUp(self):
        super().setUp()
        self.port.write(self.usage)

    def usage(self, con, rec):
        """Plan 1 (id 2) spent tokens in one turn; plan 3 in another; kid has the platform's record of its session."""
        for n, plan in ((1, 2), (2, 3)):
            con.execute("INSERT INTO pl_turns (sid, n, plan_id, ticket, phase, prompt_len, started_at, ended_at) "
                        "VALUES ('s1', ?, ?, '', 'execute', 1, 1, 2)", (n, plan))
        for mid, turn, kind, tokens in (("m1", 1, "input", 1000), ("m1", 1, "output", 2000), ("m2", 2, "cache_read", 50000),
                                        ("m2", 2, "output", 300)):
            con.execute("INSERT INTO pl_usage (sid, message_id, token_type, tokens, model, file, turn, at) VALUES "
                        "('s1', ?, ?, ?, 'claude-opus-5-5', 'f', ?, 1)", (mid, kind, tokens, turn))
        note(con, "child.cost", "3/kid", "session_kid", json.dumps({"cost_usd": 0.16, "tokens": {
            "claude-haiku-5-5": {"input": 574, "output": 6387}}}), "s1", 9000)

    def test_a_plans_cost_is_the_cost_pages(self):
        one = plancost.numbers(story.find(self.port.path, plan=1)[0])
        self.assertEqual(one["parent"]["usd"], round(1000 * 4.0 / 1e6 + 2000 * 20.0 / 1e6, 6))
        three = plancost.numbers(story.find(self.port.path, plan=3)[0])
        page = costs.report(self.port)
        parent3 = sum(r["parent"]["usd"] for r in page if r["plan"] == 3 and r["mode"] != costs.CHILD)
        self.assertAlmostEqual(three["parent"]["usd"], parent3, places=6)
        kid = next(r for r in page if r["plan"] == 3 and r["child"] == "kid")
        self.assertEqual([(c["name"], c["usd"], c["from"]) for c in three["children"]],
                         [("kid", kid["usd"], "the platform's record of its session"), ("old", 0.0, "no usage kept")])
        self.assertAlmostEqual(three["usd"], parent3 + kid["usd"], places=6)
        text = lookback.Cost().run(ActionContext({"ledger": self.port}), {"plan": 3})
        for part in ('Cost of plan 3 "Greet people with children"', "at list prices, read from the ledger",
                     "- its own session: $", "cache_read 50000", "- child kid: $0.16 (the platform's record of its "
                     "session)", "- child old: $0.00 (no usage kept)", f"Total: ${three['usd']:.2f}"):
            self.assertIn(part, text)


if __name__ == "__main__":
    unittest.main()
