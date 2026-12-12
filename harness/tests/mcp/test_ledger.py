"""h11.one-store: the ledger is read only through db_query, one read-only SELECT that never reads transcripts."""
from harness.utils.ledger.places import harness_project
from harness.utils.sessions.names import folder as own_folder
import lzma
import json
import os
import re
import sqlite3
import time
import unittest
from unittest import mock

from harness.assemble.engine.ports import LedgerPort
from harness.utils.contracts import Event
from harness.utils.forge import fill
from harness.utils.ledger.db import LedgerError, query
from harness.tests import tree
from harness.tests.e2e import copy_tree
from harness.tests.mcp import caller


class DbQueryTest(unittest.TestCase):
    def setUp(self):
        self.root = tree(self, {})
        self.port = LedgerPort(self.root)
        self.port.write(lambda con, rec: con.execute("INSERT INTO pl_logs (uid, body, at) VALUES ('u', 'b', 1)"))
        run = caller(self.root)

        def db_query(sql):
            result = run("ledger", "db_query", sql=sql)
            if result.is_error:
                raise LedgerError(result.text)
            return result.text
        self.db_query = db_query

    def test_a_select_answers_its_rows(self):
        self.assertEqual(self.db_query(sql="SELECT uid, body FROM pl_logs"), "uid\tbody\nu\tb")

    def test_anything_but_one_read_is_refused_and_changes_nothing(self):
        for sql in ("DELETE FROM pl_logs", "UPDATE pl_logs SET body = 'x'", "INSERT INTO pl_logs (uid) VALUES ('v')",
                    "DROP TABLE pl_logs", "PRAGMA table_info(pl_logs)", "ATTACH 'x.db' AS x",
                    "SELECT 1; DELETE FROM pl_logs", "CREATE TABLE t (a)"):
            with self.subTest(sql=sql), self.assertRaises(LedgerError):
                self.db_query(sql=sql)
        self.assertEqual(self.db_query(sql="SELECT count(*) FROM pl_logs"), "count(*)\n1")

    def test_the_transcript_tables_are_never_read(self):
        path = self.root / "t.db"
        con = sqlite3.connect(path)
        con.execute("CREATE TABLE tx_messages (text)")
        con.execute("INSERT INTO tx_messages VALUES ('secret')")
        con.commit()
        con.close()
        for sql in ("SELECT * FROM tx_messages", "SELECT * FROM TX_MESSAGES", "SELECT (SELECT text FROM tx_messages)"):
            with self.subTest(sql=sql), self.assertRaises(LedgerError):
                query(path, sql)

    def test_a_long_answer_is_cut(self):
        columns, rows, cut = query(self.port.path, "WITH RECURSIVE n(i) AS (SELECT 1 UNION ALL SELECT i + 1 FROM n "
                                                   "WHERE i < 500) SELECT i FROM n")
        self.assertEqual((len(rows), cut), (200, True))


