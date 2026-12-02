"""Part 7, the join (utils/ledger/join.py): ledger copies, gzipped as the store holds them, merge into one memory beside
the ledger, each row once by its uid or key; a copy of another schema is refused; db_query with memory true reads it."""
import lzma
import sqlite3
import unittest

from harness.mcp.actions.ledger import DbQuery, Join
from harness.utils.contracts import ActionContext, ActionError
from harness.utils.ledger.db import Ledger
from harness.utils.ledger.export import snapshot
from harness.utils.ledger.join import COPIES, memory_of
from harness.tests import tree


class Port:
    """The ledger port as the actions read it: its path."""

    def __init__(self, path):
        self.path = path


# One process of the at-once test: wait until the start time all share, join one copy, print its line or why it raised.
AT_ONCE = ("import sys, time\n"
           "from harness.utils.ledger.join import join\n"
           "time.sleep(max(0.0, float(sys.argv[3]) - time.time()))\n"
           "try:\n"
           "    print(join(sys.argv[1], [sys.argv[2]])[0])\n"
           "except Exception as e:\n"
           "    print(f'raised {type(e).__name__}: {e}')\n")


class JoinTest(unittest.TestCase):
    def setUp(self):
        self.root = tree(self, {})
        self.ledger = self.root / "state" / "harness.db"
        self.ledger.parent.mkdir()
        Ledger.open(self.ledger).close()
        self.ctx = ActionContext({"ledger": Port(self.ledger)})

    def copy_of(self, name, rows):
        """A real ledger of a session with these pl_logs rows, exported as the store holds it (.db.xz)."""
        db = self.root / name / "harness.db"
        db.parent.mkdir()
        ledger = Ledger.open(db)
        ledger.write(lambda con: con.executemany("INSERT INTO pl_logs (uid, body, at) VALUES (?, ?, 1)", rows))
        ledger.write(lambda con: con.execute("INSERT INTO pl_asks (sid, key, at, used) VALUES (?, 'k', 1, 0)", (name,)))
        ledger.close()
        return snapshot(db, self.root / "out" / name, {"title": f"{name}__x-001__t__stop__c__s1.db", "session": name})["path"]

    def child_ledger(self, name):
        """A child's ledger: its id note, one plan (id 1, as every ledger numbers its first plan) and rows that name it."""
        db = self.root / name / "harness.db"
        db.parent.mkdir()
        ledger = Ledger.open(db)

        def rows(con):
            con.execute("INSERT INTO pl_notes (uid, kind, target, key, text, why, sid, at) "
                        "VALUES (?, 'store.ledger', 'ledger', ?, '', '', ?, 1)", (f"n-{name}", f"led-{name}", name))
            con.execute("INSERT INTO rec_plans (id, sid, status, at, uid) VALUES (1, ?, 'approved', 100, ?)",
                        (name, f"plan-{name}"))
            con.execute("INSERT INTO pl_verify (uid, sid, plan_id, ok, at) VALUES (?, ?, 1, 1, 100)", (f"v-{name}", name))
            con.execute("INSERT INTO rec_commits (plan_id, service, commit_sha, at, uid) VALUES (1, 'agent-code', ?, 100, ?)",
                        (f"sha-{name}", f"c-{name}"))
            con.execute("INSERT INTO pl_plan_extras (plan_id, body) VALUES (1, ?)", (name,))
        ledger.write(rows)
        ledger.close()
        return db

    def exported(self, db, name, seq, since=0):
        """A copy of a ledger as the store holds it; since makes it a slice."""
        record = {"title": f"{name}__x-{seq:03d}__t__stop__c__s1.db", "session": name}
        return snapshot(db, self.root / "out" / f"{name}-{seq}", record, since=since)["path"]

    def test_each_childs_plan_keeps_its_rows_in_the_memory(self):
        """s1.join.plan-ids (plan 179): every ledger numbers its first plan 1; the join gives each copy's new plan a
        memory id of its own and reads each plan_id of the copy's rows through it, so two children's plans and rows
        stay apart (today the second plan was dropped as a clash and its rows pointed at the first child's plan). A
        later slice of the same ledger, whose plan row is not in it, maps through that ledger's earlier copy; a second
        whole copy of a child keeps its plan, held by its uid."""
        first, second = self.child_ledger("kida"), self.child_ledger("kidb")
        text = Join().run(self.ctx, {"files": [self.exported(first, "kida", 1), self.exported(second, "kidb", 1)]})
        self.assertNotIn("clashed", text)
        mem = sqlite3.connect(memory_of(self.ledger))
        try:
            plans = dict(mem.execute("SELECT uid, id FROM rec_plans").fetchall())
            self.assertEqual(set(plans), {"plan-kida", "plan-kidb"})
            self.assertNotEqual(plans["plan-kida"], plans["plan-kidb"])
            for name in ("kida", "kidb"):
                mine = plans[f"plan-{name}"]
                self.assertEqual(mem.execute("SELECT plan_id FROM pl_verify WHERE uid = ?", (f"v-{name}",)).fetchone()[0],
                                 mine)
                self.assertEqual(mem.execute("SELECT plan_id FROM rec_commits WHERE uid = ?", (f"c-{name}",)).fetchone()[0],
                                 mine)
                self.assertEqual(mem.execute("SELECT body FROM pl_plan_extras WHERE plan_id = ?", (mine,)).fetchone()[0],
                                 name)
        finally:
            mem.close()
        again = Ledger.open(first)
        again.write(lambda con: con.execute("INSERT INTO pl_verify (uid, sid, plan_id, ok, at) VALUES "
                                            "('v2-kida', 'kida', 1, 1, 500)"))
        again.close()
        more = Ledger.open(second)
        more.write(lambda con: con.execute("INSERT INTO pl_logs (uid, body, at) VALUES ('l-kidb', 'more', 600)"))
        more.close()
        sliced = self.exported(first, "kida", 2, since=400)  # its plan row (at 100) is not in the slice
        whole = self.exported(second, "kidb", 3)  # a second whole copy of kidb: same plan uid
        self.assertNotIn("clashed", Join().run(self.ctx, {"files": [sliced, whole]}))
        mem = sqlite3.connect(memory_of(self.ledger))
        try:
            self.assertEqual(mem.execute("SELECT count(*) FROM rec_plans").fetchone()[0], 2)
            self.assertEqual(mem.execute("SELECT plan_id FROM pl_verify WHERE uid = 'v2-kida'").fetchone()[0],
                             plans["plan-kida"])
        finally:
            mem.close()

    def test_slices_of_one_ledger_join_back_whole(self):
        """s1.join-slices: a ledger copied as slices (export.sliced: rows from a time on) joins back, each row once."""
        db = self.root / "one" / "harness.db"
        db.parent.mkdir()
        ledger = Ledger.open(db)
        ledger.write(lambda con: con.executemany("INSERT INTO pl_logs (uid, body, at) VALUES (?, ?, ?)",
                                                 [("a", "old", 100), ("b", "mid", 200), ("c", "new", 300)]))
        ledger.close()
        out = self.root / "out" / "one"
        first = snapshot(db, out / "1", {"title": "one__x-001__t__turn-end__c__s1.db", "session": "one"})["path"]
        second = snapshot(db, out / "2", {"title": "one__x-002__t__turn-end__c__s1.db", "session": "one"}, since=200)["path"]
        plain = self.root / "plain.db"
        import lzma
        plain.write_bytes(lzma.decompress(open(second, "rb").read()))
        con = sqlite3.connect(plain)
        self.assertEqual(sorted(r[0] for r in con.execute("SELECT uid FROM pl_logs")), ["b", "c"])  # the slice
        con.close()
        Join().run(self.ctx, {"files": [first, second]})
        mem = sqlite3.connect(memory_of(self.ledger))
        self.assertEqual(sorted(r[0] for r in mem.execute("SELECT uid FROM pl_logs")), ["a", "b", "c"])
        mem.close()

    def test_p152_ac5_a_copy_of_an_older_schema_version_joins_through_a_scratch_upgrade(self):
        """p152.registry.ac5: AC5: join takes a copy of an older schema version by upgrading a scratch copy first, the copy
        itself is never changed."""
        from harness.utils.ledger import db
        old = self.root / "old.db"
        con = sqlite3.connect(old)
        for sql in db.statements(2):
            con.execute(sql)
        con.execute("PRAGMA user_version = 2")
        con.execute("INSERT INTO pl_logs (uid, body, at) VALUES ('o1', 'old row', 1)")
        con.commit()
        con.close()
        before = old.read_bytes()
        text = Join().run(self.ctx, {"files": [str(old)]})
        self.assertIn("1 rows taken", text)
        self.assertEqual(old.read_bytes(), before)  # the copy itself is never changed
        memory = sqlite3.connect(memory_of(self.ledger))
        try:
            self.assertEqual([r[0] for r in memory.execute("SELECT uid FROM pl_logs")], ["o1"])  # no upgrade log row
        finally:
            memory.close()
        drifted = self.root / "drifted.db"
        con = sqlite3.connect(drifted)
        for sql in db.statements(2):
            con.execute(sql)
        con.execute("ALTER TABLE pl_logs ADD COLUMN extra TEXT")
        con.commit()
        con.close()
        self.assertIn("refused", Join().run(self.ctx, {"files": [str(drifted)]}))

    def test_copies_joined_by_processes_at_once_all_join(self):
        """s2.join.at-once (plan 191): at plan 190's close three downloads were joined by three hook processes at once,
        and nod's failed with database is locked: each join read the memory, then wrote, so two of them could hold a
        read lock while each waited to write. Six copies joined by six processes that start their joins together all
        join. Plain processes, as the hooks are: the parallel runner's workers may start no multiprocessing children."""
        import os
        import subprocess
        import sys
        import time
        from pathlib import Path
        Join().run(self.ctx, {"files": [self.copy_of("first", [("f", "x")])]})  # the memory is there, as at a close
        copies = [self.copy_of(f"kid{n}", [(f"u{n}-{i}", "x" * 200) for i in range(400)]) for n in range(6)]
        top, start = Path(__file__).resolve().parents[3], str(time.time() + 3)
        env = {**os.environ, "PYTHONPATH": str(top)}
        runs = [subprocess.Popen([sys.executable, "-c", AT_ONCE, str(self.ledger), str(c), start], cwd=top, env=env,
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) for c in copies]
        lines = [run.communicate(timeout=120)[0].strip() for run in runs]
        self.assertEqual([line for line in lines if "rows taken" not in line], [])
        memory = sqlite3.connect(memory_of(self.ledger))
        try:
            self.assertEqual(memory.execute("SELECT count(*) FROM pl_logs").fetchone()[0], 6 * 400 + 1)
            self.assertEqual(memory.execute(f"SELECT count(*) FROM {COPIES}").fetchone()[0], 7)
        finally:
            memory.close()

    def test_copies_merge_into_one_memory_each_row_once(self):
        """s7.join.copies"""
        parent = self.copy_of("parent", [("u1", "plan"), ("u2", "form 1")])
        child = self.copy_of("child", [("u2", "form 1"), ("u3", "handback")])  # u2 in both copies
        text = Join().run(self.ctx, {"files": [parent, child]})
        self.assertEqual(text.splitlines()[0], f"{parent.rsplit('/', 1)[1]}: 3 rows taken")
        self.assertIn("2 rows taken", text.splitlines()[1])  # u3 and its own pl_asks row; u2 once
        self.assertIn("joined already", Join().run(self.ctx, {"files": [child]}))
        memory = sqlite3.connect(memory_of(self.ledger))
        try:
            self.assertEqual([r[0] for r in memory.execute("SELECT uid FROM pl_logs ORDER BY uid")], ["u1", "u2", "u3"])
            self.assertEqual(memory.execute(f"SELECT count(*) FROM {COPIES}").fetchone()[0], 2)
        finally:
            memory.close()
        live = sqlite3.connect(self.ledger)
        try:
            self.assertEqual(live.execute("SELECT count(*) FROM pl_logs").fetchone()[0], 0)  # the ledger is untouched
        finally:
            live.close()
        odd = self.root / "odd.db"
        con = sqlite3.connect(odd)
        con.execute("CREATE TABLE t (x)")
        con.close()
        self.assertIn("refused, its schema is not the harness's", Join().run(self.ctx, {"files": [str(odd)]}))
        self.assertIn("no such file", Join().run(self.ctx, {"files": [str(self.root / "none.db.gz")]}))
        with self.assertRaises(ActionError):
            Join().run(self.ctx, {"files": []})

    def test_an_xz_copy_named_bin_joins(self):
        """p134.xzcopy.ac5: plain_copy unpacks an xz copy by its first bytes, whatever its name (.bin)."""
        import shutil
        from pathlib import Path
        copy = Path(self.copy_of("child", [("u9", "stop")]))
        self.assertEqual(copy.read_bytes()[:6], b"\xfd7zXZ\x00")
        as_drive = self.root / "mcp-Google_Drive-blob-2.bin"
        shutil.copy(copy, as_drive)
        self.assertEqual(Join().run(self.ctx, {"files": [str(as_drive)]}), "mcp-Google_Drive-blob-2.bin: 2 rows taken")

    def test_an_older_gzip_copy_still_joins(self):
        """p134.xzcopy.ac6: a .db.gz copy (and a gzip one named .bin) still joins."""
        import gzip
        from pathlib import Path
        copy = Path(self.copy_of("child", [("u9", "stop")]))
        old = self.root / "child__x-001__t__stop__c__s1.db.gz"
        old.write_bytes(gzip.compress(lzma.decompress(copy.read_bytes())))
        self.assertEqual(Join().run(self.ctx, {"files": [str(old)]}), old.name + ": 2 rows taken")
        other = Path(self.copy_of("kid", [("u8", "stop")]))
        as_drive = self.root / "blob-3.bin"
        as_drive.write_bytes(gzip.compress(lzma.decompress(other.read_bytes())))
        self.assertEqual(Join().run(self.ctx, {"files": [str(as_drive)]}), "blob-3.bin: 2 rows taken")

    def test_a_gzipped_copy_named_bin_joins(self):
        """s4.join.gzip-by-content: Drive saves a downloaded copy as .bin."""
        import shutil
        from pathlib import Path
        copy = Path(self.copy_of("child", [("u9", "stop")]))
        as_drive = self.root / "mcp-Google_Drive-blob-1.bin"
        shutil.copy(copy, as_drive)
        self.assertEqual(Join().run(self.ctx, {"files": [str(as_drive)]}), "mcp-Google_Drive-blob-1.bin: 2 rows taken")
        self.assertEqual(DbQuery().run(self.ctx, {"sql": "SELECT body FROM pl_logs", "memory": True}), "body\nstop")

    def test_db_query_with_memory_reads_the_joined_memory(self):
        """s7.join.query"""
        with self.assertRaisesRegex(ActionError, "there is no memory yet"):
            DbQuery().run(self.ctx, {"sql": "SELECT 1", "memory": True})
        Join().run(self.ctx, {"files": [self.copy_of("child", [("u3", "handback")])]})
        self.assertEqual(DbQuery().run(self.ctx, {"sql": "SELECT body FROM pl_logs", "memory": True}), "body\nhandback")
        self.assertEqual(DbQuery().run(self.ctx, {"sql": "SELECT count(*) AS n FROM pl_logs"}), "n\n0")
        with self.assertRaisesRegex(ActionError, "refused or wrong"):
            DbQuery().run(self.ctx, {"sql": "DELETE FROM pl_logs", "memory": True})

    def test_s1_memory_drive_ids_the_memory_keeps_each_store_copy_once_by_its_drive_id(self):
        """s1.memory.drive-ids (plan 229): the memory keeps each joined store copy's Drive id and title once; drive_ids
        reads them, and is empty with no memory or a memory made before the table; took says which join lines left the
        copy in the memory."""
        from harness.utils.ledger import join
        self.assertEqual(join.drive_ids(self.ledger), set())  # no memory yet
        line = Join().run(self.ctx, {"files": [self.copy_of("child", [("u1", "a")])]})
        self.assertEqual(join.drive_ids(self.ledger), set())  # an older memory's join: no Drive id yet
        join.keep_drive(self.ledger, "F1", "session-turn-2026-12-02-0441-3.db.xz")
        join.keep_drive(self.ledger, "F1", "session-turn-2026-12-02-0441-3.db.xz")  # once
        join.keep_drive(self.ledger, "F2", "child-stop-2026-12-01-0250-2.db.xz")
        self.assertEqual(join.drive_ids(self.ledger), {"F1", "F2"})
        con = sqlite3.connect(memory_of(self.ledger))
        self.assertEqual(con.execute(f"SELECT count(*) FROM {join.DRIVE}").fetchone()[0], 2)
        con.execute(f"DROP TABLE {join.DRIVE}")  # a memory made before plan 229
        con.commit()
        con.close()
        self.assertEqual(join.drive_ids(self.ledger), set())
        self.assertTrue(join.took(line))
        self.assertTrue(join.took("x.bin: joined already"))
        for no in ("x.bin: no such file", "x.bin: refused, it is no ledger copy (OSError)",
                   "x.bin: refused, its schema is not the harness's (export it with the release in force)"):
            self.assertFalse(join.took(no), no)


if __name__ == "__main__":
    unittest.main()
