"""Lanes (plan 195, gear/translate/lane.py): what a subagent never does, judged by the hook's whole pipeline."""
import unittest

from harness.assemble.engine.build import build_runner
from harness.assemble.engine.wire_mcp import items_of
from harness.utils.contracts import Event
from harness.tests.e2e import copy_tree, git_repo

CLI = 'python3 "/root/.harness/anchor.py" cli verify'
DOOR = "python3 /root/.harness/anchor.py cli tool run plan plan_status '{}'"


class LaneGuardTest(unittest.TestCase):
    def setUp(self):
        self.claude_dir = copy_tree(self)
        self.repo = git_repo(self, {"a.py": "X = 1\n"})

    def judge(self, command, agent=""):
        runner = build_runner(self.claude_dir, items_of(self.claude_dir))
        event = Event("PreToolUse", "Bash", {"command": command}, "s1", str(self.repo), agent=agent)
        verdict = runner.run(event).verdict
        return verdict.decision, [f.kind for f in verdict.findings]

    def test_s2_lane_cli_a_subagent_never_runs_the_harness_cli(self):
        """s2.lane.cli: a subagent's shell line of the harness's CLI is refused, whatever its door; the parent's is not;
        a subagent's other shell lines are not."""
        for command in (CLI, DOOR):
            decision, kinds = self.judge(command, agent="a1")
            self.assertEqual(decision, "refuse", command)
            self.assertIn("lane.cli", kinds)
            self.assertNotIn("lane.cli", self.judge(command)[1])
        self.assertNotIn("lane.cli", self.judge("ls", agent="a1")[1])


if __name__ == "__main__":
    unittest.main()
