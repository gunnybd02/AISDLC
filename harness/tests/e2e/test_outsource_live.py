"""Live check of the outside lane: the real action calls the real models (Luna, DeepSeek) at the real endpoint, with the key
from an environment variable. It is skipped where no key is set, so CI and a fresh clone make no call. It costs a fraction
of a cent. HARNESS_LIVE_KEY_ENV names the variable (OPENROUTERKEY1 by default), HARNESS_LIVE_ENDPOINT the base URL."""
import json
import os
import unittest

from harness.assemble.engine.ports import LedgerPort
from harness.mcp.actions.orchestra_lane_outsource import LaneOutsource
from harness.tests import tree
from harness.tests.e2e import copy_tree
from harness.utils.contracts import ActionContext, ActionError
from harness.utils.plan import tickets

KEY_ENV = os.environ.get("HARNESS_LIVE_KEY_ENV", "OPENROUTERKEY1")
ENDPOINT = os.environ.get("HARNESS_LIVE_ENDPOINT", "https://openrouter.ai/api/v1")
MODELS = {"luna": "openai/gpt-6-luna", "deepseek": "deepseek/deepseek-v4-flash"}
TASK = "Read a.txt with read_file, then reply with only the secret word it holds."


@unittest.skipUnless(os.environ.get(KEY_ENV), f"{KEY_ENV} is not set: no live call is made")
class OutsideLiveTest(unittest.TestCase):
    def setUp(self):
        self.port = LedgerPort(copy_tree(self))
        self.port.touch_session("s1")
        self.folder = tree(self, {"a.txt": "The secret word is pelican.\n"})
        self.ctx = ActionContext({"plans": self.port, "ledger": self.port, "session": lambda: "s1"})
        entry = {"sid": "s1~hello", "state": "running", "lane": {"folder": str(self.folder)}}
        self.port.write(lambda con, rec: tickets.save(con, {**tickets.blank("s1"), "crew": {"hello": entry}}))

    def run_model(self, model):
        """The action on a model, as the parent calls it, with the key from the environment."""
        return LaneOutsource().run(self.ctx, {"name": "hello", "task": TASK, "endpoint": ENDPOINT, "model": model,
                                              "env": KEY_ENV, "maxSteps": 6})

    def test_s3_live_models_each_read_a_file_of_the_lane_and_answer_from_it(self):
        """s3.live.models: each model reads a.txt and answers with its secret word; the ledger holds the tool calls and the
        tokens under the lane; the key is in no answer and no row."""
        key = os.environ[KEY_ENV]
        for label, model in MODELS.items():
            with self.subTest(model=label):
                out = self.run_model(model)
                self.assertIn(f"Lane hello on {model}: done", out)
                self.assertIn("pelican", out.lower())
                self.assertNotIn(key, out)
        calls = self.port.rows("SELECT agent, tool FROM act_tool_calls")
        self.assertGreaterEqual(len(calls), len(MODELS))
        self.assertEqual({(c["agent"], c["tool"]) for c in calls}, {("hello", "read_file")})
        tokens = self.port.rows("SELECT token_type, SUM(tokens) AS n FROM pl_usage WHERE sid = 's1~hello' GROUP BY token_type")
        self.assertEqual({t["token_type"] for t in tokens}, {"input", "output"})
        self.assertTrue(all(t["n"] > 0 for t in tokens))
        every = json.dumps([self.port.rows(f"SELECT * FROM {t}") for t in ("act_tool_calls", "pl_spans", "pl_usage")])
        self.assertNotIn(key, every)

    def test_s3_live_a_wrong_model_id_is_refused_with_a_reason_that_says_so(self):
        """s3.live.refusal: the endpoint's own reason reaches the error; the key does not."""
        with self.assertRaises(ActionError) as caught:
            self.run_model("deepseek/not-a-model")
        text = str(caught.exception)
        self.assertIn("answered 400", text)
        self.assertIn("model", text.lower())
        self.assertNotIn(os.environ[KEY_ENV], text)


if __name__ == "__main__":
    unittest.main()
