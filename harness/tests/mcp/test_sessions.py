"""mcp/actions/sessions.py: start, message, handover, close (plan 154, sesscalls)."""
import json
import unittest

from harness.assemble.engine.ports import LedgerPort
from harness.mcp.actions.sessions import Close, Handover, Message, Resume, Start
from harness.tests import CODE_DIR
from harness.tests.e2e import copy_tree
from harness.utils.contracts import ActionContext, ActionError, Event, WRITE
from harness.utils.sessions import registry

KID, OTHER = "session_01KIDKIDKID", "session_01OTHEROTHER"


class SessionsActionsTest(unittest.TestCase):
    def setUp(self):
        self.port = LedgerPort(copy_tree(self))
        self.ctx = ActionContext({"ledger": self.port, "plans": self.port, "session": lambda: "s1"})
        registry.keep(self.port, Event(kind="PostToolUse", tool="mcp__claude-code-remote__get_session",
                                       input={"session_id": KID},
                                       response=json.dumps({"id": KID, "status": "running"})))

    def test_p154_ac2_start_answers_the_short_call(self):
        """p154.sesscalls.ac2: AC2: sessions.start answers the short create_session call; Sonnet is free."""
        text = Start().run(self.ctx, {"brief": "long brief words", "title": "T"})
        self.assertIn("create_session", text)
        self.assertIn("harness-fill:", text)
        self.assertNotIn("long brief words", text)
        with self.assertRaises(ActionError):
            Start().run(self.ctx, {"brief": "", "title": "T"})

    def test_p154_ac3_message_needs_text_and_a_known_session(self):
        """p154.sesscalls.ac3: AC3: sessions.message answers send_message to a known session; empty text or unknown refused."""
        text = Message().run(self.ctx, {"sid": KID, "text": "hello"})
        self.assertIn("send_message", text)
        self.assertIn(KID, text)
        for args in ({"sid": KID, "text": "  "}, {"sid": OTHER, "text": "hello"}):
            with self.assertRaises(ActionError):
                Message().run(self.ctx, args)

    def test_p154_ac4_handover_marks_the_row_and_archives_nothing(self):
        """p154.sesscalls.ac4: AC4: handover marks the session handed over with why; it stays, nothing archived."""
        text = Handover().run(self.ctx, {"sid": KID, "why": "the user takes it"})
        rows = {r["sid"]: r for r in registry.listed(self.port)}
        self.assertEqual(rows[KID]["state"], "handed_over")
        self.assertNotIn("archive_session", text)
        why = self.port.rows("SELECT text FROM pl_notes WHERE kind = ? AND key = ?", (registry.HANDOVER, KID))
        self.assertEqual(why[0]["text"], "the user takes it")
        for args in ({"sid": KID, "why": " "}, {"sid": OTHER, "why": "x"}):
            with self.assertRaises(ActionError):
                Handover().run(self.ctx, args)

    def test_p154_ac5_close_answers_archive_session(self):
        """p154.sesscalls.ac5: AC5: sessions.close answers archive_session; a running child of the plan is refused."""
        self.assertIn("archive_session", Close().run(self.ctx, {"sid": KID}))
        self.port_ticket = {"crew": {"kid": {"sid": KID, "state": "running"}}}
        self.ctx.ports["plans"] = type("P", (), {"ticket": lambda _s, _sid: self.port_ticket})()
        with self.assertRaises(ActionError):
            Close().run(self.ctx, {"sid": KID})

    def test_p154_ac6_each_write_action_has_its_rule(self):
        """p154.sesscalls.ac6: AC6: each new write action has its rule in actions.json."""
        rules = json.loads((CODE_DIR / "harness" / "gear" / "rules" / "actions.json").read_text(encoding="utf-8"))["rules"]
        codes = {r["code"] for r in rules}
        for action in (Start, Message, Handover, Close):
            self.assertEqual(action.effect, WRITE)
            self.assertIn(f"action.sessions.{action.name}", codes)

    def test_s4_resume_answers_its_next_move_and_refuses_a_bad_argument(self):
        """s4.sessions.resume-action: the MCP action answers the flow and refuses a bad argument."""
        from unittest import mock
        from harness.utils.ledger import store
        with mock.patch.dict("os.environ", {store.ENV: "fakestoreroot000000001"}):  # a made-up store id
            text = Resume().run(self.ctx, {})
            self.assertIn("search_files", text)
            self.assertIn("Only when it names none, run sessions.resume {} again.", text)
            for args in ({"turns": 21}, {"turn": 2}, {"sid": "s404"}):
                with self.assertRaises(ActionError):
                    Resume().run(self.ctx, args)

    def test_s5_resume_takes_a_name_and_refuses_name_with_sid(self):
        """s5.sessions.resume-name: the action takes name (the sessions index's search first) and refuses name with
        sid."""
        from unittest import mock
        from harness.utils.ledger import store
        with mock.patch.dict("os.environ", {store.ENV: "fakestoreroot000000001"}):
            text = Resume().run(self.ctx, {"name": "AHN"})
            self.assertIn("title = 'sessions.csv'", text)
            self.assertIn('run sessions.resume {"name": "AHN"} again', text)
            self.assertIn("name", Resume.args_schema["properties"])
            with self.assertRaises(ActionError):
                Resume().run(self.ctx, {"name": "AHN", "sid": "s1"})

    def test_s1_resume_keeps_what_its_caller_wants_and_ends_it(self):
        """s1.sessions.resume-follow (plan 220): the action keeps what its caller wants when it answers a move, ends
        it when it answers an end or the brief, leaves it for a sid call, and works as before with no session known."""
        from unittest import mock
        from harness.utils.ledger import store
        from harness.utils.sessions import follow
        with mock.patch.dict("os.environ", {store.ENV: "fakestoreroot000000001"}):
            text = Resume().run(self.ctx, {"name": "AHN", "turns": 3})
            want = follow.wanted(self.port, "s1")
            self.assertEqual(want, {"name": "AHN", "turns": 3, "said": follow.digest(text), "done": False})
            with self.assertRaises(ActionError):
                Resume().run(self.ctx, {"sid": "s404"})  # a sid call is no load: the want stays
            self.assertEqual(follow.wanted(self.port, "s1"), want)
            nobody = ActionContext({"ledger": self.port, "session": lambda: ""})
            self.assertEqual(Resume().run(nobody, {"name": "AHN", "turns": 3}), text)  # no session known: as before
            self.assertIsNone(follow.wanted(self.port, ""))
        self.assertIn("No store folder is set", Resume().run(self.ctx, {"name": "AHN"}))  # an end: the want ends
        self.assertIsNone(follow.wanted(self.port, "s1"))


if __name__ == "__main__":
    unittest.main()
