"""verifybg: a verify through the MCP door runs in a process of its own and answers at once; a short run still answers
its result in the same call; later calls answer running, then the result from the receipt the run kept."""
from __future__ import annotations

import json
import subprocess
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

from harness.tests import tree
from harness.utils.plan import verifybg

FILES = {"a.py": "blob-1"}


class FakePort:
    """The ledger port as verifybg reads it: one approved plan in force in session s1, and its newest receipt."""

    def __init__(self, home: Path) -> None:
        self.path = home / "state" / "harness.db"
        self.plan = {"id": "pd-1", "root": str(home), "files": ["a.py"], "tests": []}
        self.kept = None

    def approved_plan(self, plan_id: str):
        return self.plan if plan_id == "pd-1" else None

    def approved(self, sid: str):
        return self.plan if sid == "s1" else None

    def revision(self, plan_id: str):
        return {"sid": "s1"} if plan_id == "pd-1" else None

    def grants(self, plan) -> list:
        return []

    def receipt(self, plan):
        return self.kept


def starter(seconds: float, ok: bool = True, calls: list | None = None):
    """A run that sleeps the given seconds and keeps a receipt for the files it was started on (ok or red)."""
    def run(port, plan_id, sid, full, files, words=None):
        file = verifybg.state_file(port, plan_id)
        file.parent.mkdir(parents=True, exist_ok=True)
        log = file.with_suffix(".log")
        log.write_text("out\nthe last line of the run\n", encoding="utf-8")
        proc = subprocess.Popen([sys.executable, "-c", f"import time; time.sleep({seconds})"])
        verifybg.RUNS[plan_id] = proc
        state = {"pid": proc.pid, "started": time.time(), "files": files, "log": str(log), "sid": sid}
        file.write_text(json.dumps(state), encoding="utf-8")
        port.kept = {"ok": int(ok), "files": dict(files)}
        if calls is not None:
            calls.append(state)
        return state
    return run


def finish(plan_id: str = "pd-1") -> None:
    """Wait for the run started for the plan to end (it sleeps a short time)."""
    proc = verifybg.RUNS.get(plan_id)
    if proc is not None:
        proc.wait(timeout=30)


