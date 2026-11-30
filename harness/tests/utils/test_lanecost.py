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


if __name__ == "__main__":
    unittest.main()
