"""Pace (plan 219, utils/ledger/pace.py): how often a turn's end asks for the ledger's backup. The pace is a number of
typed turns: this machine's setting, else the environment's HARNESS_STORE_EVERY, else 1 (every turn, as before); a
session's first copy is asked at once, then only each N typed turns; the turn-end hold of the port asks it."""
import os
import unittest
from unittest import mock

from harness.assemble.engine.ports import LedgerPort, PlanState
from harness.tests import tree
from harness.utils.contracts import Event
from harness.utils.ledger import pace, store

DRIVE = "mcp__Google_Drive__create_file"


class PaceTest(unittest.TestCase):
    def setUp(self):
        self.port = LedgerPort(tree(self, {}))
        self.port.touch_session("s1")
        self.turns = 0

    def typed(self):
        """One more turn typed by the user."""
        self.turns += 1
        turn = self.turns
        self.port.write(lambda con, rec: con.execute(
            "INSERT INTO pl_prompts VALUES ('s1', ?, ?, 9, 0, 0, 'live', '', ?)", (turn, f"ask {turn}", turn * 1000)))

    def commit(self, sha):
        self.port.write(lambda con, rec: rec.insert(con, "rec_commits", {
            "plan_id": 1, "service": "u", "commit_sha": sha, "at": len(sha), "uid": sha}))

    def stored(self):
        """A copy of the ledger as it is now, made and held by the store."""
        record = store.begin(self.port, "s1", "turn-end")
        store.uploaded(self.port, Event("PostToolUse", DRIVE, {"title": record["title"]}, "s1", "",
                                         {"id": "1AbCdEfGhIjKlMnOp", "title": record["title"]}))

    def held(self):
        """What the port's turn-end hold is for, with a store folder set."""
        with mock.patch.dict(os.environ, {store.ENV: "folder-id-123"}):
            return PlanState(self.port).read(Event("Stop", "", {"stop_hook_active": False}, "s1", ""))["store_owed"]()

    def test_s1_the_pace_is_the_machines_setting_then_the_environments_then_one(self):
        """s1.pace.every-turns: the default is 1; the environment sets it for every session; this machine's own
        setting wins; a bad number is not taken."""
        self.assertEqual(pace.every(self.port), 1)
        self.assertIn("every typed turn (the default)", pace.status(self.port))
        for bad in ("x", "0", "101", "-2", "2.5", ""):
            with mock.patch.dict(os.environ, {pace.ENV: bad}):
                self.assertEqual(pace.every(self.port), 1, bad)
        with mock.patch.dict(os.environ, {pace.ENV: " 5 "}):
            self.assertEqual(pace.every(self.port), 5)
            self.assertIn("every 5 typed turns (the environment's HARNESS_STORE_EVERY)", pace.status(self.port))
            self.assertEqual(pace.keep(self.port, "s1", 3), 3)
            self.assertEqual(pace.every(self.port), 3)
            self.assertIn("every 3 typed turns (this machine's setting)", pace.status(self.port))
        for bad in (0, 101, "x", None, 2.5):
            with self.assertRaises(ValueError):
                pace.keep(self.port, "s1", bad)
        self.assertEqual(pace.every(self.port), 3)  # a refused number changes nothing

    def test_s1_with_every_three_the_first_copy_is_at_once_then_each_third_typed_turn(self):
        """s1.pace.every-turns: with every 3 a turn's end is held for the backup at the first copy, then only when 3
        typed turns passed since the newest stored copy; the work in between is still counted."""
        pace.keep(self.port, "s1", 3)
        self.typed()
        self.assertEqual(pace.due(self.port), ["1 user turn(s)"])  # the store holds no copy yet: at once
        self.assertEqual(self.held(), ["1 user turn(s)"])
        self.stored()
        self.assertEqual(pace.due(self.port), [])  # nothing waits
        self.typed()
        self.commit("abc1234")
        self.assertEqual(store.unsaved(self.port), ["1 commit(s)", "1 user turn(s)"])  # counted
        self.assertEqual((pace.typed_since(self.port), pace.due(self.port), self.held()), (1, [], []))  # not asked yet
        self.typed()
        self.assertEqual((pace.typed_since(self.port), pace.due(self.port)), (2, []))
        self.typed()
        self.assertEqual(pace.due(self.port), ["1 commit(s)", "3 user turn(s)"])  # the third typed turn: asked
        self.assertEqual(self.held(), ["1 commit(s)", "3 user turn(s)"])
        self.stored()
        self.assertEqual((pace.typed_since(self.port), pace.due(self.port)), (0, []))

    def test_s1_with_the_default_every_turn_is_asked_as_before(self):
        """s1.pace.every-turns: with 1 (the default) the hold is store.owed itself, also for work with no typed
        turn."""
        self.typed()
        self.stored()
        self.commit("abc1234")  # a turn that was not typed (a wake) made a commit
        self.assertEqual(pace.due(self.port), ["1 commit(s)"])
        self.typed()
        self.assertEqual(pace.due(self.port), store.owed(self.port))
        self.assertEqual(self.held(), ["1 commit(s)", "1 user turn(s)"])


if __name__ == "__main__":
    unittest.main()
