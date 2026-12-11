"""Lanes (plan 195, utils/orchestra/lanes.py): a lane is a session of its own in the ledger, <parent>~<name>; the hook
judges and records a call of a subagent bound to a lane as the lane's session."""
import json
import unittest

from harness.assemble.engine.build import run_hook
from harness.assemble.engine.ports import LedgerPort
from harness.utils.orchestra import lanelife, lanes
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
        self.assertEqual(lanelife.folder_for(str(repo), 7, "hello"), repo.parent / "lanes" / "p7-hello")
        self.assertEqual(lanelife.folder_for(str(repo.parent), 7, "hello"), repo.parent / "lanes" / "p7-hello")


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


    def test_s5_lanes_stamp_the_code_tool_too_and_a_script_cannot_pose_as_a_lane(self):
        """s5.code.caller: a bound lane's call of the code tool carries its own caller over any the model wrote; the
        parent's call of it loses a caller it wrote; a call with none is left as it is."""
        self.bind("thanks", "a1")
        script = {"code": "print(1)", "groups": ["plan_read"]}
        answer = self.hook(lanes.CODE, {**script, "caller": {"lane": "nod"}}, agent="a1")
        self.assertEqual(answer["updatedInput"], {**script, "caller": {"lane": "thanks"}})
        self.assertEqual(self.hook(lanes.CODE, {**script, "caller": {"lane": "thanks"}})["updatedInput"], script)
        self.assertNotIn("updatedInput", self.hook(lanes.CODE, script))


