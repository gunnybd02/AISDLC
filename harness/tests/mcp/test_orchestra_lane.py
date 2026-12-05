"""orchestra.lane (plan 195, mcp/actions/orchestra_lane.py): the parent starts a lane of a plan in mode orchestra own:
its draft, its own clone, its ticket and crew entry, and the Agent call kept behind a fill tag, which the hook fills
and keeps as the lane's launch. A real origin, reached as https://github.com/o/r through git's insteadOf."""
import json
import unittest
from unittest import mock

from harness.assemble.engine.build import run_hook
from harness.assemble.engine.ports import LedgerPort
from harness.mcp.actions.orchestra_lane import Lane
from harness.utils.contracts import YES, ActionContext, ActionError
from harness.utils.context import layers
from harness.utils.forge import fill
from harness.utils.orchestra import lanebrief, lanes
from harness.utils.plan import desk
from harness.utils.plan.approval import approvals
from harness.tests import tree
from harness.tests.e2e import copy_tree, git_repo
from harness.tests.utils.test_review import CARD, UNITS, URL, FakeGitHub, git

OTHER = {**CARD, "name": "bye", "goal": "Add a bye module", "change": ["orch-probe/bye.py"]}


class LaneStartTest(unittest.TestCase):
    def setUp(self):
        self.claude_dir = copy_tree(self)
        self.port = LedgerPort(self.claude_dir)
        self.origin = tree(self, {})
        git(self.origin, "init", "-q", "--bare")
        self.repo = git_repo(self, {"README.md": "r\n"})
        git(self.repo, "remote", "add", "origin", URL)
        git(self.repo, "config", f"url.{self.origin}.insteadOf", URL)
        git(self.repo, "push", "-q", "origin", "work")
        self.work = tree(self, {})  # the session's working folder: the lanes folder is made there
        self.port.touch_session("s1")
        self.gh = FakeGitHub(self.repo)

    def approve(self, cards, orchestra):
        items = {**desk.normalize(desk.clean({"title": "Greet people", "what": ["w"], "files": ["notes.md"],
                                              "children": cards, "orchestra": orchestra})), "root": str(self.repo)}
        _, _, q = self.port.present(items, sid="s1")
        approvals(self.port, "s1", {q: YES})
        return self.port.ticket("s1")["plan"]["id"]

    def lane(self, name):
        ctx = ActionContext({"plans": self.port, "session": lambda: "s1", "units": lambda: UNITS, "github": self.gh,
                             "limits": lambda: {"children": 3, "rounds": 3}})
        return Lane().run(ctx, {"name": name, "into": str(self.work)})

    def test_p256_lanefeat_ac2_lane_takes_path_and_a_card_with_features_gets_the_part(self):
        """p256.lanefeat.ac2: lane takes path (else HARNESS_CONTEXT); a card with no features gets no such part; a
        feature the map lacks is named (p256.lanefeat.ac1, ac3 through the action)."""
        context = tree(self, {"repos.yaml": f"r:\n  url: {URL}\n", "r/semantic.yaml": (
            f"repo: {URL}\nmodules:\n  m:\n    features:\n      greet:\n        does: says hello\n"
            "        why: people like it\n        ac: [a name is greeted]\n        code: [src/greet.py]\n"
            "        tests: []\n")})
        plan = self.approve([{**CARD, "features": ["greet", "nope"]}, OTHER], {"mode": "own", "atOnce": 2})
        ctx = ActionContext({"plans": self.port, "session": lambda: "s1", "units": lambda: UNITS, "github": self.gh,
                             "limits": lambda: {"children": 3, "rounds": 3}})
        with mock.patch("harness.mcp.actions.orchestra_lane.source_url", return_value=URL):  # git's insteadOf shows
            said = Lane().run(ctx, {"name": "hello", "into": str(self.work), "path": str(context)})  # a local path
        short = json.loads(said[said.index("\n{") + 1:])
        prompt = fill.kept(self.port, fill.TAG.match(short["prompt"]).group("code"))["call"]["prompt"]
        for part in ("greet: says hello", "why: people like it", "ac: a name is greeted",
                     layers.before_handback(str(context)),
                     "nope: not in the map of r; work from your card's paths."):
            self.assertIn(part, prompt)
        said = self.lane("bye")  # no features: no part, whatever the path
        short = json.loads(said[said.index("\n{") + 1:])
        prompt = fill.kept(self.port, fill.TAG.match(short["prompt"]).group("code"))["call"]["prompt"]
        self.assertNotIn("Your features", prompt)
        self.assertIn(f"plan {plan}", prompt)

    def prompt_of(self, said):
        short = json.loads(said[said.index("\n{") + 1:])
        return fill.kept(self.port, fill.TAG.match(short["prompt"]).group("code"))["call"]["prompt"]

    def test_p262_lanepath_ac1_ac2_ac3_the_lane_brief_names_the_folder_in_its_impact_call(self):
        """p262.lanepath.ac1: a lane given path (or HARNESS_CONTEXT) names run('context', 'impact', {"path": folder});
        ac2: a child's brief from spawn keeps the call with no path; ac3: a lane with no folder keeps it with none."""
        context = tree(self, {"repos.yaml": f"r:\n  url: {URL}\n", "r/semantic.yaml": (
            f"repo: {URL}\nmodules:\n  m:\n    features:\n      greet:\n        does: says hello\n"
            "        why: w\n        ac: [a]\n        code: [src/greet.py]\n        tests: []\n")})
        self.approve([{**CARD, "features": ["greet"]}], {"mode": "own", "atOnce": 2})
        ctx = ActionContext({"plans": self.port, "session": lambda: "s1", "units": lambda: UNITS, "github": self.gh,
                             "limits": lambda: {"children": 3, "rounds": 3}})
        call = "run('context', 'impact', " + json.dumps({"path": str(context)}) + ")"
        with mock.patch("harness.mcp.actions.orchestra_lane.source_url", return_value=URL):
            with mock.patch.dict("os.environ", {"HARNESS_CONTEXT": ""}):
                said = Lane().run(ctx, {"name": "hello", "into": str(self.work), "path": str(context)})
                self.assertIn(call, self.prompt_of(said))
            with mock.patch.dict("os.environ", {"HARNESS_CONTEXT": str(context)}):
                said = Lane().run(ctx, {"name": "hello", "into": str(self.work)})
                self.assertIn(call, self.prompt_of(said))
            with mock.patch.dict("os.environ", {"HARNESS_CONTEXT": ""}):
                said = Lane().run(ctx, {"name": "hello", "into": str(self.work)})
                self.assertIn("run('context', 'impact', {})", self.prompt_of(said))
        self.assertIn("run('context', 'impact', {})", layers.brief_lines("", URL, "", ["x"])[-1])  # spawn's call

    def test_s4_lane_start_opens_the_draft_the_folder_and_the_ticket_and_keeps_the_agent_call(self):
        """s4.lane.start: in mode own with one lane at once, lane makes the draft, the lane's clone (origin as the
        unit's clone's), its ticket and its running crew entry, and answers the short Agent call; the hook fills it
        with the brief and the card's model and keeps the launch; a second lane past atOnce is refused."""
        plan = self.approve([CARD, OTHER], {"mode": "own", "atOnce": 1})
        said = self.lane("hello")
        short = json.loads(said[said.index("\n{") + 1:])
        row = fill.kept(self.port, fill.TAG.match(short["prompt"]).group("code"))
        self.assertEqual((row["tool"], row["sid"]), ("Agent", "s1"))
        kept = row["call"]
        self.assertEqual({k: kept[k] for k in ("subagent_type", "model", "run_in_background")},
                         {"subagent_type": "general-purpose", "model": "sonnet", "run_in_background": True})
        self.assertEqual(lanebrief.parse(kept["prompt"]), {"name": "hello", "plan": plan})
        folder = self.work / "lanes" / f"p{plan}-hello"
        self.assertEqual(git(folder, "remote", "get-url", "origin").strip(),  # where the unit's clone pushes
                         git(self.repo, "remote", "get-url", "origin").strip())
        entry = self.port.ticket("s1")["crew"]["hello"]
        self.assertEqual((entry["sid"], entry["state"], entry["lane"]), ("s1~hello", "running", {"folder": str(folder)}))
        role = self.port.ticket("s1~hello")["child"]
        self.assertEqual((role["branch"], role["record"]["pr"]["number"], role["lane"]["folder"]),
                         (f"orch/p{plan}/hello", 5, str(folder)))
        self.assertIn(f"orch/p{plan}/hello", git(self.origin, "branch"))  # the draft's start commit is on origin
        with self.assertRaises(ActionError) as caught:
            self.lane("bye")
        self.assertIn("1 lanes run already", str(caught.exception))
        self.assertIn("Lane hello of plan", self.lane("hello"))  # asked again: kept as it is, its call given again
        payload = {"hook_event_name": "PreToolUse", "tool_name": "Agent", "tool_input": short, "session_id": "s1",
                   "cwd": str(self.work), "tool_use_id": "toolu_lane1"}
        out = json.loads(run_hook(json.dumps(payload), self.claude_dir))["hookSpecificOutput"]
        self.assertEqual(out["updatedInput"]["prompt"], kept["prompt"])
        self.assertTrue(lanes.is_launched(self.port, "s1~hello"))
        self.assertFalse(lanes.is_launched(self.port, "s1~bye"))

    def test_s4_lane_start_is_refused_in_mode_session_and_for_the_homes_agent_files(self):
        """s4.lane.start: a plan in mode session starts no lane; a card of the home's agent files is refused."""
        self.approve([CARD], {"mode": "session"})
        with self.assertRaises(ActionError) as caught:
            self.lane("hello")
        self.assertIn("orchestra session", str(caught.exception))
        LaneStartTest.setUp(self)
        self.approve([{**CARD, "change": [".claude/settings.json"]}], {"mode": "own"})
        with self.assertRaises(ActionError) as caught:
            self.lane("hello")
        self.assertIn("agent files", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
