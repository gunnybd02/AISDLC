"""Lane cost (plan 195, utils/ledger/lanecost.py): a bound lane's tokens are read from its own transcript beside the
session's, into the lane's own rows, once; the lane's handback Usage line holds them."""
import json
import unittest

from harness.assemble.engine.build import run_hook
from harness.assemble.engine.ports import LedgerPort
from harness.utils.ledger import lanecost, usage
from harness.utils.orchestra import lanes
from harness.tests import tree
from harness.tests.e2e import copy_tree, git_repo


def reply(mid, output):
    """One assistant line of a transcript, as Claude Code writes it."""
    return json.dumps({"type": "assistant", "timestamp": "2026-11-30T12:00:00Z", "message": {
        "id": mid, "model": "claude-sonnet-5-5", "usage": {"input_tokens": 2, "output_tokens": output,
                                                           "cache_creation_input_tokens": 100,
                                                           "cache_read_input_tokens": 50}}})


class LaneCostTest(unittest.TestCase):
    def setUp(self):
        self.claude_dir = copy_tree(self)
        self.repo = git_repo(self, {"a.py": "X = 1\n"})
        self.port = LedgerPort(self.claude_dir)
        self.port.touch_session("s1")
        self.folder = tree(self, {"s1.jsonl": reply("msg_parent", 9) + "\n"})
        self.main = self.folder / "s1.jsonl"
        own = self.folder / "s1" / "subagents"
        own.mkdir(parents=True)
        (own / "agent-a1.jsonl").write_text(reply("msg_1", 56) + "\n" + reply("msg_2", 119) + "\n", encoding="utf-8")
        for name, agent in (("hello", "a1"), ("bye", "a2")):
            self.port.write(lambda con, rec, n=name, a=agent: lanes.bind(con, "s1", n, a, 1))

    def hook(self, agent):
        payload = {"hook_event_name": "PreToolUse", "tool_name": "Read", "tool_input": {"file_path": str(self.main)},
                   "session_id": "s1", "cwd": str(self.repo), "agent_id": agent, "transcript_path": str(self.main)}
        run_hook(json.dumps(payload), self.claude_dir)

    def tokens(self, sid):
        return json.loads(usage.handback_line(self.port, sid).removeprefix("Usage: "))["tokens"]

    def test_s6_lanecost_read_a_lanes_tokens_from_its_own_transcript_once(self):
        """s6.lanecost.read: each call of the bound lane reads its transcript's new lines into the lane's rows; a
        message is counted once; the parent's tokens are not the lane's; a lane whose transcript is missing keeps
        none."""
        self.hook("a1")
        self.hook("a1")  # read again: nothing counted twice
        self.assertEqual(self.tokens("s1~hello")["claude-sonnet-5-5"]["output"], 56 + 119)
        self.hook("a2")  # bound, but no transcript of its own
        self.assertEqual(self.tokens("s1~bye"), {})
        own = self.folder / "s1" / "subagents" / "agent-a1.jsonl"
        self.assertEqual(lanecost.transcript_of(str(self.main), "s1", "a1"), own)
        self.assertEqual(lanecost.transcript_of(str(own), "s1", "a1"), own)  # the hook gave the lane's own path
        self.assertIsNone(lanecost.transcript_of(str(self.main), "s1", "a2"))
        self.assertIsNone(lanecost.transcript_of("", "s1", "a1"))

    def test_s1_cost_lane_rows_a_lanes_cost_is_its_own_rows_first(self):
        """s1.cost.lane-rows (plan 199): costs.child_use gives a lane's cost from its own token rows and tool calls,
        found by its key in pl_children, with no handback comment kept; a card that ran as no lane, or a lane with no
        token row, has none of its own."""
        from harness.utils.ledger import costs
        self.hook("a1")
        add = ("INSERT INTO pl_children (uid, plan_id, name, unit, state, round, sid, model, goal, ac, at) "
               "VALUES (?, 7, ?, 'home', 'running', 0, ?, '', '', '[]', 1)")
        for uid, name, sid in (("u1", "hello", "s1~hello"), ("u2", "bye", "s1~bye"), ("u3", "kid", "session_x")):
            self.port.write(lambda con, rec, row=(uid, name, sid): con.execute(add, row))
        got = costs.child_use(self.port, 7, "hello")
        self.assertEqual(got["tokens"]["claude-sonnet-5-5"]["output"], 56 + 119)
        calls = self.port.rows("SELECT COUNT(*) AS n FROM act_tool_calls WHERE sid = 's1~hello'")[0]["n"]
        self.assertEqual(got["toolCalls"], calls)
        self.assertIsNone(lanecost.use(self.port, 7, "bye"))  # bound, but no transcript: no rows
        self.assertIsNone(lanecost.use(self.port, 7, "kid"))  # a child session, no lane
        self.assertIsNone(costs.child_use(self.port, 7, "kid"))

    def add_card(self, plan, name, sid):
        """A card of a plan in pl_children, under the lane key sid."""
        add = ("INSERT INTO pl_children (uid, plan_id, name, unit, state, round, sid, model, goal, ac, at) "
               "VALUES (?, ?, ?, 'home', 'running', 0, ?, '', '', '[]', 1)")
        uid = f"{plan}-{name}-{sid}"
        self.port.write(lambda con, rec: con.execute(add, (uid, plan, name, sid)))

    def add_output(self, sid, message, tokens):
        """One output row of a lane's key, as the ledger keeps a message's usage."""
        add = ("INSERT INTO pl_usage (sid, message_id, token_type, tokens, model, file, turn, at) "
               "VALUES (?, ?, 'output', ?, 'claude-sonnet-5-5', 'kid', 1, 1)")
        self.port.write(lambda con, rec: con.execute(add, (sid, message, tokens)))

    def test_p200_lanecost_ac1_two_lane_keys_of_a_card_add_their_output(self):
        """p200.lanecost.ac1: lanecost.use of plan 7 for card kid, whose lane keys s1~kid and s2~kid hold output rows
        5 and 7, gives output 12."""
        self.add_card(7, "kid", "s1~kid")
        self.add_card(7, "kid", "s2~kid")
        self.add_output("s1~kid", "msg_k1", 5)
        self.add_output("s2~kid", "msg_k2", 7)
        got = lanecost.use(self.port, 7, "kid")
        self.assertEqual(got["tokens"]["claude-sonnet-5-5"]["output"], 12)

    def test_p200_lanecost_ac2_a_plan_not_holding_the_card_gives_none(self):
        """p200.lanecost.ac2: lanecost.use of plan 8 for card kid, which pl_children lists only under plan 7, gives
        None; plan 7 itself still gives the card's usage."""
        self.add_card(7, "kid", "s1~kid")
        self.add_output("s1~kid", "msg_k1", 5)
        self.assertIsNotNone(lanecost.use(self.port, 7, "kid"))
        self.assertIsNone(lanecost.use(self.port, 8, "kid"))

    def add_card_at(self, plan, name, sid, at):
        """A card of a plan under lane key sid, opened at time at."""
        add = ("INSERT INTO pl_children (uid, plan_id, name, unit, state, round, sid, model, goal, ac, at) "
               "VALUES (?, ?, ?, 'home', 'running', 0, ?, '', '', '[]', ?)")
        self.port.write(lambda con, rec: con.execute(add, (f"{plan}-{name}-{at}", plan, name, sid, at)))

    def add_row(self, sid, message, tokens, at):
        """An output row and a tool call of a lane key at time at."""
        add = ("INSERT INTO pl_usage (sid, message_id, token_type, tokens, model, file, turn, at) "
               "VALUES (?, ?, 'output', ?, 'claude-sonnet-5-5', 'kid', 1, ?)")
        call = ("INSERT INTO act_tool_calls (sid, agent, tool, service, at, plan_id, uid) "
                "VALUES (?, '', 'Read', '', ?, 0, '')")

        def both(con, rec):
            con.execute(add, (sid, message, tokens, at))
            con.execute(call, (sid, at))
        self.port.write(both)

    def test_p271_lanecostplan_ac1_two_plans_of_one_lane_name_count_only_their_own(self):
        """p271.lanecostplan.ac1: plans 7 and 8 both ran lane s1~kid; each gets only its own window's tokens and
        calls."""
        self.add_card_at(7, "kid", "s1~kid", 100)
        self.add_row("s1~kid", "m1", 5, 110)
        self.add_row("s1~kid", "m2", 6, 120)
        self.add_card_at(8, "kid", "s1~kid", 200)
        self.add_row("s1~kid", "m3", 40, 210)
        first = lanecost.use(self.port, 7, "kid")
        second = lanecost.use(self.port, 8, "kid")
        self.assertEqual(first["tokens"]["claude-sonnet-5-5"]["output"], 11)
        self.assertEqual(first["toolCalls"], 2)
        self.assertEqual(second["tokens"]["claude-sonnet-5-5"]["output"], 40)
        self.assertEqual(second["toolCalls"], 1)

    def test_p271_lanecostplan_ac2_a_lane_key_opened_once_counts_all_its_rows(self):
        """p271.lanecostplan.ac2: a key opened by one plan counts all its rows, even ones before its opening."""
        self.add_card_at(7, "kid", "s1~kid", 100)
        self.add_row("s1~kid", "m1", 5, 50)
        self.add_row("s1~kid", "m2", 6, 500)
        got = lanecost.use(self.port, 7, "kid")
        self.assertEqual(got["tokens"]["claude-sonnet-5-5"]["output"], 11)
        self.assertEqual(got["toolCalls"], 2)

    def test_p271_lanecostplan_ac3_a_plan_with_no_row_in_its_window_gets_none(self):
        """p271.lanecostplan.ac3: plan 7's window holds no row (the rows are plan 8's), so it gets None."""
        self.add_card_at(7, "kid", "s1~kid", 100)
        self.add_card_at(8, "kid", "s1~kid", 200)
        self.add_row("s1~kid", "m3", 40, 210)
        self.assertIsNone(lanecost.use(self.port, 7, "kid"))
        self.assertIsNotNone(lanecost.use(self.port, 8, "kid"))


if __name__ == "__main__":
    unittest.main()