class ExportActionTest(unittest.TestCase):
    """h23.store: export answers the Drive call of a copy; with no store folder it is refused and copies nothing."""

    def setUp(self):
        self.root = copy_tree(self)  # a write action meets the real judge
        self.port = LedgerPort(self.root)
        self.port.write(lambda con, rec: con.execute("INSERT INTO pl_logs (uid, body, at) VALUES ('u', 'b', 1)"))
        self.port.touch_session("s-export-test")
        self.run_action = caller(self.root)
        self.work = tree(self, {})  # the session's working folder

    def export(self, folder_env="", **args):
        with mock.patch.dict(os.environ, {"HARNESS_DRIVE_FOLDER": folder_env}):
            return self.run_action("ledger", "export", **{"into": str(self.work), **args})

    def kept(self, result):
        """The whole upload call the harness kept for a copy: the answer names its tag on the title line."""
        (code,) = re.findall(r"^  title: harness-fill:([0-9a-f]{12})$", result.text, re.M)
        return fill.kept(self.port, code)["call"]

    def test_with_no_store_folder_nothing_is_copied(self):
        for result in (self.export(), self.export(folder="no")):
            self.assertTrue(result.is_error)
            self.assertIn("HARNESS_DRIVE_FOLDER", result.text)
        self.assertFalse((self.work / ".harness-export").exists())
        lost = self.export("folder-from-env-1", into=str(self.work / "none"))
        self.assertTrue(lost.is_error)
        self.assertIn("is not a folder", lost.text)

    def test_the_answer_is_the_drive_call_of_a_copy_that_holds_its_own_record(self):
        first = self.export("folder-from-env-1")
        self.assertFalse(first.is_error, first.text)
        self.assertIn("parentId = 'folder-from-env-1'", self.queries())  # its project folder is found (or made) first
        self.assertEqual(self.kept(first)["parentId"],  # the session's own folder in the harness project (plan 214)
                         {"storePath": [harness_project(), "sessions", own_folder("s-export-test")]})
        self.assertRegex(self.kept(first)["title"], r"^session-manual-\d{4}-\d\d-\d\d-\d{4}-1\.db\.xz$")
        result = self.export("folder-from-env-1", folder="folder-given-22", reason="push")
        self.assertFalse(result.is_error, result.text)
        self.assertEqual(self.kept(result)["parentId"], "folder-given-22")  # a folder given by hand: directly
        self.assertIn("create_file", result.text)
        (copy,) = (self.work / ".harness-export").glob("s-export-test__*.db.xz")  # one copy a session, xz
        self.assertRegex(copy.name,
                         r"^s-export-test__[0-9a-f]{6}-002__\d{8}T\d{6}Z__push__nocommit__s[0-9a-f]{8}\.db\.xz$")
        self.assertEqual((self.work / ".harness-export" / ".gitignore").read_text(encoding="utf-8"), "*\n")
        self.assertIn(copy.resolve().as_posix(), self.kept(result)["base64Content"])
        plain = self.work / "plain.db"
        plain.write_bytes(lzma.decompress(copy.read_bytes()))
        con = sqlite3.connect(plain)
        self.assertEqual(con.execute("SELECT uid FROM pl_logs").fetchall(), [("u",)])
        (text,) = con.execute("SELECT text FROM pl_notes WHERE kind = 'store.export' AND key = '2'").fetchone()
        con.close()
        inside = json.loads(text)  # the copy says by itself who made it, when and why
        self.assertEqual((inside["title"] + ".xz", inside["seq"], inside["session"], inside["reason"]),
                         (copy.name, 2, "s-export-test", "push"))
        self.assertTrue(self.export("folder-from-env-1", reason="later").is_error)

    def test_each_copy_goes_to_its_folder_of_the_project_tree(self):
        """s1.scope-folder and s1.short-name: a child's copies go to the subtask folder its brief names, a plan's (an
        orchestra parent's or a normal one's) to its plan folder while it is open and at its close, any other copy to
        its project's folder; each has a short Drive name. No copy goes to the db folder."""
        from harness.utils.plan import tickets
        sid, sub = "s-export-test", ["AISDLC", "P51-login", "api"]

        def ticket(**keys):
            self.port.write(lambda con, rec: tickets.save(con, {**tickets.blank(sid), **keys}))

        def placed(**args):
            result = self.export("1RootFolderId0001", **args)
            self.assertFalse(result.is_error, result.text)
            self.assertNotIn("db folder", result.text)
            kept = self.kept(result)
            return kept["parentId"]["storePath"][-1], kept["title"], result.text  # the folder's name, the title
        where, name, _ = placed(reason="stop")  # no plan, no role: the session's own folder (plan 214)
        self.assertEqual(where, own_folder(sid))
        self.assertRegex(name, r"^session-stop-\d{4}-\d\d-\d\d-\d{4}-\d+\.db\.xz$")
        ticket(draft="pd-abc", child={"name": "api", "draft": "pd-abc", "record": {"store": {"path": sub}}})
        for reason, word in (("stop", "stop"), ("turn-end", "turn"), ("handback", "handback"), ("push", "push")):
            where, name, text = placed(reason=reason)
            self.assertEqual(where, "api")
            self.assertTrue(name.startswith(f"child-{word}-"), name)
        self.assertIn("First find the store's folder AISDLC/P51-login/api", text)
        self.assertIn("title = 'AISDLC' and mimeType = 'application/vnd.google-apps.folder' and parentId = "
                      "'1RootFolderId0001'", self.queries())
        repos = {"probe": {"url": "https://github.com/gunnybd02/AISDLC"}}
        for plan, scope in (({"id": 51, "title": "Login", "children": [{"name": "api"}], "repos": repos}, "parent"),
                            ({"id": 52, "title": "Fix it", "repos": repos}, "plan")):
            ticket(draft="pd-abc", plan=plan)
            where, name, _ = placed(reason="plan-close")  # its close copy: its plan folder
            self.assertEqual(where, f"P{plan['id']}-{'login' if scope == 'parent' else 'fix-it'}")
            self.assertTrue(name.startswith(f"{scope}-close-"), name)
            for reason, word in (("turn-end", "turn"), ("push", "push")):  # while open: the session's own folder
                where, name, _ = placed(reason=reason)
                self.assertEqual(where, own_folder(sid))
                self.assertTrue(name.startswith(f"session-{word}-"), name)
        ticket(draft="pd-abc", plan={"id": 52, "title": "Fix it", "repos": repos}, state=tickets.CLOSED)
        where, name, _ = placed(reason="turn-end")  # the plan is closed: the session's own folder
        self.assertEqual(where, own_folder(sid))
        self.assertTrue(name.startswith("session-turn-"), name)

    def queries(self):
        """The search_files calls the harness kept (the answer holds only their fill tags)."""
        return "\n".join(json.loads(r["text"])["query"] for r in self.port.rows(
            "SELECT text FROM pl_notes WHERE kind = 'fill.call' AND target = 'search_files'"))

    def rows_of(self, result, sql):
        """The rows a copy holds, read from the gz file its upload call names."""
        path = self.kept(result)["base64Content"].split(":", 2)[2]  # sha256:<hex>:<path>
        plain = self.work / "read.db"
        plain.write_bytes(lzma.decompress(open(path, "rb").read()))
        con = sqlite3.connect(plain)
        try:
            return con.execute(sql).fetchall()
        finally:
            con.close()
            plain.unlink()

    def test_a_plan_copy_holds_from_the_newest_copy_before_its_plan(self):
        """s1.plan-slice: a plan copy holds the rows from the newest copy made before its plan's first event; with no
        such copy (none was made), the whole ledger, and the store's own rows."""
        from harness.utils.plan import tickets
        sid = "s-export-test"
        self.port.write(lambda con, rec: con.execute(
            "INSERT INTO pl_plan_events (plan_id, n, sid, event, at) VALUES ('pd-abc', 1, ?, 'presented', 5000)",
            (sid,)))
        self.port.write(lambda con, rec: con.execute("INSERT INTO pl_logs (uid, body, at) VALUES ('later', 'b', 6000)"))
        plan = {"id": 52, "title": "Fix it", "repos": {"probe": {"url": "https://github.com/gunnybd02/AISDLC"}}}
        self.port.write(lambda con, rec: tickets.save(con, {**tickets.blank(sid), "draft": "pd-abc", "plan": plan}))
        result = self.export("1RootFolderId0001", reason="plan-close")  # plan 214: only the close is a plan copy
        self.assertFalse(result.is_error, result.text)
        self.assertTrue(self.kept(result)["title"].startswith("plan-close-"))
        self.assertEqual(sorted(self.rows_of(result, "SELECT uid FROM pl_logs")), [("later",), ("u",)])  # no copy before
        kinds = {k for (k,) in self.rows_of(result, "SELECT kind FROM pl_notes")}
        self.assertTrue({"store.ledger", "store.export"} <= kinds)
        (record,) = self.rows_of(result, "SELECT text FROM pl_notes WHERE kind = 'store.export' ORDER BY at DESC LIMIT 1")
        self.assertNotIn("since", json.loads(record[0]))  # 0 (the whole ledger) when no copy came before the plan

    def test_a_session_copy_holds_only_what_is_new(self):
        """s1.session-delta: the first session copy is whole; once the store holds one, the next holds only rows from
        when that one was made."""
        from harness.utils.ledger import store
        first = self.export("1RootFolderId0001", reason="manual")
        self.assertEqual(self.rows_of(first, "SELECT uid FROM pl_logs"), [("u",)])  # whole: nothing stored yet
        name = self.kept(first)["title"]
        answer = {"id": "1StoredCopy00001", "title": name}
        store.uploaded(self.port, Event("PostToolUse", "mcp__Google_Drive__create_file", {"title": name},
                                        "s-export-test", "/w", answer))
        self.port.write(lambda con, rec: con.execute(
            "INSERT INTO pl_logs (uid, body, at) VALUES ('new', 'b', ?)", (int(time.time() * 1000) + 60000,)))
        second = self.export("1RootFolderId0001", reason="turn-end")
        self.assertEqual(self.rows_of(second, "SELECT uid FROM pl_logs"), [("new",)])

    def test_every_reason_a_harness_text_names_is_one_export_takes(self):
        """s1.export.stop-reason: the stop order asks for reason stop (live run 11: the child fell back to manual);
        export takes it and names the copy by it, and no harness text names a reason export refuses."""
        import re
        from pathlib import Path
        from harness.utils.ledger import store
        code = Path(__file__).resolve().parents[2]  # harness/
        named = {m for p in code.rglob("*.py") if "tests" not in p.parts
                 for m in re.findall(r"(?:\{reason: '|export\(reason=')([a-z-]+)'", p.read_text(encoding="utf-8"))}
        self.assertIn("stop", named)
        self.assertEqual(sorted(named - set(store.REASONS)), [])
        result = self.export("folder-from-env-1", reason="stop")
        self.assertFalse(result.is_error, result.text)
        self.assertEqual(len(list((self.work / ".harness-export").glob("*__stop__*.db.xz"))), 1)

    def test_without_into_the_copy_goes_to_the_folder_the_call_is_made_from(self):
        here = os.getcwd()
        self.addCleanup(os.chdir, here)
        os.chdir(self.work)
        with mock.patch.dict(os.environ, {"HARNESS_DRIVE_FOLDER": "folder-from-env-1"}):
            result = self.run_action("ledger", "export")
        self.assertFalse(result.is_error, result.text)
        self.assertEqual(len(list((self.work / ".harness-export").glob("*.db.xz"))), 1)

    def test_s1_store_every_sets_the_pace_and_the_status_shows_it(self):
        """s1.ledger.store-every (plan 219): store_every sets how many typed turns pass between two backups on this
        machine, refuses a bad number, and store_status shows the pace in force."""
        self.assertIn("every typed turn (the default)", self.run_action("ledger", "store_status").text)
        result = self.run_action("ledger", "store_every", turns=5)
        self.assertFalse(result.is_error, result.text)
        self.assertIn("Backup at a turn's end: every 5 typed turns (this machine's setting)", result.text)
        self.assertIn("every 5 typed turns (this machine's setting)", self.run_action("ledger", "store_status").text)
        for bad in (0, 101):
            refused = self.run_action("ledger", "store_every", turns=bad)
            self.assertTrue(refused.is_error, refused.text)
            self.assertIn("a whole number from 1 to 100", refused.text)
        self.assertTrue(self.run_action("ledger", "store_every").is_error)  # turns is needed
        self.assertIn("every 5 typed turns", self.run_action("ledger", "store_status").text)  # nothing changed

    def test_the_status_reads_the_store_and_the_note_follows_a_push_only_with_a_store(self):
        from harness.mcp.actions.ledger import STORE_NOTE, store_note
        from harness.utils.contracts import ActionContext
        self.export("folder-from-env-1")
        result = self.run_action("ledger", "store_status")
        self.assertFalse(result.is_error, result.text)
        self.assertIn("Newest copy made: 1 - s-export-test__", result.text)
        self.assertIn("Newest copy in the store: none.", result.text)
        self.assertEqual(store_note(ActionContext({"store": lambda: ""})), "")
        self.assertEqual(store_note(ActionContext({"store": lambda: "folder-id-123"})), STORE_NOTE)
        self.assertIn("ledger_write.export(reason='push')", STORE_NOTE)


