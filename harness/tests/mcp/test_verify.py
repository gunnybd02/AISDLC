"""The verify action (mcp/actions/verify.py) through utils/plan/verifybg.py: a file changed since a run started, or a
run that ended with no receipt, makes the next call start a new run."""
from __future__ import annotations

import time
import unittest
from unittest import mock

from harness.mcp.actions.verify import Run
from harness.tests import tree
from harness.tests.utils.test_verifybg import FILES, FakePort, finish, starter
from harness.utils.contracts import ActionContext
from harness.utils.plan import verifybg


class FreshRunTest(unittest.TestCase):
    def setUp(self):
        self.port = FakePort(tree(self, {}))
        self.ctx = ActionContext({"plans": self.port, "verify_command": lambda: [], "session": lambda: "s1"})
        self.addCleanup(lambda: verifybg.stop("pd-1", verifybg.state_of(self.port, "pd-1") or {}))

    def call(self, run, files: dict) -> str:
        with mock.patch.object(verifybg, "start", run), mock.patch.object(verifybg, "blobs", lambda plan: dict(files)), \
                mock.patch.object(verifybg, "WAIT", 0.2):
            return Run().run(self.ctx, {"plan": "pd-1"})

    def test_s1_verify_bg_fresh_a_changed_file_or_a_lost_run_starts_a_new_run(self):
        """s1.verify.bg-fresh: a file changed while a run goes on stops it and starts a new one; a run that ended with
        no receipt is said and started again; an old result is never given for new files."""
        calls: list = []
        self.assertIn("runs", self.call(starter(5, calls=calls), FILES))
        first = verifybg.RUNS["pd-1"]
        text = self.call(starter(5, calls=calls), {"a.py": "blob-2"})
        self.assertTrue(text.startswith("A file changed since the last run started"))
        self.assertEqual(len(calls), 2)
        self.assertIsNotNone(first.wait(timeout=10))  # the old run was stopped
        self.assertEqual(calls[1]["files"], {"a.py": "blob-2"})
        verifybg.stop("pd-1", verifybg.state_of(self.port, "pd-1"))
        lost = FakePort(tree(self, {}))
        self.port, self.ctx.ports["plans"] = lost, lost
        self.call(starter(0.1, calls=calls), FILES)
        finish()
        lost.kept = None  # the run ended and kept no receipt
        time.sleep(0.1)
        text = self.call(starter(5, calls=calls), FILES)
        self.assertTrue(text.startswith("The last run ended with no receipt"))
        self.assertEqual(len(calls), 4)


if __name__ == "__main__":
    unittest.main()
