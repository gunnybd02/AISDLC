"""s8.drill: one whole orchestra run through the real harness (its actions, its hook and its gate), with GitHub and
Google Drive faked: the plan names a haiku child; one Approve covers it; tickets locks the test and opens the issue;
the hook records the folders and the ticket from Drive's answers; spawn's create_session runs with no second form;
the child hands back; the doorbell alone checks and merges it; the hook sees the child's stop copy and closes the plan,
making the parent's own copy. A bug like the ticket-hash one of the Aegis live run fails here first."""
import base64
import json
import re
import time
import unittest
from pathlib import Path
from unittest import mock

from harness.assemble.engine.build import run_hook
from harness.assemble.engine.ports import LedgerPort
from harness.assemble.engine.runner import Act
from harness.mcp.actions.orchestra import Spawn, Started, Tickets
from harness.mcp.actions.orchestra_parent import Doorbell
from harness.utils.contracts import YES, ActionContext, Event, Verdict
from harness.utils.ledger import layout, store
from harness.utils.forge import fill
from harness.utils.orchestra import issues, talk
from harness.utils.plan import desk, render
from harness.utils.plan.approval import approvals
from harness.tests import tree
from harness.tests.e2e import copy_tree, git_repo
from harness.tests.utils.test_review import AC_TEST, CARD, CODE, URL, FakeGitHub, git

ROOT = "1DrillStoreFolder0001"
CREATE, SEARCH = "mcp__Google_Drive__create_file", "mcp__Google_Drive__search_files"
SESSION = "mcp__claude-code-remote__create_session"
WATCH = "mcp__claude-code-remote__subscribe_pr_activity"


TIER = "flow"


class GitHub(FakeGitHub):
    """The review's fake GitHub, and issues: each POST to an issues path opens the next issue number."""

    def __call__(self, method, path, fields=None):
        if method == "POST" and path.endswith("/issues"):
            return {"number": 41, "html_url": f"{URL}/issues/41"}
        if method == "POST" and path.endswith("/reviews"):  # an order, posted as a review on the draft
            return {"html_url": f"{URL}/pull/5#review"}
        return super().__call__(method, path, fields)


