"""The fill gate (gear/translate/fill.py): a fill tag the hook could not fill never reaches a tool; it is refused by
the when row fill.unknown, through the real pipeline."""
import unittest

from harness.assemble.engine.build import build_runner
from harness.assemble.engine.wire_mcp import items_of
from harness.gear.decide.arbiter import Decide
from harness.gear.translate.fill import FillCalls
from harness.utils.contracts import Event
from harness.tests import CLAUDE_DIR
from harness.tests.e2e import copy_tree, git_repo

JUDGE = Decide.load(CLAUDE_DIR)
TOOL = "mcp__claude-code-remote__create_session"
TAG = "harness-fill:0123456789ab"


def found(tool, given, kind="PreToolUse"):
    """The findings of the real when rows for a call: FillCalls, then the matcher."""
    actions = FillCalls().translate(Event(kind, tool, given, "s1")).get("rule_actions", [])
    return [(f.kind, f.detail) for f in JUDGE.matched(actions)]


class FillGateTest(unittest.TestCase):
    def test_a_tag_that_reaches_the_gate_is_refused(self):
        """s2.fill.unknown: a tag still in a call at the gate (the hook could not fill it) is refused, for any tool;
        a call without a tag, and the PostToolUse, are not the gate's."""
        for tool in (TOOL, "mcp__Google_Drive__create_file", "Bash"):
            with self.subTest(tool=tool):
                self.assertEqual(found(tool, {"title": "x", "prompt": TAG}), [("fill.unknown", TAG)])
        self.assertEqual(found(TOOL, {"title": "x", "prompt": "a brief"}), [])
        self.assertEqual(found(TOOL, {"prompt": TAG}, kind="PostToolUse"), [])
        self.assertEqual(JUDGE.codes["fill.unknown"]["verdict"], "refuse")
        self.assertIn("orchestra spawn", JUDGE.codes["fill.unknown"]["why"])

    def test_the_real_pipeline_refuses_an_unknown_tag(self):
        """s2.fill.pipeline: the floor runs FillCalls for every event."""
        claude_dir = copy_tree(self)
        repo = git_repo(self, {"a.py": "X = 1\n"})
        runner = build_runner(claude_dir, items_of(claude_dir))
        verdict = runner.run(Event("PreToolUse", TOOL, {"title": "x", "prompt": TAG}, "s1", str(repo))).verdict
        self.assertEqual(verdict.decision, "refuse")
        self.assertIn(TAG, verdict.reason)


if __name__ == "__main__":
    unittest.main()
