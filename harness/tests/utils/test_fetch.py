"""p156.memflow: each child's ledger copy is downloaded by reference at the plan's close and joined into the memory by
the hook (utils/ledger/fetch.py); the memory upgrades itself to the pinned schema (utils/ledger/join.py)."""
import json
import sqlite3
import unittest
from pathlib import Path

from harness.tests import tree
from harness.utils.ledger import fetch, join
from harness.utils.ledger.db import Ledger, fingerprint, latest, pinned, statements
from harness.utils.ledger.export import snapshot
from harness.utils.orchestra import land
from harness.utils.secret import vault


class Port:
    def __init__(self, path):
        self.path = path


class FetchTest(unittest.TestCase):
    def setUp(self):
        self.root = tree(self, {})
        self.state = self.root / "state"
        self.state.mkdir()
        self.ledger = self.state / "harness.db"
        Ledger.open(self.ledger).close()

    def copy_file(self, name="kid", rows=(("a", "x"), ("b", "y")), blob=1):
        """A real child ledger copy (.db.xz) saved where Claude Code saves a download."""
        db = self.root / name / "harness.db"
        db.parent.mkdir()
        ledger = Ledger.open(db)
        ledger.write(lambda con: con.executemany("INSERT INTO pl_logs (uid, body, at) VALUES (?, ?, 1)", rows))
        ledger.close()
        made = snapshot(db, self.root / "out" / name, {"title": f"{name}__x-001__t__stop__c__s1.db", "session": name})
        saved = self.root / "tool-results" / f"mcp-drive-blob-{blob}-abc.bin"
        saved.parent.mkdir(exist_ok=True)
        saved.write_bytes(Path(made["path"]).read_bytes())
        return saved

    def download(self, file_id, saved, tool="mcp__drive__download_file_content"):
        answer = f"[Resource] Binary content (application/x-xz) saved to {saved}" + json.dumps(
            {"id": file_id, "content": "(file sent separately)"})
        return {"hook_event_name": "PostToolUse", "tool_name": tool, "tool_input": {"fileId": file_id},
                "tool_response": answer}

    def logs(self):
        con = sqlite3.connect(join.memory_of(self.ledger))
        try:
            return sorted(r[0] for r in con.execute("SELECT uid FROM pl_logs"))
        finally:
            con.close()

    def test_ac1_opened_upgrades_an_older_memory_to_the_pinned_schema_keeping_rows_and_copies(self):
        """AC1: join.opened upgrades an older memory to the pinned schema through the one upgrade door, its rows and
        copies stay"""
        memory = join.memory_of(self.ledger)
        con = sqlite3.connect(memory)
        for sql in statements(latest() - 1):
            con.execute(sql)
        con.execute(join.CREATE_COPIES)
        con.execute(join.CREATE_DRIVE)  # plan 229: the memory's own Drive ids stay through an upgrade
        con.execute("INSERT INTO pl_logs (uid, body, at) VALUES ('old', 'kept', 1)")
        con.execute(f"INSERT INTO {join.COPIES} VALUES ('c.db', 'sha1', 1, 0, 5)")
        con.execute(f"INSERT INTO {join.DRIVE} VALUES ('F1', 'session-a.db.xz', 5)")
        con.commit()
        con.close()
        again = join.opened(memory)
        try:
            self.assertEqual(again.execute("SELECT uid FROM pl_logs").fetchall(), [("old",)])
            self.assertEqual(again.execute(f"SELECT name, sha256 FROM {join.COPIES}").fetchall(), [("c.db", "sha1")])
            self.assertEqual(again.execute(f"SELECT file_id FROM {join.DRIVE}").fetchall(), [("F1",)])
            again.execute(f"DROP TABLE {join.COPIES}")
            again.execute(f"DROP TABLE {join.PLAN_IDS}")  # the memory's own plan map (plan 179), as COPIES is
            again.execute(f"DROP TABLE {join.DRIVE}")  # and its Drive ids (plan 229)
            self.assertEqual(fingerprint(again), pinned())
        finally:
            again.close()

    def test_ac2_close_names_one_download_per_child_copy_and_keeps_each_as_expected(self):
        """AC2: orchestra close names one Drive download_file_content call per child copy in the store and keeps each
        as expected"""
        ticket = {"plan": {"children": [{"name": "kid"}, {"name": "other"}, {"name": "none"}]},
                  "crew": {"kid": {"stored": {"fileId": "F1", "title": "child-a-2026-11-28-1000-1.db.xz"}},
                           "other": {"stored": {"fileId": "F2", "title": "child-b-2026-11-28-1000-2.db.xz"}},
                           "none": {}}}
        text = "\n".join(land.memory_calls(Port(self.ledger), ticket))
        self.assertEqual(text.count("download_file_content"), 2)
        self.assertIn('{"fileId": "F1"}', text)
        self.assertIn('{"fileId": "F2"}', text)
        self.assertEqual(sorted(fetch.read(self.state)), ["F1", "F2"])
        self.assertEqual(land.memory_calls(Port(self.ledger), {"plan": {"children": []}}), [])

    def test_ac3_the_hook_joins_an_expected_copy_then_deletes_the_saved_file(self):
        """AC3: the hook catches the download of an expected copy: joins the saved file into the memory, then
        deletes that file"""
        saved = self.copy_file()
        fetch.expect(self.state, [{"fileId": "F1", "child": "kid", "title": "t.db.xz"}])
        shown = fetch.caught(self.state, self.ledger, self.download("F1", saved))
        self.assertIsNotNone(shown)
        self.assertEqual(self.logs(), ["a", "b"])
        self.assertFalse(saved.exists())

    def test_ac4_the_model_sees_one_line_not_the_bytes(self):
        """AC4: the model sees one line in place of the answer: the child, the copy and the join's line, never the
        bytes"""
        saved = self.copy_file()
        fetch.expect(self.state, [{"fileId": "F1", "child": "kid", "title": "t.db.xz"}])
        shown = fetch.caught(self.state, self.ledger, self.download("F1", saved))
        self.assertIsInstance(shown, str)
        self.assertIn("kid", shown)
        self.assertIn("t.db.xz", shown)
        self.assertIn("rows taken", shown)
        self.assertNotIn("tool-results", shown)
        self.assertEqual(len(shown.splitlines()), 1)

    def test_ac5_an_unexpected_download_stays_and_a_copy_is_joined_once(self):
        """AC5: a download no close expected, or the file secret.expect named, stays as today, a copy is joined once"""
        saved = self.copy_file()
        keep = saved.read_bytes()
        self.assertIsNone(fetch.caught(self.state, self.ledger, self.download("F1", saved)))  # nothing expected
        self.assertTrue(saved.exists())
        fetch.expect(self.state, [{"fileId": "F1", "child": "kid", "title": "t.db.xz"}])
        vault.expect(self.state, "F1", "Aegis")  # the user's own secret.expect names this file
        self.assertIsNone(fetch.caught(self.state, self.ledger, self.download("F1", saved)))
        self.assertTrue(saved.exists())
        (self.state / vault.FOLDER / vault.EXPECT).unlink()
        self.assertIsNotNone(fetch.caught(self.state, self.ledger, self.download("F1", saved)))
        again = self.root / "tool-results" / "mcp-drive-blob-2-abc.bin"  # the same download again: caught once
        again.write_bytes(keep)
        self.assertIsNone(fetch.caught(self.state, self.ledger, self.download("F1", again)))
        self.assertEqual(self.logs(), ["a", "b"])
        fetch.expect(self.state, [{"fileId": "F1", "child": "kid", "title": "t.db.xz"}])
        self.assertIn("joined already", fetch.caught(self.state, self.ledger, self.download("F1", again)))

    def test_a_download_whose_join_raised_stays_expected_and_the_next_download_joins(self):
        """s2.fetch.retry (plan 191): nod's join raised (database is locked) and its expectation was already dropped,
        so the download made again was not joined. A join that raises keeps the copy expected: the next download of it
        joins; a joined copy is caught once."""
        from unittest import mock
        from harness.utils.ledger.db import LedgerError
        fetch.expect(self.state, [{"fileId": "F1", "child": "nod", "title": "child-stop-2026-11-30-0456-2.db.xz"}])
        with mock.patch.object(fetch, "join", side_effect=LedgerError("x.bin could not be joined: database is locked")):
            shown = fetch.caught(self.state, self.ledger, self.download("F1", self.copy_file()))
        self.assertIn("not joined (LedgerError: x.bin could not be joined: database is locked)", shown)
        self.assertIn("F1", fetch.read(self.state))  # still expected
        again = fetch.caught(self.state, self.ledger, self.download("F1", self.copy_file("kid2", blob=2)))
        self.assertIn("rows taken", again)
        self.assertEqual(self.logs(), ["a", "b"])
        self.assertNotIn("F1", fetch.read(self.state))  # caught once it joined

    def test_s1_fetch_keeps_id_a_copy_the_join_took_keeps_its_drive_id_a_failed_one_none(self):
        """s1.fetch.keeps-id (plan 229): a caught download whose join took the copy, or found it joined already, keeps
        its Drive id in the memory; a file that is no copy, or a join that raised, keeps none, so it is named again."""
        from unittest import mock
        from harness.utils.ledger.db import LedgerError
        fetch.expect(self.state, [{"fileId": "F1", "child": "the store", "title": "session-a.db.xz"},
                                  {"fileId": "F2", "child": "the store", "title": "session-b.db.xz"},
                                  {"fileId": "F3", "child": "the store", "title": "session-c.db.xz"}])
        same = self.copy_file()
        keep = same.read_bytes()
        self.assertIn("rows taken", fetch.caught(self.state, self.ledger, self.download("F1", same)))
        twin = self.root / "tool-results" / "mcp-drive-blob-2-abc.bin"  # the same bytes under another Drive id
        twin.write_bytes(keep)
        self.assertIn("joined already", fetch.caught(self.state, self.ledger, self.download("F2", twin)))
        bad = self.root / "tool-results" / "mcp-drive-blob-3-abc.bin"
        bad.write_bytes(b"not a ledger copy")
        self.assertIn("refused", fetch.caught(self.state, self.ledger, self.download("F3", bad)))
        self.assertEqual(join.drive_ids(self.ledger), {"F1", "F2"})
        fetch.expect(self.state, [{"fileId": "F4", "child": "the store", "title": "session-d.db.xz"}])
        with mock.patch.object(fetch, "join", side_effect=LedgerError("x.bin could not be joined: database is locked")):
            fetch.caught(self.state, self.ledger, self.download("F4", self.copy_file("kid4", blob=4)))
        self.assertNotIn("F4", join.drive_ids(self.ledger))

    def test_rejoin_keeps_the_old_memory_aside_and_joins_each_named_copy_into_a_fresh_one(self):
        """s2.rejoin.fresh (plan 179): the copies joined before the plan-id fix lost their plans; rejoin keeps the old
        memory aside (memory-<ms>.db, beside it), starts a fresh one, and expects each copy it is given, so each
        download joins into the fresh memory; the action refuses an empty list and an entry with no fileId."""
        from harness.mcp.actions.ledger import Rejoin
        from harness.utils.contracts import ActionContext, ActionError
        fetch.expect(self.state, [{"fileId": "F1", "child": "kid", "title": "t.db.xz"}])
        fetch.caught(self.state, self.ledger, self.download("F1", self.copy_file()))
        self.assertEqual(self.logs(), ["a", "b"])
        ctx = ActionContext({"ledger": Port(self.ledger)})
        with self.assertRaises(ActionError):
            Rejoin().run(ctx, {"files": []})
        with self.assertRaises(ActionError):
            Rejoin().run(ctx, {"files": [{"title": "child-stop-2026-11-29-1529-2.db.xz"}]})
        text = Rejoin().run(ctx, {"files": [{"fileId": "F2", "title": "child-stop-2026-11-29-1529-2.db.xz"}]})
        self.assertIn('download_file_content {"fileId": "F2"}', text)
        self.assertFalse(join.memory_of(self.ledger).exists())  # a fresh memory comes with the first download
        aside = sorted(self.state.glob("memory-*.db"))
        self.assertEqual(len(aside), 1)
        self.assertIn(aside[0].name, text)
        old = sqlite3.connect(aside[0])
        try:
            self.assertEqual(sorted(r[0] for r in old.execute("SELECT uid FROM pl_logs")), ["a", "b"])  # kept
        finally:
            old.close()
        self.assertIn("F2", fetch.read(self.state))
        shown = fetch.caught(self.state, self.ledger, self.download("F2", self.copy_file("kid2", (("c", "z"),), 2)))
        self.assertIn("1 rows taken", shown)
        self.assertEqual(self.logs(), ["c"])  # the fresh memory holds only what was joined again

    def test_ac6_the_close_names_the_same_calls_a_failed_join_only_says_why_and_files_stay_short(self):
        """AC6: the autopilot's close names the same calls, a failed join only says why, each changed file stays at
        most 400 lines"""
        ticket = {"plan": {"children": [{"name": "kid"}]},
                  "crew": {"kid": {"stored": {"fileId": "F1", "title": "t.db.xz"}}}}
        self.assertEqual(land.memory_calls(Port(self.ledger), ticket), land.memory_calls(Port(self.ledger), ticket))
        bad = self.root / "tool-results" / "mcp-drive-blob-9-abc.bin"
        bad.parent.mkdir()
        bad.write_bytes(b"this is no ledger copy")
        fetch.expect(self.state, [{"fileId": "F1", "child": "kid", "title": "t.db.xz"}])
        shown = fetch.caught(self.state, self.ledger, self.download("F1", bad))
        self.assertIn("refused", shown)
        self.assertFalse(bad.exists())
        top = Path(__file__).resolve().parents[3]
        for name in ("harness/utils/ledger/join.py", "harness/utils/ledger/fetch.py",
                     "harness/assemble/engine/build.py", "harness/utils/orchestra/land.py"):
            self.assertLessEqual(len((top / name).read_text(encoding="utf-8").splitlines()), 400, name)


if __name__ == "__main__":
    unittest.main()
