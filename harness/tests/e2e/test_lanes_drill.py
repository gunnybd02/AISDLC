"""s7.lanes.drill (plan 195): one whole plan in mode orchestra own, through the real hook (run_hook) and the real run
tool of the MCP server, with GitHub faked and a real origin: the parent starts two lanes, each subagent takes its lane
(the hook binds it), writes its card's code and tests in its own clone (another lane's file is refused to it),
registers its tests, verifies, commits, pushes and hands back; the parent checks and accepts each, and the close
delivers the plan and removes the lanes' clones. Every row a lane leaves names its own key and agent."""
import json
import re
import unittest

from harness.assemble.engine.build import run_hook
from harness.assemble.engine.ports import LedgerPort
from harness.assemble.engine.wire_mcp import action_table, items_of, ports_of
from harness.mcp.tools.run import Run
from harness.utils.contracts import YES
from harness.utils.git.github import GitHubError
from harness.utils.orchestra import lanes
from harness.utils.plan import desk, tickets
from harness.utils.plan.approval import approvals
from harness.tests import CODE_DIR, tree
from harness.tests.e2e import copy_tree, git_repo
from harness.tests.utils.test_review import CARD, CODE, TEST, UNITS, URL, git

BYE = {**CARD, "name": "bye", "goal": "Add a bye module that says goodbye to a person by name",
       "ac": ["bye('Ann') returns 'Bye, Ann'"], "change": ["orch-probe/bye.py"], "tests": ["orch-probe/test_bye.py"]}
BYE_CODE = "def bye(name):\n    return f'Bye, {name}'\n"
BYE_TEST = ("import unittest\nfrom bye import bye\n\nclass T(unittest.TestCase):\n    def test_ac1(self):\n"
            "        self.assertEqual(bye('Ann'), 'Bye, Ann')\n")


class TwoDrafts:
    """GitHub REST as the orchestra calls it, for several draft pull requests of one repository: comments per pull
    request, no CI, and a merge that merges the head into the base on the real origin (through the parent's clone)."""

    def __init__(self, repo):
        self.repo, self.prs, self.comments, self.calls = repo, {}, {}, []

    def tip(self, ref):
        return git(self.repo, "ls-remote", "origin", f"refs/heads/{ref}").split("\t")[0]

    def merge(self, pr):
        git(self.repo, "fetch", "-q", "origin", pr["head"], pr["base"])
        git(self.repo, "switch", "-q", "--detach", f"origin/{pr['base']}")
        git(self.repo, "merge", "-q", "--no-ff", "-m", "merge", f"origin/{pr['head']}")
        git(self.repo, "push", "-q", "origin", f"HEAD:refs/heads/{pr['base']}")
        sha = git(self.repo, "rev-parse", "HEAD").strip()
        git(self.repo, "switch", "-q", pr["base"])
        git(self.repo, "reset", "-q", "--hard", sha)
        pr["merged"] = True
        return sha

    def __call__(self, method, path, fields=None):
        self.calls.append((method, path))
        found = re.search(r"/(?:issues|pulls)/(\d+)", path)
        n = int(found.group(1)) if found else 0
        if "/check-runs" in path:
            return {"check_runs": []}
        if path.endswith("/status"):
            return {"state": "pending", "statuses": [], "total_count": 0}
        if "/contents/" in path:
            raise GitHubError("gh: Not Found (HTTP 404)")  # no workflow file: no CI
        if "/comments" in path:
            if method == "GET":
                return list(self.comments.get(n, []))
            made = {"id": 900 + len(self.calls), "html_url": f"{URL}/pull/{n}#c{len(self.calls)}", "body": fields["body"]}
            self.comments.setdefault(n, []).append(made)
            return made
        if method == "POST" and path.endswith("/pulls"):
            n = 5 + len(self.prs)
            self.prs[n] = {"head": fields["head"], "base": fields["base"], "draft": True, "merged": False}
            return {"number": n, "html_url": f"{URL}/pull/{n}", "node_id": f"PR_{n}"}
        if path == "graphql" or "ready_for_review" in path:
            for pr in self.prs.values():
                pr["draft"] = False
            return {"data": {"markPullRequestReadyForReview": {"pullRequest": {"isDraft": False}}}}
        if method in ("POST", "PATCH"):
            return {"html_url": f"{URL}/pull/{n}"}
        pr = self.prs[n]
        if method == "PUT":
            return {"sha": self.merge(pr)}
        return {"head": {"sha": self.tip(pr["head"])}, "base": {"ref": pr["base"]}, "draft": pr["draft"],
                "merged": pr["merged"], "mergeable": True, "title": f"pr {n}"}


