"""Pace (plan 219, utils/ledger/pace.py): how often a turn's end asks for the ledger's backup. The pace is a number of
typed turns: this machine's setting, else the environment's HARNESS_STORE_EVERY, else 1 (every turn, as before); a
session's first copy is asked at once, then only each N typed turns; the turn-end hold of the port asks it. The count
starts at the newest copy in the session's own folder, and a plan's close copy is followed by one session copy (plan
221), so a session loaded by name is current."""
import json
import os
import re
import unittest
from unittest import mock

from harness.assemble.engine.ports import LedgerPort, PlanState
from harness.tests import tree
from harness.utils.contracts import Event
from harness.utils.ledger import copies, layout, pace, store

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

    def named(self, scope, reason, upload=True):
        """A copy with its Drive name (session-turn-..., plan-close-..., child-stop-...), held by the store or only
        made."""
        record = store.begin(self.port, "s1", reason, name=lambda seq, ms: layout.short_name(scope, reason, ms, seq))
        if upload:
            self.upload(record)
        return record

    def upload(self, record):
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
        self.assertEqual(store.unsaved(self.port), ["1 user turn(s)"])  # counted
        self.assertEqual((pace.typed_since(self.port), pace.due(self.port), self.held()), (1, [], []))  # not asked yet
        self.typed()
        self.assertEqual((pace.typed_since(self.port), pace.due(self.port)), (2, []))
        self.typed()
        self.assertEqual(pace.due(self.port), ["3 user turn(s)"])  # the third typed turn: asked
        self.assertEqual(self.held(), ["3 user turn(s)"])
        self.stored()
        self.assertEqual((pace.typed_since(self.port), pace.due(self.port)), (0, []))

    def test_s1_pace_step_at_once_a_commit_or_an_approval_is_backed_up_at_once(self):
        """s1.pace.step-at-once: with every 5, a commit or a plan's approval since the session's own newest copy holds
        the turn's end for the backup at once, once for that state; typed turns alone wait for the pace (plan 226)."""
        pace.keep(self.port, "s1", 5)
        self.typed()
        self.stored()
        self.typed()
        self.assertEqual((pace.moved(self.port), pace.due(self.port)), (False, []))
        self.commit("abc1234")  # a step done
        self.assertEqual((pace.moved(self.port), pace.due(self.port)), (True, ["1 commit(s)", "1 user turn(s)"]))
        store.asked(self.port, "s1")
        self.assertEqual(pace.due(self.port), [])  # once for this state
        self.stored()
        self.port.write(lambda con, rec: con.execute(
            "INSERT INTO pl_plan_events (plan_id, n, sid, event, rev, at) VALUES ('pd-x', 1, 's1', 'approved', 1, 9)"))
        self.assertEqual((pace.moved(self.port), pace.due(self.port)), (True, ["1 plan event(s)"]))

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

    def test_s1_a_plans_close_copy_does_not_restart_the_count(self):
        """s1.pace.from-own-copy: the typed turns are counted from the newest stored copy in the session's own folder;
        a plan's close copy between does not restart the count."""
        pace.keep(self.port, "s1", 3)
        self.typed()
        self.named("session", "turn-end")
        self.typed()
        self.typed()
        self.named("plan", "plan-close")  # the plan's folder holds it: the session's own folder is two turns behind
        self.assertEqual((pace.home(self.port)["seq"], store.saved(self.port)["seq"]), (1, 2))
        self.named("session", "turn-end", upload=False)  # the one copy asked after the close, never uploaded
        self.assertEqual((pace.typed_since(self.port), pace.due(self.port)), (2, []))
        self.typed()
        self.assertEqual(pace.typed_since(self.port), 3)  # from the session's own copy, not from the close copy
        self.assertEqual(pace.due(self.port), ["1 user turn(s)"])
        self.assertIn("counted from the newest copy in the session's own folder", pace.status(self.port))

    def test_s1_after_a_plans_close_the_sessions_own_folder_gets_one_copy_at_once(self):
        """s1.pace.after-close: after a stored close copy the turn's end is held once for a session copy, even with
        no new work; it is the usual turn-end copy, into the session's own folder; after its upload nothing more."""
        work = tree(self, {})
        with mock.patch.dict(os.environ, {store.ENV: "folder-id-123", pace.ENV: "5"}):
            self.typed()
            self.named("session", "turn-end")
            self.typed()
            self.named("plan", "plan-close")
            self.assertEqual((store.unsaved(self.port), pace.behind(self.port)), ([], 2))  # nothing new, yet behind
            owed, words = copies.due(self.port, "s1", str(work))
            self.assertEqual(owed, [pace.CLOSED])
            name = re.search(r"Exported the ledger: (session-turn-[0-9-]+-3\.db\.xz)", words)
            self.assertTrue(name, words[:200])
            self.assertIn("/sessions/", words)  # into the session's own folder, where a load by name reads
            self.assertEqual((pace.behind(self.port), pace.due(self.port)), (0, []))  # once for this close copy
            self.assertEqual(copies.due(self.port, "s1", str(work)), ([], ""))
            made = self.port.rows("SELECT text FROM pl_notes WHERE kind = ? AND key = '3'", (store.EXPORT,))
            self.upload(json.loads(made[0]["text"]))
            self.assertEqual((pace.home(self.port)["seq"], pace.behind(self.port), pace.due(self.port)), (3, 0, []))
            for _ in range(4):
                self.typed()
            self.assertEqual(pace.due(self.port), [])  # the pace again: four typed turns since its own copy
            self.typed()
            self.assertEqual(pace.due(self.port), ["5 user turn(s)"])

    def test_s1_no_hold_repeats_for_the_same_state(self):
        """s1.pace.no-loop: with no working folder the hold comes once (store.asked); a child's own copies never ask
        the extra copy; a store whose first copy is a close copy asks it once."""
        with mock.patch.dict(os.environ, {store.ENV: "folder-id-123", pace.ENV: "5"}):
            self.typed()
            self.named("plan", "plan-close")  # the store's first copy is a close copy: no copy of the session's own
            self.assertEqual((pace.home(self.port), pace.behind(self.port)), (None, 1))
            self.assertEqual(self.held(), [pace.CLOSED])  # no working folder: no copy can be made
            self.assertEqual(copies.due(self.port, "s1", ""), ([pace.CLOSED], ""))
            store.asked(self.port, "s1")  # the runner keeps that the turn was held for this state
            self.assertEqual((pace.due(self.port), self.held()), ([], []))
            self.typed()  # new work: asked again, once
            self.assertEqual(pace.due(self.port), ["1 user turn(s)"])
            store.asked(self.port, "s1")
            self.assertEqual(pace.due(self.port), [])
        kid = LedgerPort(tree(self, {}))
        kid.touch_session("s1")
        self.port = kid
        pace.keep(kid, "s1", 5)
        self.typed()
        self.named("child", "stop")
        self.named("child", "handback")
        self.assertEqual((pace.home(kid)["seq"], pace.behind(kid), pace.due(kid)), (2, 0, []))


if __name__ == "__main__":
    unittest.main()
