"""orchestra.lane_outsource (mcp/actions/orchestra_lane_outsource.py): the parent runs an open lane's task on an outside
model through an endpoint, with a key from the vault; the ledger keeps the lane's calls."""
import os
import unittest
from unittest import mock

from harness.assemble.engine.ports import LedgerPort
from harness.mcp.actions.orchestra_lane_outsource import LaneOutsource
from harness.tests import tree
from harness.tests.e2e import copy_tree
from harness.tests.utils.test_outsource import KEY, Endpoint, answer, read_call, refusal
from harness.utils.contracts import ActionContext, ActionError
from harness.utils.orchestra import crew
from harness.utils.plan import tickets
from harness.utils.secret import vault

ENV = f"# use OPENROUTER_API_KEY: aisdk\nOPENROUTER_API_KEY={KEY}\n# use OTHER_KEY: sh\nOTHER_KEY=other-value-12345\n"


class LaneOutsourceTest(unittest.TestCase):
    def setUp(self):
        self.port = LedgerPort(copy_tree(self))
        self.port.touch_session("s1")
        vault.save(self.port.path.parent, "AISDLC", vault.parse(ENV))
        self.folder = tree(self, {"a.txt": "hello from the lane\n"})
        self.ctx = ActionContext({"plans": self.port, "ledger": self.port, "session": lambda: "s1"})
        self.args = {"name": "hello", "task": "read a.txt", "model": "openai/gpt-6-luna", "project": "AISDLC",
                     "key": "OPENROUTER_API_KEY"}

    def open_lane(self, state="running"):
        """Write the lane's crew entry into the parent's ticket, as orchestra.lane does."""
        entry = {"sid": "s1~hello", "state": state, "lane": {"folder": str(self.folder)}}
        self.port.write(lambda con, rec: tickets.save(con, {**tickets.blank("s1"), "crew": {"hello": entry}}))

    def serve(self, answers, forever=None):
        endpoint = Endpoint(answers, forever=forever)
        self.addCleanup(endpoint.close)
        return endpoint

    def test_s2_outsource_refuses_a_lane_not_open_a_missing_endpoint_and_a_key_the_vault_does_not_give(self):
        """s2.outsource.refuses: each missing piece is an ActionError with a reason, and no call is made."""
        endpoint = self.serve([])
        args = {**self.args, "endpoint": endpoint.url}
        with self.assertRaises(ActionError) as lane:
            LaneOutsource().run(self.ctx, args)
        self.assertIn("orchestra.lane first", str(lane.exception))
        self.open_lane()
        with self.assertRaises(ActionError) as missing:
            LaneOutsource().run(self.ctx, {**args, "endpoint": ""})
        self.assertIn("endpoint", str(missing.exception))
        with self.assertRaises(ActionError) as wrong:
            LaneOutsource().run(self.ctx, {**args, "key": "OTHER_KEY"})  # its use line names sh, not aisdk
        self.assertNotIn("other-value-12345", str(wrong.exception))
        self.assertEqual(endpoint.seen, [])

    def test_s2_outsource_action_runs_the_loop_and_answers_the_report(self):
        """s2.outsource.action: the report holds the stop, the answers, the tokens and the final text; the lane's call
        is in the ledger; the key is in no answer."""
        endpoint = self.serve([answer("m1", calls=[read_call("a.txt")]), answer("m2", f"it says hello, key {KEY}")])
        self.open_lane()
        out = LaneOutsource().run(self.ctx, {**self.args, "endpoint": endpoint.url})
        self.assertIn("done after 2 answer(s)", out)
        self.assertIn("it says hello", out)
        self.assertNotIn(KEY, out)
        calls = self.port.rows("SELECT sid, agent, tool FROM act_tool_calls")
        self.assertEqual([(r["sid"], r["agent"], r["tool"]) for r in calls], [("s1~hello", "hello", "read_file")])
        with self.assertRaises(ActionError) as ended:
            self.open_lane(crew.ACCEPTED)
            LaneOutsource().run(self.ctx, {**self.args, "endpoint": endpoint.url})
        self.assertIn("no open lane", str(ended.exception))

    def test_s2_words_an_answer_with_no_text_says_so_with_its_finish_reason_and_the_cap_says_cap(self):
        """s2.words.empty: empty names the finish reason and is not the cap's line; a cap keeps the cap's line."""
        self.open_lane()
        empty = LaneOutsource().run(self.ctx, {**self.args, "endpoint": self.serve([answer("m1", None, finish="length")]).url})
        self.assertIn("empty after 1 answer(s)", empty)
        self.assertIn("sent no text", empty)
        self.assertIn("length", empty)
        self.assertNotIn("cap", empty)
        loop = self.serve([], forever=answer("m", calls=[read_call("a.txt")]))
        capped = LaneOutsource().run(self.ctx, {**self.args, "endpoint": loop.url, "maxSteps": 2})
        self.assertIn("cap after 2 answer(s)", capped)
        self.assertIn("stopped at its cap", capped)

    def test_s2_words_a_refusal_of_the_endpoint_reaches_the_error_with_its_reason(self):
        """s2.words.refusal: the action's error holds the endpoint's status and message, and no key."""
        self.open_lane()
        wrong = self.serve([refusal(400, f"openai/nope is not a valid model ID, key {KEY}")])
        with self.assertRaises(ActionError) as caught:
            LaneOutsource().run(self.ctx, {**self.args, "endpoint": wrong.url, "model": "openai/nope"})
        self.assertIn("answered 400: openai/nope is not a valid model ID", str(caught.exception))
        self.assertNotIn(KEY, str(caught.exception))

    def test_s1_env_names_a_variable_whose_value_is_the_key_and_is_never_answered(self):
        """s1.env.key: with env the key is read from that variable, needs no vault key, and is in no answer."""
        endpoint = self.serve([answer("m1", f"done, key {KEY}")])
        self.open_lane()
        args = {k: v for k, v in self.args.items() if k not in ("project", "key")}
        with mock.patch.dict(os.environ, {"LANE_TEST_KEY": KEY}):
            out = LaneOutsource().run(self.ctx, {**args, "endpoint": endpoint.url, "env": "LANE_TEST_KEY"})
        self.assertIn("done after 1 answer(s)", out)
        self.assertNotIn(KEY, out)
        self.assertEqual(endpoint.seen[0]["auth"], f"Bearer {KEY}")

    def test_s1_env_unset_or_empty_is_refused_with_the_name_and_no_call_is_made(self):
        """s1.env.missing: an unset or empty variable is an ActionError naming it; no vault fallback, no call."""
        endpoint = self.serve([])
        self.open_lane()
        args = {k: v for k, v in self.args.items() if k not in ("project", "key")}
        for value in (None, ""):
            with mock.patch.dict(os.environ):
                os.environ.pop("LANE_TEST_KEY", None)
                if value is not None:
                    os.environ["LANE_TEST_KEY"] = value
                with self.assertRaises(ActionError) as e:
                    LaneOutsource().run(self.ctx, {**args, "endpoint": endpoint.url, "env": "LANE_TEST_KEY"})
            self.assertIn("LANE_TEST_KEY", str(e.exception))
        self.assertEqual(endpoint.seen, [])


if __name__ == "__main__":
    unittest.main()