class LaneTakeTest(unittest.TestCase):
    """A plan in mode own with one lane started and launched, on a real origin (test_review's scenario)."""

    def setUp(self):
        from harness.mcp.actions.orchestra_lane import Lane
        from harness.tests import tree
        from harness.tests.utils.test_review import CARD, UNITS, URL, FakeGitHub, git
        from harness.utils.contracts import YES, ActionContext
        from harness.utils.plan import desk
        from harness.utils.plan.approval import approvals
        self.claude_dir = copy_tree(self)
        self.port = LedgerPort(self.claude_dir)
        origin = tree(self, {})
        git(origin, "init", "-q", "--bare")
        self.repo = git_repo(self, {"README.md": "r\n"})
        git(self.repo, "remote", "add", "origin", URL)
        git(self.repo, "config", f"url.{origin}.insteadOf", URL)
        git(self.repo, "push", "-q", "origin", "work")
        self.port.touch_session("s1")
        items = {**desk.normalize(desk.clean({"title": "Greet people", "what": ["w"], "files": ["notes.md"],
                                              "children": [CARD], "orchestra": {"mode": "own"}})), "root": str(self.repo)}
        _, _, q = self.port.present(items, sid="s1")
        approvals(self.port, "s1", {q: YES})
        self.gh = FakeGitHub(self.repo)
        self.ctx = lambda sid: ActionContext({"plans": self.port, "session": lambda: sid, "units": lambda: UNITS,
                                              "github": self.gh, "limits": lambda: {"children": 3, "rounds": 3}})
        said = Lane().run(self.ctx("s1"), {"name": "hello", "into": str(tree(self, {}))})
        self.short = json.loads(said[said.index("\n{") + 1:])

    def hook(self, tool, given, agent=""):
        payload = {"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": given, "session_id": "s1",
                   "cwd": str(self.repo), "tool_use_id": "toolu_x", **({"agent_id": agent} if agent else {})}
        out = run_hook(json.dumps(payload), self.claude_dir)
        return json.loads(out)["hookSpecificOutput"] if out else {}

    def test_s5_lanes_take_binds_the_agent_once_and_opens_the_card_plan_in_the_lanes_folder(self):
        """s5.lanes.take: before its launch no agent takes the lane; after the parent's Agent call, the first take binds
        that agent (its call gets the caller) and the card plan opens in the lane's own clone; a second agent's take
        binds nothing and stays the parent's."""
        from harness.mcp.actions.orchestra import Take
        from harness.utils.contracts import ActionContext
        take = {"block": "orchestra", "action": "take", "args": {"lane": "hello"}}
        self.assertNotIn("updatedInput", self.hook(lanes.RUN, take, agent="a1"))  # not launched yet: no binding
        self.assertEqual(lanes.bound(self.port, "s1", "a1"), "")
        self.hook("Agent", self.short)  # the parent starts it
        answer = self.hook(lanes.RUN, take, agent="a1")
        self.assertEqual(answer["updatedInput"]["caller"], {"lane": "hello"})
        self.assertEqual(lanes.bound(self.port, "s1", "a1"), "s1~hello")
        said = Take().run(ActionContext({"plans": self.port, "session": lambda: "s1~hello", "github": self.gh}), {})
        folder = lanes.folder_of(self.port, "s1~hello")
        self.assertIn(f"It works in {folder}", said)
        self.assertEqual(self.port.approved("s1~hello")["root"], folder)
        self.assertNotIn("updatedInput", self.hook(lanes.RUN, take, agent="a2"))  # the lane has its agent
        self.assertEqual(lanes.bound(self.port, "s1", "a2"), "")

    def test_s2_take_script_a_subagents_code_call_that_takes_a_lane_by_a_literal_name_binds_it(self):
        """s2.take.script: after the parent's Agent call, a subagent's first code call that takes lane hello by a literal
        name binds it (its call gets the caller); a computed name, another function, another block and a second agent
        bind nothing."""
        def script(body):
            return {"code": "from hx import orchestra_write, plan_write\n" + body, "groups": ["orchestra_write"]}
        self.hook("Agent", self.short)
        for body in ("name = 'hello'\norchestra_write.take(lane=name)", "orchestra_write.push()",
                     "plan_write.take(lane='hello')", "orchestra_write.take('hello')"):
            self.assertNotIn("updatedInput", self.hook(lanes.CODE, script(body), agent="a1"), body)
            self.assertEqual(lanes.bound(self.port, "s1", "a1"), "", body)
        taking = script("print(orchestra_write.take(lane='hello'))")
        answer = self.hook(lanes.CODE, taking, agent="a1")
        self.assertEqual(answer["updatedInput"]["caller"], {"lane": "hello"})
        self.assertEqual(lanes.bound(self.port, "s1", "a1"), "s1~hello")
        self.assertNotIn("updatedInput", self.hook(lanes.CODE, taking, agent="a2"))  # the lane has its agent
        self.assertEqual(lanes.bound(self.port, "s1", "a2"), "")

    def reopen(self, draft):
        """Open lane hello again with its role under the given desk id, as the lane action of that plan does."""
        role = {**self.port.ticket("s1~hello")["child"], "draft": draft}
        self.port.write(lambda con, rec: lanelife.open_lane(con, "s1", role, 3, "claude-sonnet-5-5"))

    def test_s1_lanes_reopen_a_later_plans_lane_of_the_same_name_opens_afresh(self):
        """s1.lanes.reopen: a lane opened for another plan gets a fresh ticket, its earlier agent is no longer bound and
        its earlier launch no longer counts; after the new launch a new agent takes it, and the earlier agent's call
        stays the parent's."""
        from harness.utils.orchestra import orders
        take = {"block": "orchestra", "action": "take", "args": {"lane": "hello"}}
        self.hook("Agent", self.short)
        self.hook(lanes.RUN, take, agent="a1")
        orders.give(self.port, "s1", "hello", "fix", "AC2 fails.")  # a mark of the earlier plan's lane
        self.reopen("pd-next")
        held = self.port.ticket("s1~hello")
        self.assertEqual((held["child"]["draft"], orders.TAKEN in held), ("pd-next", False))
        self.assertEqual((lanes.bound(self.port, "s1", "a1"), lanes.agent_of(self.port, "s1~hello")), ("", ""))
        self.assertNotIn("updatedInput", self.hook(lanes.RUN, take, agent="a2"))  # not launched since the opening
        self.hook("Agent", self.short)  # the later plan's parent starts it
        self.assertEqual(self.hook(lanes.RUN, take, agent="a2")["updatedInput"]["caller"], {"lane": "hello"})
        self.assertEqual(lanes.bound(self.port, "s1", "a2"), "s1~hello")
        self.assertNotIn("updatedInput", self.hook(lanes.RUN, take, agent="a1"))

    def test_s1_lanes_keep_forgotten_a_lane_opened_again_in_its_plan_keeps_its_agent(self):
        """s1.lanes.keep-forgotten: a lane opened again for the same plan (a forgotten lane started again) keeps its
        ticket and its first agent: no opening is kept, and another agent's take after a new launch binds nothing."""
        take = {"block": "orchestra", "action": "take", "args": {"lane": "hello"}}
        self.hook("Agent", self.short)
        self.hook(lanes.RUN, take, agent="a1")
        before = self.port.ticket("s1~hello")
        self.reopen(before["child"]["draft"])
        self.assertEqual(self.port.ticket("s1~hello"), before)
        self.assertEqual(self.port.rows(f"SELECT COUNT(*) AS n FROM pl_notes WHERE kind = '{lanes.OPEN}'")[0]["n"], 1)
        self.hook("Agent", self.short)
        self.assertNotIn("updatedInput", self.hook(lanes.RUN, take, agent="a2"))
        self.assertEqual((lanes.agent_of(self.port, "s1~hello"), lanes.bound(self.port, "s1", "a2")), ("a1", ""))

    def test_s5_lanes_order_is_taken_in_the_lanes_ticket_and_sent_by_send_message(self):
        """s5.lanes.order: an order to a lane is no signed message: the lane's ticket takes it at once, so the lane
        that handed back may go on, and the answer names the SendMessage to its agent; a stop stops it."""
        from harness.utils.orchestra import orders
        self.hook("Agent", self.short)
        self.hook(lanes.RUN, {"block": "orchestra", "action": "take", "args": {"lane": "hello"}}, agent="a1")
        said = orders.give(self.port, "s1", "hello", "fix", "AC2 fails.")
        self.assertIn('SendMessage: {"to": "a1", "message": "Your handback was sent back: AC2 fails. Fix it', said)
        self.assertEqual(orders.wait_of({**self.port.ticket("s1~hello"), "handback": {"at": 1}}), "")
        self.assertIn("TaskStop", orders.give(self.port, "s1", "hello", "stop"))
        self.assertEqual(orders.wait_of(self.port.ticket("s1~hello")), "stopped")


if __name__ == "__main__":
    unittest.main()
