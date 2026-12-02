"""The lookback block (plan 188): its actions are read actions and answer through utils/ledger (story, trace, notes,
cost); a call that names no plan is refused with the way."""
import unittest

from harness.mcp.actions import lookback
from harness.utils.contracts import READ, ActionContext, ActionError
from harness.tests.utils.test_story import StoryBase


class LookbackPlanTest(StoryBase):
    def ctx(self):
        return ActionContext({"ledger": self.port})

    def test_plan_tells_a_story_by_number_or_id_and_refuses_no_plan(self):
        self.assertEqual(lookback.Plan.effect, READ)
        self.assertIn('Plan 1 "Add the export door"', lookback.Plan().run(self.ctx(), {"plan": 1}))
        self.assertIn("read from the memory", lookback.Plan().run(self.ctx(), {"id": self.child_desk}))
        self.assertIn("is in neither this ledger nor the memory", lookback.Plan().run(self.ctx(), {"plan": 99}))
        self.assertIn("is in neither", lookback.Plan().run(self.ctx(), {"id": "pd-zzzzzzzz-000000"}))
        with self.assertRaisesRegex(ActionError, "name the plan"):
            lookback.Plan().run(self.ctx(), {})

    def test_s2_lookback_built_action_answers_in_one_read_call_and_says_an_unreadable_github(self):
        """s2.lookback.built-action (plan 230): run lookback built is a read action that answers the merged PRs in one
        call; a GitHub that cannot be read is said, not raised; a repo that is no GitHub one and a since that is no
        number are refused."""
        from harness.tests.utils.test_built import FakeGitHub, pr
        from harness.utils.git.github import GitHubError

        def broken(*args):
            raise GitHubError("gh answered 502")
        self.assertEqual(lookback.Built.effect, READ)
        ctx = ActionContext({"ledger": self.port, "github": FakeGitHub([pr(411)])})
        answer = lookback.Built().run(ctx, {"repo": "o/r", "since": 400})
        self.assertIn("### #411 (2026-12-02, plan 229): Project report", answer)
        url = lookback.Built().run(ctx, {"repo": "https://github.com/o/r.git"})
        self.assertIn("What was built in o/r", url)
        said = lookback.Built().run(ActionContext({"ledger": self.port, "github": broken}), {"repo": "o/r"})
        self.assertIn("GitHub could not be read for o/r (gh answered 502)", said)
        with self.assertRaisesRegex(ActionError, "repo is owner/name or a GitHub URL"):
            lookback.Built().run(ctx, {"repo": "https://gitlab.com/o/r"})
        with self.assertRaisesRegex(ActionError, "since and last are numbers"):
            lookback.Built().run(ctx, {"repo": "o/r", "since": "x"})


if __name__ == "__main__":
    unittest.main()
