"""p102.copies: each ledger row is in one stored copy; a session's copies go to <project>/sessions/; a copy's slice
starts where the copy it follows was made, or at its plan's first event for a child."""
import json
import unittest

from harness.assemble.engine.ports import LedgerPort
from harness.utils.ledger import layout, store
from harness.tests import tree

REPO = "https://github.com/gunnybd02/AISDLC.git"


class CopiesTest(unittest.TestCase):
    def setUp(self):
        self.port = LedgerPort(tree(self, {}))

    def stored(self, seq, at, export=True, uploaded=True):
        """A copy this ledger made (store.export) and the store holds (store.uploaded), at a time in ms."""
        def change(con, rec):
            if export:
                store.note(con, store.EXPORT, f"copy-{seq}.db", seq, json.dumps({"at": at, "name": f"c-{seq}.db.gz"}),
                           "s1", at)
            if uploaded:
                store.note(con, store.UPLOADED, f"copy-{seq}.db", seq, "1FileId0000000001", "s1", at)
        self.port.write(change)

    def plan_event(self, plan, n, at):
        """The first event of a plan (its approval) at a time in ms."""
        self.port.write(lambda con, rec: con.execute(
            "INSERT INTO pl_plan_events (plan_id, n, sid, event, rev, step, steps, ref, mirrored, at) "
            "VALUES (?, ?, 's1', 'approved', 1, 0, 0, 0, 0, ?)", (plan, n, at)))

    def test_ac1_a_session_copy_goes_to_the_project_sessions_folder(self):
        """AC1: scope_path with no plan open gives ('session', [<project>, 'sessions']): session copies go to <project>/sessions/"""
        self.assertEqual(layout.scope_path(None, "turn-end", REPO), ("session", ["AISDLC", "sessions"]))
        self.assertEqual(layout.scope_path({}, "push", REPO), ("session", ["AISDLC", "sessions"]))

    def test_ac2_a_session_copy_starts_after_the_newest_copy_of_any_kind(self):
        """AC2: since_of for a session copy: the time of the newest stored copy this ledger made, of any kind, 0 when none"""
        self.assertEqual(layout.since_of(self.port, None, "session"), 0)
        self.stored(1, 100)  # a session copy
        self.stored(2, 200)  # a plan copy is a copy of any kind too
        self.assertEqual(layout.since_of(self.port, None, "session"), 200)

    def test_ac3_a_copy_this_ledger_did_not_make_does_not_count(self):
        """AC3: a stored copy with no store.export record of this ledger (a child's) does not count for since_of"""
        self.stored(1, 100)
        self.stored(2, 300, export=False)  # a child's copy, stored in the same project
        self.assertEqual(layout.since_of(self.port, None, "session"), 100)
        self.stored(3, 400, uploaded=False)  # made here, never stored: not a stored copy either
        self.assertEqual(layout.since_of(self.port, None, "session"), 100)

    def test_ac4_a_plan_copy_starts_at_the_newest_copy_made_before_its_first_event(self):
        """AC4: since_of for a plan or parent copy: newest stored copy this ledger made before the plan's first event, 0 if none"""
        plan = {"draft": "d1"}
        self.plan_event("d1", 1, 180)
        self.assertEqual(layout.since_of(self.port, plan, "plan"), 0)  # no copy before the plan yet
        self.stored(1, 100)
        self.stored(2, 150)
        self.assertEqual(layout.since_of(self.port, plan, "plan"), 150)  # the newest one before the event at 180
        self.assertEqual(layout.since_of(self.port, plan, "parent"), 150)
        self.stored(3, 190)  # made after the plan's first event: not before it
        self.assertEqual(layout.since_of(self.port, plan, "plan"), 150)

    def test_ac5_a_child_copy_starts_at_its_plans_first_event(self):
        """AC5: a child copy's slice is unchanged: from its plan's first event"""
        self.plan_event("d1", 1, 180)
        self.stored(1, 100)
        self.assertEqual(layout.since_of(self.port, {"child": {"draft": "d1"}}, "child"), 180)
        self.assertEqual(layout.since_of(self.port, {"draft": "d1"}, "child"), 180)

    def test_ac6_session_then_plan_then_session_copies_follow_one_another(self):
        """AC6: session copy stored at t1, plan from t2, its copy stored at t3: plan copy has rows from t1, next session copy after t3"""
        t1, t2, t3 = 100, 200, 300
        self.stored(1, t1)  # the session copy at t1
        self.plan_event("d1", 1, t2)  # the plan starts at t2
        plan = {"draft": "d1"}
        self.assertEqual(layout.since_of(self.port, plan, "plan"), t1)  # the plan copy has rows from t1
        self.stored(2, t3)  # the plan copy, stored at t3
        self.assertEqual(layout.since_of(self.port, None, "session"), t3)  # the next session copy is after t3


if __name__ == "__main__":
    unittest.main()