class ChainAndAnnotateTest(unittest.TestCase):
    def setUp(self):
        import uuid
        self.root = copy_tree(self)  # a write action meets the real judge of this tree
        self.port = LedgerPort(self.root)
        self.port.touch_session("s1")

        def fill(con, rec):
            for n in (1, 2, 3):
                rec.insert(con, "rec_commits", {"plan_id": 1, "service": "r", "commit_sha": f"sha{n}", "at": n, "uid": uuid.uuid4().hex})
                rec.insert(con, "pl_file_grants", {"uid": uuid.uuid4().hex, "sid": "s1", "plan_id": 1, "op": "add",
                                                   "file": f"/r/f{n}.py", "why": "w", "at": n})
        self.port.write(fill)
        self.run = caller(self.root)

    def test_chain_check_passes_on_a_whole_ledger_and_names_the_table_and_row_of_an_edited_row(self):
        from harness.assemble.engine.checks import chains
        said = self.run("ledger", "chain_check").text
        self.assertIn("rec_commits: 3 row(s), whole", said)
        self.assertIn("pl_verify: 0 row(s), whole", said)
        self.assertTrue(said.endswith("Every chain is whole."))
        self.assertEqual(chains(self.root), [])
        self.port.write(lambda con, rec: con.execute("UPDATE rec_commits SET commit_sha = 'other' WHERE commit_sha = 'sha2'"))
        self.port.write(lambda con, rec: con.execute("UPDATE pl_file_grants SET why = 'changed' WHERE file = '/r/f3.py'"))
        said = self.run("ledger", "chain_check").text
        self.assertIn("rec_commits: 3 row(s), BROKEN at row 2", said)
        self.assertIn("pl_file_grants: 3 row(s), BROKEN at row 3", said)
        self.assertIn("rec_plans: 0 row(s), whole", said)
        self.assertIn("2 chain(s) broken: a row was changed after it was written.", said)
        self.assertEqual(chains(self.root), [
            "ledger: rec_commits row 2 breaks its hash chain (a row was changed after it was written)",
            "ledger: pl_file_grants row 3 breaks its hash chain (a row was changed after it was written)"])
        self.assertEqual(chains(tree(self, {})), [])  # a home with no ledger has no chain to report

    def test_annotate_keeps_a_row_marked_as_the_models_and_a_missing_field_keeps_nothing(self):
        key = "ghp_" + "a1B2c3D4" * 5  # the shape of a token, not one
        kept = self.run("ledger", "annotate", unit="plan", ref="pd-x" + "y" * 200, name="open:retry-after-deny",
                        identifier="pr-2026-11-16", label="seen", score=3, explanation="tried  the same\ntool again")
        self.assertEqual(kept.text[:5], "Kept:")
        self.assertFalse(self.run("ledger", "annotate", unit="turn", ref="7", name="n", identifier="i",
                                  explanation=f"the key {key}").is_error)
        rows = [dict(r) for r in self.port.rows("SELECT sid, unit, length(ref) AS ref, name, label, score, explanation, "
                                                "annotator, identifier FROM pl_annotations ORDER BY at, rowid")]
        self.assertEqual(rows[0], {"sid": "s1", "unit": "plan", "ref": 120, "name": "open:retry-after-deny", "label": "seen",
                                   "score": 3.0, "explanation": "tried the same tool again", "annotator": "LLM",
                                   "identifier": "pr-2026-11-16"})
        self.assertEqual((rows[1]["explanation"], rows[1]["score"], rows[1]["annotator"]), ("[redacted]", None, "LLM"))
        for bad, why in (({"unit": "plan", "ref": "x", "name": "n"}, "identifier"),
                         ({"unit": "plan", "ref": " ", "name": "n", "identifier": "i"}, "annotate needs ref"),
                         ({"unit": "repo", "ref": "x", "name": "n", "identifier": "i"}, "span, turn, session, plan")):
            result = self.run("ledger", "annotate", **bad)
            self.assertTrue(result.is_error)
            self.assertIn(why, result.text)
        self.assertEqual(len(rows), 2)
        self.assertEqual(self.port.rows("SELECT COUNT(*) AS n FROM pl_annotations")[0]["n"], 2)  # nothing more was kept


if __name__ == "__main__":
    unittest.main()