class BackgroundTest(unittest.TestCase):
    def setUp(self):
        self.port = FakePort(tree(self, {}))
        self.addCleanup(lambda: verifybg.stop("pd-1", verifybg.state_of(self.port, "pd-1") or {}))

    def ask(self, run, wait: float, files: dict = FILES) -> str:
        return verifybg.answer(self.port, "pd-1", "s1", wait=wait, starter=run, files_of=lambda plan: dict(files))

    def test_s1_verify_bg_start_a_long_run_answers_at_once_naming_the_call_again(self):
        """s1.verify.bg-start: a run longer than the wait goes on in its own process and the call answers at once,
        naming the call to make again; a run shorter than the wait answers its result in the same call; a plan no
        longer in force in its session is refused."""
        began = time.monotonic()
        text = self.ask(starter(5), wait=0.3)
        self.assertLess(time.monotonic() - began, 3)
        self.assertIn("verify runs for plan pd-1 in its own process", text)
        self.assertIn('call run("verify", "run", {"plan": "pd-1"}) again', text)
        self.assertIsNone(verifybg.RUNS["pd-1"].poll())  # still running after the answer
        verifybg.stop("pd-1", verifybg.state_of(self.port, "pd-1"))
        quick = FakePort(tree(self, {}))
        self.assertEqual(verifybg.answer(quick, "pd-1", "s1", wait=10, starter=starter(0.1),
                                         files_of=lambda plan: dict(FILES)), "verify passed for plan pd-1.")
        newer = {**self.port.plan, "id": "pd-0"}  # a newer plan is in force in the owner's session
        with mock.patch.object(self.port, "approved", lambda sid: newer), \
                self.assertRaisesRegex(ValueError, "not the plan in force of its session"):
            verifybg.answer(self.port, "pd-1", "s1", wait=0, starter=starter(0.1), files_of=lambda plan: dict(FILES))

    def test_s1_verify_bg_result_the_next_call_answers_running_then_the_kept_result(self):
        """s1.verify.bg-result: while the run lasts the call answers running; once it ended, the next call answers
        passed or failed from the receipt the run kept, with no new run; red gives the log's last lines."""
        calls: list = []
        self.assertIn("runs", self.ask(starter(1.0, calls=calls), wait=0.1))
        self.assertIn("runs", self.ask(starter(1.0, calls=calls), wait=0.1))
        self.assertEqual(len(calls), 1)  # the second call found the run going and started none
        finish()
        self.assertEqual(self.ask(starter(1.0, calls=calls), wait=0.1), "verify passed for plan pd-1.")
        self.assertEqual(len(calls), 1)
        red = FakePort(tree(self, {}))
        verifybg.answer(red, "pd-1", "s1", wait=0.1, starter=starter(0.2, ok=False), files_of=lambda plan: dict(FILES))
        finish()
        text = verifybg.answer(red, "pd-1", "s1", wait=0.1, starter=starter(9), files_of=lambda plan: dict(FILES))
        self.assertTrue(text.startswith("verify failed for plan pd-1."))
        self.assertIn("the last line of the run", text)

    def red_text(self, log: str) -> str:
        """The red answer of a run whose log is the given text."""
        port = FakePort(tree(self, {}))
        run = starter(0.1, ok=False)

        def with_log(*args, **kw):
            state = run(*args, **kw)
            Path(state["log"]).write_text(log, encoding="utf-8")
            return state
        verifybg.answer(port, "pd-1", "s1", wait=0.1, starter=with_log, files_of=lambda plan: dict(FILES))
        finish()
        return verifybg.answer(port, "pd-1", "s1", wait=0.1, starter=starter(9), files_of=lambda plan: dict(FILES))

    def test_p262_redverify_ac1_fail_and_error_lines_are_answered_with_first_error_line(self):
        """AC1: a red log's FAIL: and ERROR: lines are answered (at most 10), each with its first error line."""
        log = ("=" * 20 + "\nFAIL: test_a (m.C)\n" + "-" * 20 + "\nTraceback (most recent call last):\n"
               "  File x\nAssertionError: 1 != 2\n\nERROR: test_b (m.C)\nTraceback\nKeyError: 'k'\n")
        text = self.red_text(log)
        self.assertIn("FAIL: test_a (m.C)\n    AssertionError: 1 != 2", text)
        self.assertIn("ERROR: test_b (m.C)\n    KeyError: 'k'", text)
        many = "".join(f"FAIL: test_{n} (m.C)\nValueError: v{n}\n" for n in range(15)) + "Ran 15 tests\n" * 5
        text = self.red_text(many)
        self.assertEqual(text.count("FAIL: test_"), 10)
        self.assertNotIn("test_10", text)

    def test_p262_redverify_ac2_red_without_fail_lines_answers_last_lines(self):
        """AC2: a red run with no FAIL:/ERROR: line answers the log's last lines."""
        text = self.red_text("boom\nthe real last line\n")
        self.assertTrue(text.startswith("verify failed for plan pd-1."))
        self.assertEqual(text.splitlines()[1:], ["boom", "the real last line"])

    def test_p262_redverify_ac3_green_answers_passed_alone(self):
        """AC3: a green run answers 'verify passed for plan <id>.' alone."""
        text = self.ask(starter(0.1), wait=10)
        self.assertEqual(text, "verify passed for plan pd-1.")

    def test_p271_verifyone_ac1_verifybg_uses_verifys_patterns_and_keeps_no_copy(self):
        """AC1: verifybg uses verify's FAIL_LINE and ERROR_LINE and keeps no copy of them."""
        from harness.utils.plan import verify
        self.assertIs(verifybg.FAIL_LINE, verify.FAIL_LINE)
        self.assertIs(verifybg.ERROR_LINE, verify.ERROR_LINE)
        self.assertIs(verifybg.MAX_FAILS, verify.MAX_FAILS)
        self.assertNotIn("re.compile", Path(verifybg.__file__).read_text(encoding="utf-8"))

    def test_p271_verifyone_ac2_red_names_no_line_twice(self):
        """AC2: a red answer whose named failures are also in the log's last lines gives each line once."""
        text = self.red_text("FAIL: test_a (m.C)\nAssertionError: 1 != 2\n")
        self.assertEqual(text.splitlines(), ["verify failed for plan pd-1.", "FAIL: test_a (m.C)",
                                             "    AssertionError: 1 != 2"])

    def test_p271_verifyone_ac3_green_answers_passed_alone(self):
        """AC3: a green answer stays 'verify passed for plan <id>.' alone."""
        self.assertEqual(self.ask(starter(0.1), wait=10), "verify passed for plan pd-1.")


if __name__ == "__main__":
    unittest.main()
