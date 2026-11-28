"""The hook fills a kept call (assemble/engine/build.run_hook, hooks/io.with_input, utils/forge/fill.py): the model
sends a short call with a fill tag; the gate judges the kept call and Claude Code gets it as updatedInput; after it
ran, the tag and its session pass are used, and the tag is refused if it comes again."""
import json
import unittest

from harness.assemble.engine.build import run_hook
from harness.assemble.engine.ports import LedgerPort
from harness.assemble.engine.runner import Act
from harness.utils.contracts import Event, Verdict
from harness.utils.forge import fill, merges, sessions
from harness.tests.e2e import copy_tree, git_repo

TOOL = "mcp__claude-code-remote__create_session"
CALL = {"title": "Orchestra p7: api", "prompt": "the whole brief " * 400, "tags": ["orchestra", "orchestra:p7"],
        "source_url": "https://github.com/o/r"}


class FillHookTest(unittest.TestCase):
    def setUp(self):
        self.claude_dir = copy_tree(self)
        self.repo = git_repo(self, {"a.py": "X = 1\n"})
        self.port = LedgerPort(self.claude_dir)
        self.port.touch_session("s1")
        self.typed()

    def typed(self):
        """The turn the user typed: a request action is refused in a turn another session caused."""
        Act(self.port).run(Event("UserPromptSubmit", "", {"prompt": "go"}, "s1", str(self.repo)), {},
                           Verdict("allow"))

    def hook(self, given, kind="PreToolUse", response=None):
        payload = {"hook_event_name": kind, "tool_name": TOOL, "tool_input": given, "session_id": "s1",
                   "cwd": str(self.repo), **({"tool_response": response} if response is not None else {})}
        out = run_hook(json.dumps(payload), self.claude_dir)
        return json.loads(out)["hookSpecificOutput"] if out else {}

    def test_a_short_call_is_answered_with_the_kept_call(self):
        """s3.fill.hook: allow with the whole kept input; the gate judged the kept call (Sonnet: no pass needed)."""
        call = {**CALL, "model": sessions.DEFAULT_MODEL}
        tag = fill.keep(self.port, "s1", "create_session", call)
        answer = self.hook({"title": call["title"], "prompt": tag})
        self.assertEqual((answer["hookEventName"], answer["permissionDecision"]), ("PreToolUse", "allow"))
        self.assertEqual(answer["updatedInput"], call)
        self.assertEqual(self.hook({"title": "x", "prompt": "a brief", "model": sessions.DEFAULT_MODEL}), {})

    def test_the_gate_judges_the_kept_call_and_the_tag_is_used_once(self):
        """s3.fill.judged: a kept Haiku call with no pass is refused as session.no_pass (no input given); with the
        plan's pass it is filled; after it opened a session the pass and the tag are used; the tag again is
        fill.unknown."""
        call = {**CALL, "model": sessions.model_id("haiku")}
        tag = fill.keep(self.port, "s1", "create_session", call)
        short = {"title": call["title"], "prompt": tag}
        refused = self.hook(short)
        self.assertEqual(refused["permissionDecision"], "deny")
        self.assertIn("Open a session on claude-haiku-5-5", refused["permissionDecisionReason"])
        self.assertNotIn("updatedInput", refused)
        code = sessions.plan_pass(self.port, call)
        answer = self.hook(short)
        self.assertEqual((answer["permissionDecision"], answer["updatedInput"]), ("allow", call))
        self.hook(short, "PostToolUse", '{"session_id": "session_01FillChild0001"}')
        self.assertFalse(merges.held(self.port, code))  # the pass of the kept call is used
        again = self.hook(short)
        self.assertEqual(again["permissionDecision"], "deny")
        self.assertIn("a fill tag the harness cannot fill", again["permissionDecisionReason"])
        self.assertIn(tag, again["permissionDecisionReason"])
        self.assertNotIn("updatedInput", again)


if __name__ == "__main__":
    unittest.main()
