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


if __name__ == "__main__":
    unittest.main()