class DrillTest(unittest.TestCase):
    def setUp(self):
        env = mock.patch.dict("os.environ", {store.ENV: ROOT})
        env.start()
        self.addCleanup(env.stop)
        self.claude_dir = copy_tree(self)
        self.port = LedgerPort(self.claude_dir)
        self.origin = tree(self, {})
        git(self.origin, "init", "-q", "--bare")
        self.repo = git_repo(self, {"README.md": "r\n"})
        git(self.repo, "remote", "add", "origin", URL)
        git(self.repo, "config", f"url.{self.origin}.insteadOf", URL)
        git(self.repo, "push", "-q", "origin", "work")
        self.here = tree(self, {})  # the parent session's working folder: ticket files and copies go there
        self.port.touch_session("s1")
        self.said = []
        self.gh = GitHub(self.repo, comments=self.said)
        self.units = {"probe": {"repo": URL, "path": ".", "base": "work", "verify": ["{python}", "{test}"]}}
        self.ctx = ActionContext({"plans": self.port, "ledger": self.port, "session": lambda: "s1", "github": self.gh,
                                  "units": lambda: self.units, "verify_command": lambda: ["{python}", "{test}"],
                                  "limits": lambda: {"children": 3, "rounds": 3}, "store": lambda: ROOT})

    def hook(self, tool, given, answer, kind="PostToolUse"):
        """The hook's Act on one tool call and its answer; its notes."""
        return Act(self.port).run(Event(kind, tool, given, "s1", str(self.here), answer), {}, Verdict("allow"))

    def sent(self, given, kind="PreToolUse", response=None):
        """The whole hook (run_hook) on a create_session call the model sends; its hookSpecificOutput."""
        payload = {"hook_event_name": kind, "tool_name": SESSION, "tool_input": given, "session_id": "s1",
                   "cwd": str(self.here), **({"tool_response": response} if response is not None else {})}
        out = run_hook(json.dumps(payload), self.claude_dir)
        return json.loads(out)["hookSpecificOutput"] if out else {}

    def folder(self, name, parent, made):
        """Drive makes a folder of the project tree; the hook keeps its id."""
        self.hook(CREATE, {"title": name, "parentId": parent, "contentMimeType": store.FOLDER_MIME},
                  {"id": made, "title": name, "parentId": parent, "mimeType": store.FOLDER_MIME})
        return made

    def hand_back(self):
        """The child's branch: its code over the start commit, then its handback comment naming its signal commit."""
        child = tree(self, {})
        git(child, "clone", "-q", str(self.origin), ".")
        git(child, "config", "user.name", "c")
        git(child, "config", "user.email", "c@c")
        git(child, "switch", "-q", f"orch/p{self.plan}/hello")
        (child / "orch-probe").mkdir(exist_ok=True)
        (child / "orch-probe" / "hello.py").write_text(CODE, encoding="utf-8")
        (child / "orch-probe" / "test_hello_ac.py").write_text(AC_TEST, encoding="utf-8")
        git(child, "add", "-A")
        git(child, "commit", "-q", "-m", "work")
        git(child, "commit", "--allow-empty", "-q", "-m", "receipt")
        git(child, "push", "-q", "origin", f"orch/p{self.plan}/hello")
        meta = {"child": "hello", "plan": self.plan, "from": talk.CHILD, "sha": git(child, "rev-parse", "HEAD").strip()}
        receipt = {"name": "hello", "parent": "s1", "at": int(time.time() * 1000), "verify": "ok", "uncommitted": [],
                   "refused": [], "behaviours": {f"p{self.plan}.hello.ac1": {
                       "what": "AC1: x", "status": "active", "tests": ["orch-probe/test_hello_ac.py"]}}}
        self.said.append({"id": 900, "html_url": f"{URL}/pull/5#issuecomment-900", "body": talk.body_of(
            "handback", meta, ["Changed: hello", talk.receipt_text(receipt)])})

    def test_one_approve_drives_a_whole_run(self):
        card = {**CARD, "ac": CARD["ac"][:1], "tests": ["orch-probe/test_hello_ac.py"], "model": "haiku"}
        items = {**desk.normalize(desk.clean({"title": "Greet people", "what": ["w"], "files": ["orch-probe/hello.py"],
                                              "repos": {"probe": {"url": URL, "path": ".", "base": "work",
                                                                  "verify": ["{python}", "{test}"]}},
                                              "children": [card]})), "root": str(self.repo)}
        self.assertIn("| model: haiku |", render.block(items))  # the form shows the model the Approve covers
        _, _, q = self.port.present(items, sid="s1")
        approvals(self.port, "s1", {q: YES})
        self.plan = self.port.ticket("s1")["plan"]["id"]

        words = Tickets().run(self.ctx, {"into": str(self.here)})  # one call: issue, ticket file
        self.assertTrue(words.startswith("First watch the control pull request"), words)  # p104 AC2
        self.assertNotIn("Locked", words)
        self.assertIn("hello: issue #41", words)
        parent = ROOT
        for i, name in enumerate(layout.run_path(self.port.ticket("s1")["plan"], "hello")):
            parent = self.folder(name, parent, f"1DrillFolder{i:06d}x")
        made = self.port.ticket("s1")[issues.ISSUES]["files"]["hello"]
        body = base64.b64encode(Path(made["path"]).read_bytes()).decode()  # Drive's app fills the reference in
        notes = self.hook(CREATE, {"title": "ticket.csv", "parentId": parent, "base64Content": body},
                          {"id": "1DrillTicketFile01", "title": "ticket.csv", "parentId": parent})
        self.assertIn(f"The store holds the ticket file {made['title']} as ticket.csv", " ".join(notes))

        text = Spawn().run(self.ctx, {"name": "hello"})
        self.assertIn("It opens on haiku (claude-haiku-5-5), approved with the plan: no form is asked.", text)
        short = json.loads(text[text.index("\n{") + 1:])  # the model sends only the title and the fill tag
        self.assertRegex(short["prompt"], fill.TAG)
        gate = self.sent(short)  # the real hook: the kept call is judged and given as updatedInput
        self.assertEqual(gate["permissionDecision"], "allow", gate)  # no second form for the approved model
        call = gate["updatedInput"]
        self.assertEqual((call["model"], call["title"]), ("claude-haiku-5-5", short["title"]))
        self.assertTrue(call["prompt"].startswith('You are child session "hello"'))
        self.hook(WATCH, {"owner": "o", "repo": "r", "pullNumber": 5}, "Subscribed to activity on o/r#5.")
        self.sent(short, "PostToolUse", '{"session_id": "session_01DrillChild0001"}')
        self.assertEqual(self.sent(short)["permissionDecision"], "deny")  # one tag, one session
        Started().run(self.ctx, {"name": "hello", "sid": "session_01DrillChild0001"})
        self.assertEqual(self.port.ticket("s1")["crew"]["hello"]["model"], "claude-haiku-5-5")

        self.hand_back()
        rung = Doorbell().run(self.ctx, {"shell": True})  # the shell door's autopilot: check, green, merged
        self.assertIn("Autopilot: Check of hello: Green", rung)
        self.assertTrue(self.gh.merged)
        self.assertIn("(stop, round 1) is posted as a review on its draft", rung)  # the harness posts the stop order

        stop = layout.short_name("child", "stop", int((time.time() + 120) * 1000), 3)
        notes = self.hook(SEARCH, {"query": f"parentId = '{parent}'"},
                          {"files": [{"id": "1DrillChildCopy01", "title": stop, "parentId": parent}]})
        self.assertTrue(notes[0].startswith("Verified in the store: hello's database"), notes)
        self.assertTrue(notes[-1].startswith("Autopilot: Plan "), notes)  # closed by the hook, no call of the model
        self.assertIn("is delivered", notes[-1])
        code = re.search(r"^  title: harness-fill:([0-9a-f]{12})$", notes[-1], re.M).group(1)  # the upload's tag
        self.assertTrue(fill.kept(self.port, code)["call"]["title"].startswith("parent-close-"))
        self.assertTrue(list((self.here / ".harness-export").glob("*plan-close*.db.xz")))
        self.assertNotEqual(self.port.ticket("s1")["state"], "open")


if __name__ == "__main__":
    unittest.main()