class LanesDrillTest(unittest.TestCase):
    def setUp(self):
        self.claude_dir = copy_tree(self)
        self.port = LedgerPort(self.claude_dir)
        origin = tree(self, {})
        git(origin, "init", "-q", "--bare")
        self.repo = git_repo(self, {"README.md": "r\n"})
        git(self.repo, "remote", "add", "origin", URL)
        git(self.repo, "config", f"url.{origin}.insteadOf", URL)
        git(self.repo, "push", "-q", "origin", "work")
        self.origin, self.work = origin, tree(self, {})
        self.port.touch_session("s1")
        items = {**desk.normalize(desk.clean({"title": "Greet and part", "what": ["w"], "files": ["notes.md"],
                                              "children": [CARD, BYE], "orchestra": {"mode": "own", "atOnce": 2}})),
                 "root": str(self.repo)}
        _, _, q = self.port.present(items, sid="s1")
        approvals(self.port, "s1", {q: YES})
        self.plan = self.port.ticket("s1")["plan"]["id"]
        self.gh = TwoDrafts(self.repo)
        harness_items = items_of(self.claude_dir)
        ports = {**ports_of(harness_items, self.claude_dir), "github": self.gh, "units": lambda: UNITS,
                 "store": lambda: ""}
        self.server = Run(action_table(harness_items, CODE_DIR), ports)
        self.n = 0

    def hook(self, tool, given, agent=""):
        """The hook before a call; its hookSpecificOutput."""
        self.n += 1
        payload = {"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": given, "session_id": "s1",
                   "cwd": str(self.work), "tool_use_id": f"toolu_{self.n}", **({"agent_id": agent} if agent else {})}
        out = run_hook(json.dumps(payload), self.claude_dir)
        return json.loads(out)["hookSpecificOutput"] if out else {}

    def run_call(self, agent, block, action, args):
        """A call of the run tool as Claude Code makes it: the hook first, whose updatedInput the server gets."""
        given = {"block": block, "action": action, "args": args}
        seen = self.hook(lanes.RUN, given, agent)
        self.assertNotEqual(seen.get("permissionDecision"), "deny", seen)
        result = self.server.call(seen.get("updatedInput", given))
        self.assertFalse(result.is_error, f"{block}.{action}: {result.text}")
        return result.text

    def write(self, agent, path, text, allowed=True):
        """A Write of a subagent: judged by the hook, then made when it is allowed."""
        seen = self.hook("Write", {"file_path": str(path), "content": text}, agent)
        if not allowed:
            self.assertEqual(seen.get("permissionDecision"), "deny", f"{path} should be refused")
            return
        self.assertNotEqual(seen.get("permissionDecision"), "deny", seen)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def start(self, name):
        """The parent's lane call and its Agent call; the lane's folder."""
        said = self.run_call("", "orchestra", "lane", {"name": name, "into": str(self.work)})
        self.assertEqual(self.hook("Agent", json.loads(said[said.index("\n{") + 1:]))["permissionDecision"], "allow")
        return self.work / "lanes" / f"p{self.plan}-{name}"

    def lane_work(self, agent, name, files, acs):
        """A lane from its take to its handback."""
        folder = lanes.folder_of(self.port, lanes.key("s1", name)) or str(self.work / "lanes" / f"p{self.plan}-{name}")
        self.write(agent, self.work / "lanes" / f"p{self.plan}-{name}" / "orch-probe" / "x.py", "x\n", allowed=False)
        self.assertIn("is open", self.run_call(agent, "orchestra", "take", {"lane": name}))
        card_plan = self.port.approved(lanes.key("s1", name))
        self.assertEqual(card_plan["root"], folder)
        for path, text in files.items():
            self.write(agent, self.work / "lanes" / f"p{self.plan}-{name}" / path, text)
        for n, test in acs:
            self.run_call(agent, "plan", "test_add", {"file": test, "behavior": f"p{self.plan}.{name}.ac{n}",
                                                      "what": f"AC{n}: proved"})
        self.assertIn("verify passed", self.run_call(agent, "verify", "run", {"plan": card_plan["plan_id"]}))
        self.run_call(agent, "plan", "step_done", {"message": f"Add the {name} module"})
        self.run_call(agent, "orchestra", "push", {})
        self.assertIn("Handback posted", self.run_call(agent, "orchestra", "handback", {
            "changed": [f"the {name} module"], "checked": ["its AC tests pass"], "notChecked": [], "risks": [],
            "testsChanged": []}))

    def test_s7_lanes_drill_two_lanes_from_take_to_close(self):
        """s7.lanes.drill: two lanes at once, each under its own card plan in its own clone, checked, accepted and
        closed by the parent."""
        hello, bye = self.start("hello"), self.start("bye")
        self.write("a1", bye / "orch-probe" / "bye.py", BYE_CODE, allowed=False)  # not bound yet: no plan of its own
        self.lane_work("a1", "hello", {"orch-probe/hello.py": CODE, "orch-probe/test_hello.py": TEST},
                       [(1, "orch-probe/test_hello.py"), (2, "orch-probe/test_hello.py")])
        self.write("a1", bye / "orch-probe" / "bye.py", BYE_CODE, allowed=False)  # another lane's file
        self.write("a1", hello / "README.md", "changed\n", allowed=False)  # outside its card
        self.lane_work("a2", "bye", {"orch-probe/bye.py": BYE_CODE, "orch-probe/test_bye.py": BYE_TEST},
                       [(1, "orch-probe/test_bye.py")])
        for name in ("hello", "bye"):
            self.assertIn(f"Check of {name}: Green", self.run_call("", "orchestra", "check", {"name": name}))
            self.assertIn("accepted and merged", self.run_call("", "orchestra", "accept", {"name": name}))
            self.assertEqual(self.port.ticket(lanes.key("s1", name))["closeReason"], "delivered")
        merged = git(self.origin, "ls-tree", "-r", "--name-only", "work")
        self.assertIn("orch-probe/hello.py", merged)
        self.assertIn("orch-probe/bye.py", merged)
        self.port.write(lambda con, rec: tickets.save(con, {**self.port.ticket("s1"), "phase": "deliver"}))
        closed = self.run_call("", "orchestra", "close", {})
        self.assertIn("is delivered", closed)
        self.assertFalse(hello.exists() or bye.exists())
        rows = {(r["sid"], r["agent"]) for r in self.port.rows("SELECT DISTINCT sid, agent FROM act_tool_calls")}
        self.assertTrue({("s1~hello", "a1"), ("s1~bye", "a2"), ("s1", "")} <= rows, rows)
        before = self.port.rows("SELECT DISTINCT tool FROM act_tool_calls WHERE sid = 's1' AND agent <> ''")
        self.assertEqual([r["tool"] for r in before], ["Write"])  # only the refused writes before each take


if __name__ == "__main__":
    unittest.main()
