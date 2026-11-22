"""h24.store-life: the ledger knows its copies. A copy has a record (ledger, number, session, reason, time, commit)
kept before it is made; the hook keeps that the store holds it when a Drive tool answers with the file; work is
unsaved while commits, plan events or pushes are in no copy the store holds; a turn is held once for the same work."""
import json
import unittest
from unittest import mock

from harness.assemble.engine.ports import LedgerPort
from harness.utils.contracts import Event
from harness.utils.ledger import layout, store
from harness.utils.orchestra import synced
from harness.tests import tree

DRIVE = "mcp__Google_Drive__create_file"


class StoreTest(unittest.TestCase):
    def setUp(self):
        self.port = LedgerPort(tree(self, {}))
        self.port.touch_session("s1")

    def commit(self, sha):
        self.port.write(lambda con, rec: rec.insert(con, "rec_commits", {
            "plan_id": 1, "service": "u", "commit_sha": sha, "at": len(sha), "uid": sha}))

    def upload(self, record, answer=None, tool=DRIVE):
        answer = {"id": "1AbCdEfGhIjKlMnOp", "title": record["title"]} if answer is None else answer
        return store.uploaded(self.port, Event("PostToolUse", tool, {"title": record["title"]}, "s1", "/w", answer))

    def test_the_store_keeps_its_db_and_tickets_folders_from_drives_answers(self):
        """s1.store.folders: a made folder, or a search listing under the store folder; never another name, type or
        parent; nothing without a store folder."""
        root, kind = "1RootFolderId0001", store.FOLDER_MIME

        def answer(tool, given, response):
            return store.placed(self.port, Event("PostToolUse", f"mcp__Google_Drive__{tool}", given, "s1", "/w",
                                                 response))
        with mock.patch.dict("os.environ", {store.ENV: root}):
            self.assertEqual(store.place(self.port, "db"), "")
            made = {"id": "1DbFolderId000001", "title": "db", "mimeType": kind, "parentId": root}
            self.assertEqual(answer("create_file", {"title": "db"}, made), ["The store's db folder is Drive folder "
                                                                           "1DbFolderId000001."])
            self.assertEqual(store.place(self.port, "db"), "1DbFolderId000001")
            self.assertEqual(answer("create_file", {"title": "db"}, made), [])  # kept once
            listing = json.dumps({"files": [{"id": "1TicketsFolder001", "title": "tickets", "mimeType": kind}]})
            answer("search_files", {"query": f"title = 'tickets' and parentId = '{root}'"}, listing)
            self.assertEqual(store.place(self.port, "tickets"), "1TicketsFolder001")
            for bad in ({**made, "id": "1OtherParent00001", "parentId": "1ElsewhereFolder1"},
                        {**made, "id": "1NotAFolder000001", "mimeType": "text/csv"},
                        {**made, "id": "1OtherName0000001", "title": "dbx"}):
                self.assertEqual(answer("create_file", {}, bad), [])
            self.assertEqual(answer("search_files", {"query": "title = 'tickets'"},
                                    {"files": [{"id": "1Unrooted00000001", "title": "tickets", "mimeType": kind}]}), [])
            self.assertEqual(store.place(self.port, "db"), "1DbFolderId000001")
            self.assertIn(f"parentId = '{root}'", store.find_or_make("db", root))
        self.assertEqual(store.place(self.port, "db"), "")  # no store folder set

    def test_the_store_keeps_each_level_of_a_project_plan_and_subtask_path(self):
        """s1.store.paths: layout.plan_path names store/<project>/P<plan>-<title>/<child>; path_words asks for each
        level not known yet; a level is kept only when its name is on an asked path and its parent is a folder the
        store knows."""
        root, kind = "1RootFolderId0001", store.FOLDER_MIME
        self.assertEqual(layout.plan_path("https://github.com/gunnybd02/AISDLC.git", 51, "Live run 12: a Haiku child!",
                                         "count"), ["AISDLC", "P51-live-run-12-a-haiku-child", "count"])
        self.assertEqual(layout.plan_path("git@github.com:o/shop", 7, "Login page"), ["shop", "P7-login-page"])

        def answer(given, response):
            return layout.placed(self.port, Event("PostToolUse", "mcp__Google_Drive__search_files", given, "s1", "/w",
                                                 response))
        names = ["AISDLC", "P51-login", "api"]
        with mock.patch.dict("os.environ", {store.ENV: root}):
            self.assertEqual(answer({}, {"id": "1StrayFolder00001", "title": "AISDLC", "mimeType": kind,
                                         "parentId": root}), [])  # not asked yet
            words, target = layout.path_words(self.port, "s1", names)
            self.assertIn(f"1. search_files with the query: title = 'AISDLC' and mimeType = '{kind}' and parentId = "
                          f"'{root}'", words)
            self.assertIn("parentId = '<the id Drive gave for P51-login>'", words)
            self.assertEqual(target, "<the id Drive gave for api>")
            project = {"id": "1ProjectFolder001", "title": "AISDLC", "mimeType": kind, "parentId": root}
            self.assertEqual(answer({}, project), ["The store's AISDLC folder is Drive folder 1ProjectFolder001."])
            self.assertEqual(layout.held_path(self.port, names), ("1ProjectFolder001", 1))
            listing = json.dumps({"files": [{"id": "1PlanFolder000001", "title": "P51-login", "mimeType": kind}]})
            answer({"query": "title = 'P51-login' and parentId = '1ProjectFolder001'"}, listing)  # parent from the call
            self.assertEqual(answer({}, {"id": "1OtherPlan0000001", "title": "P51-login", "mimeType": kind,
                                         "parentId": "1ProjectFolder001"}), [])  # the first one seen counts
            answer({}, {"id": "1Elsewhere0000001", "title": "api", "mimeType": kind, "parentId": "1UnknownParent001"})
            self.assertEqual(layout.held_path(self.port, names), ("1PlanFolder000001", 2))
            words, _ = layout.path_words(self.port, "s1", names)
            self.assertTrue(words.startswith("First find the store's folder AISDLC/P51-login/api"))
            self.assertIn("3. search_files with the query: title = 'api'", words)
            self.assertNotIn("1. search_files", words)
            answer({}, {"id": "1ApiFolder0000001", "title": "api", "mimeType": kind, "parentId": "1PlanFolder000001"})
            self.assertEqual(layout.path_words(self.port, "s1", names), ("", "1ApiFolder0000001"))
        self.assertEqual(layout.held_path(self.port, names), ("", 0))  # no store folder set

    def test_a_copy_has_a_record_and_a_name_that_say_who_and_when(self):
        self.commit("abcdef0123456789")
        first = store.begin(self.port, "session_01AB", "push", {"repo": "app", "branch": "work"}, now=0)
        second = store.begin(self.port, "session_01AB", "turn-end", now=60)
        ledger = first["ledger"]
        self.assertEqual((first["seq"], second["seq"], second["ledger"]), (1, 2, ledger))  # one ledger, numbered copies
        self.assertEqual(first["title"],
                         f"session-01AB__{ledger[:6]}-001__19700101T000000Z__push__abcdef0__{first['schema']}.db")
        self.assertIn(f"__{ledger[:6]}-002__19700101T000100Z__turn-end__", second["title"])
        (row,) = self.port.rows("SELECT text FROM pl_notes WHERE kind = 'store.export' AND key = '1'")
        kept = json.loads(row["text"])  # the record is in the ledger, so the copy made next holds it
        self.assertEqual({k: kept[k] for k in ("ledger", "seq", "session", "reason", "commit", "repo", "branch", "mark")},
                         {"ledger": ledger, "seq": 1, "session": "session_01AB", "reason": "push",
                          "commit": "abcdef0", "repo": "app", "branch": "work", "mark": [1, 0, 0]})
        self.assertEqual(len(self.port.rows("SELECT 1 AS x FROM pl_notes WHERE kind = 'store.ledger'")), 1)

    def test_the_store_holds_a_copy_only_when_drive_answers_with_its_file(self):
        record = store.begin(self.port, "s1", "manual")
        refused = f"Nothing was uploaded: /w/.harness-export/{record['title']} either does not exist or can't be sent"
        for answer, tool in ((refused, DRIVE), ({"id": "1AbCdEfGhIjKlMnOp", "title": "other.db"}, DRIVE),
                             ({"title": record["title"]}, DRIVE), (None, "mcp__Google_Drive__search_files"),
                             (None, "create_file")):
            with self.subTest(answer=answer, tool=tool):
                self.assertEqual(self.upload(record, answer, tool), [])
        self.assertIsNone(store.saved(self.port))
        text = json.dumps({"id": "1AbCdEfGhIjKlMnOp", "title": record["title"], "fileSize": "9"})
        for answer in ([{"type": "text", "text": text}], text):  # as a tool's content blocks, or as plain text
            self.assertEqual(self.upload(record, answer), [f"The store holds copy 1 of this ledger: {record['title']}."])
        held = store.saved(self.port)
        self.assertEqual((held["seq"], held["title"], held["file_id"]), (1, record["title"], "1AbCdEfGhIjKlMnOp"))
        second = store.begin(self.port, "s1", "manual")  # a connector Claude Code names by its id, a plain JSON answer
        by_id = "mcp__caaed075-fab9-4852-ba97-a638e8eac9e4__create_file"
        text = json.dumps({"fileSize": "409600", "id": "1o4T5wPp6eX9DAvKctWEdmzH8bD6", "title": second["title"]},
                          separators=(",", ":"))
        self.assertEqual(self.upload(second, text, by_id), [f"The store holds copy 2 of this ledger: {second['title']}."])
        self.assertEqual(store.saved(self.port)["file_id"], "1o4T5wPp6eX9DAvKctWEdmzH8bD6")
        self.assertEqual(len(self.port.rows("SELECT 1 AS x FROM pl_notes WHERE kind = 'store.uploaded'")), 2)

    def test_a_gzipped_copy_is_the_copy_of_its_name(self):
        """s1.store.gz: Drive answering with <name>.db.gz records copy <name>.db as held; a child copy .db.gz is
        found by the parent's search."""
        record = store.begin(self.port, "s1", "manual")
        packed = record["title"] + ".gz"
        answer = {"id": "1GzCopyFileId0001", "title": packed}
        notes = store.uploaded(self.port, Event("PostToolUse", DRIVE, {"title": packed}, "s1", "/w", answer))
        self.assertEqual(notes, [f"The store holds copy 1 of this ledger: {packed}."])
        self.assertEqual(store.saved(self.port)["seq"], 1)
        self.assertEqual(store.unsaved(self.port), [])
        child = "session-c1__abcdef-002__20261118T000000Z__handback__orch.pd-x1.api__1234567__s0123abcd.db"
        self.assertEqual(synced.COPY.match(child + ".gz")["name"], "api")
        self.assertEqual(synced.COPY.match(child)["name"], "api")  # the copies made before stay readable

    def test_a_copy_uploaded_by_its_short_name_is_held_once(self):
        """s1.short-name: the record keeps the short Drive name; Drive answering with it records that copy as held,
        once, and two copies of the same minute keep their own names (the copy number)."""
        first = store.begin(self.port, "s1", "turn-end", now=0,
                            name=lambda seq, ms: layout.short_name("child", "turn-end", ms, seq))
        second = store.begin(self.port, "s1", "turn-end", now=1,
                             name=lambda seq, ms: layout.short_name("child", "turn-end", ms, seq))
        self.assertEqual((first["name"], second["name"]),
                         ("child-turn-1970-01-01-0000-1.db.gz", "child-turn-1970-01-01-0000-2.db.gz"))
        answer = {"id": "1ShortNameFile001", "title": second["name"]}
        event = Event("PostToolUse", DRIVE, {"title": second["name"]}, "s1", "/w", answer)
        self.assertEqual(store.uploaded(self.port, event), [f"The store holds copy 2 of this ledger: {second['name']}."])
        store.uploaded(self.port, event)
        self.assertEqual(len(self.port.rows("SELECT 1 AS x FROM pl_notes WHERE kind = 'store.uploaded'")), 1)
        self.assertEqual((store.saved(self.port)["seq"], store.saved(self.port)["title"]), (2, second["name"]))
        self.assertEqual(layout.short_name("plan", "plan-close", 0, 7), "plan-close-1970-01-01-0000-7.db.gz")

    def test_work_is_unsaved_until_a_copy_made_after_it_is_in_the_store(self):
        self.assertEqual(store.unsaved(self.port), [])  # an empty ledger owes nothing
        self.commit("aaaaaaa1")
        self.commit("bbbbbbb2")
        self.assertEqual(store.unsaved(self.port), ["2 commit(s)"])
        record = store.begin(self.port, "s1", "turn-end")
        self.assertEqual(store.unsaved(self.port), ["2 commit(s)"])  # made, not uploaded yet
        self.upload(record)
        self.assertEqual(store.unsaved(self.port), [])
        self.commit("ccccccc3")
        self.assertEqual(store.unsaved(self.port), ["1 commit(s)"])  # newer work than the copy the store holds

    def test_a_turn_is_held_once_for_the_same_work(self):
        self.commit("aaaaaaa1")
        self.assertEqual(store.owed(self.port), ["1 commit(s)"])
        store.asked(self.port, "s1")
        self.assertEqual(store.owed(self.port), [])  # the session could not upload: it is not asked again
        self.commit("bbbbbbb2")
        self.assertEqual(store.owed(self.port), ["2 commit(s)"])  # new work asks again

    def test_the_status_says_what_the_store_holds_and_what_waits(self):
        with mock.patch.dict("os.environ", {store.ENV: ""}):
            self.assertIn("Store folder: not set (HARNESS_DRIVE_FOLDER).", store.status(self.port))
        self.commit("aaaaaaa1")
        record = store.begin(self.port, "s1", "push")
        self.upload(record)
        self.commit("bbbbbbb2")
        with mock.patch.dict("os.environ", {store.ENV: "folder-id-123"}):
            lines = store.status(self.port).splitlines()
        self.assertEqual(lines[0], "Store folder: set.")
        self.assertEqual(lines[1], f"Ledger: {record['ledger']}.")
        self.assertEqual(lines[3], f"Newest copy in the store: 1 - {record['title']} (Drive file 1AbCdEfGhIjKlMnOp).")
        self.assertEqual(lines[4], "Not in the store yet: 1 commit(s).")


if __name__ == "__main__":
    unittest.main()
