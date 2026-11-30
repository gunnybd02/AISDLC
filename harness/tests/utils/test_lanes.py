"""Lanes (plan 195, utils/orchestra/lanes.py): a lane is a session of its own in the ledger, <parent>~<name>; the hook
judges and records a call of a subagent bound to a lane as the lane's session."""
import json
import unittest

from harness.assemble.engine.build import run_hook
from harness.assemble.engine.ports import LedgerPort
from harness.utils.orchestra import lanes
from harness.tests.e2e import copy_tree, git_repo

LANE = "s1~thanks"


class LaneKeyTest(unittest.TestCase):
    def test_a_lanes_key_and_its_parts(self):
        self.assertEqual(lanes.key("s1", "thanks"), LANE)
        self.assertEqual((lanes.is_lane(LANE), lanes.is_lane("s1"), lanes.is_lane("")), (True, False, False))
        self.assertEqual((lanes.parent_of(LANE), lanes.parent_of("s1")), ("s1", "s1"))
        self.assertEqual((lanes.name_of(LANE), lanes.name_of("s1")), ("thanks", ""))


class LaneFolderTest(unittest.TestCase):
    def test_a_lanes_folder_is_beside_the_clones_never_inside_one(self):
        """s4.lane.start: <work>/lanes/p<plan>-<name>; from inside a clone, beside that clone."""
        repo = git_repo(self, {"a.py": "X = 1\n"})
        self.assertEqual(lanes.folder_for(str(repo), 7, "hello"), repo.parent / "lanes" / "p7-hello")
        self.assertEqual(lanes.folder_for(str(repo.parent), 7, "hello"), repo.parent / "lanes" / "p7-hello")


class LaneRouteTest(unittest.TestCase):
    def setUp(self):
        self.claude_dir = copy_tree(self)
        self.repo = git_repo(self, {"a.py": "X = 1\n"})
        self.port = LedgerPort(self.claude_dir)
        self.port.touch_session("s1")

    def bind(self, name, agent):
        return self.port.write(lambda con, rec: lanes.bind(con, "s1", name, agent, 1))

    def hook(self, tool, given, agent=""):
        payload = {"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": given, "session_id": "s1",
                   "cwd": str(self.repo), **({"agent_id": agent} if agent else {})}
        out = run_hook(json.dumps(payload), self.claude_dir)
        return json.loads(out)["hookSpecificOutput"] if out else {}

    def rows(self, sql):
        return [tuple(r[k] for k in r.keys()) for r in self.port.rows(sql)]

    def test_a_subagent_is_bound_once_to_one_lane(self):
        self.assertEqual(self.bind("thanks", "a1"), LANE)
        self.assertEqual(self.bind("thanks", "a1"), LANE)  # again: the same binding
        with self.assertRaises(lanes.LaneError):
            self.bind("thanks", "a2")  # the lane has its agent
        with self.assertRaises(lanes.LaneError):
            self.bind("bow", "a1")  # the agent has its lane
        with self.assertRaises(lanes.LaneError):
            self.bind("bow", "")  # the main agent takes no lane
        self.assertEqual((lanes.bound(self.port, "s1", "a1"), lanes.bound(self.port, "s1", "a2")), (LANE, ""))
        self.assertEqual((lanes.agent_of(self.port, LANE), lanes.agent_of(self.port, "s1~bow")), ("a1", ""))

    def test_s1_lanes_routed_a_bound_subagents_call_is_the_lanes(self):
        """s1.lanes.routed: the parent's plan names a.py; its own write passes, the same write of the bound lane (which
        has no plan) is refused, and each row names the session it was judged for; an unbound subagent stays the
        parent's; a lane's call of the harness's tools marks the parent as the server's caller, never the lane."""
        self.port.present({"title": "parent plan", "files": ["a.py"], "root": str(self.repo)}, sid="s1")
        self.port.approve("s1", self.port.waiting()[0])
        self.bind("thanks", "a1")
        write = {"file_path": str(self.repo / "a.py"), "content": "X = 2\n"}
        self.assertNotEqual(self.hook("Write", write).get("permissionDecision"), "deny")  # the parent's plan holds it
        self.assertEqual(self.hook("Write", write, agent="a1").get("permissionDecision"), "deny")  # the lane has none
        self.assertNotEqual(self.hook("Write", write, agent="a9").get("permissionDecision"), "deny")  # unbound: parent's
        self.hook("mcp__harness__find", {"query": "plan"}, agent="a1")
        self.assertEqual(self.rows("SELECT sid, agent, tool FROM act_tool_calls ORDER BY rowid"),
                         [("s1", "", "Write"), (LANE, "a1", "Write"), ("s1", "a9", "Write"), (LANE, "a1", "find")])
        self.assertEqual(self.port.session(), "s1")
        self.assertEqual(self.rows(f"SELECT last_at FROM sessions WHERE sid = '{LANE}'"), [(0,)])

    def test_s2_lanes_stamp_a_lanes_run_call_carries_its_caller(self):
        """s2.lanes.stamp: the bound lane's call of the run tool gets its caller as updatedInput, over any the model
        wrote; the parent's call loses a caller it wrote; a call with none, or of another tool, is left as it is."""
        self.bind("thanks", "a1")
        status = {"block": "plan", "action": "plan_status", "args": {}}
        answer = self.hook(lanes.RUN, {**status, "caller": {"lane": "nod"}}, agent="a1")
        self.assertEqual(answer["updatedInput"], {**status, "caller": {"lane": "thanks"}})
        self.assertEqual(self.hook(lanes.RUN, {**status, "caller": {"lane": "thanks"}})["updatedInput"], status)
        self.assertNotIn("updatedInput", self.hook(lanes.RUN, status))
        self.assertNotIn("updatedInput", self.hook(lanes.RUN, status, agent="a9"))  # unbound: the parent's, as it is
        self.assertNotIn("updatedInput", self.hook("mcp__harness__find", {"query": "x", "caller": {}}, agent="a1"))


if __name__ == "__main__":
    unittest.main()
