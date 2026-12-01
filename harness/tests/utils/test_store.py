"""h24.store-life: the ledger knows its copies. A copy has a record (ledger, number, session, reason, time, commit)
kept before it is made; the hook keeps that the store holds it when a Drive tool answers with the file; work is
unsaved while commits, plan events or pushes are in no copy the store holds; a turn is held once for the same work."""
import base64
import json
import os
import re
import shutil
import tempfile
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
        self.work = tempfile.mkdtemp()  # the session's working folder: its .harness-export/ holds the local copies
        self.addCleanup(shutil.rmtree, self.work, True)

    def commit(self, sha):
        self.port.write(lambda con, rec: rec.insert(con, "rec_commits", {
            "plan_id": 1, "service": "u", "commit_sha": sha, "at": len(sha), "uid": sha}))

    def upload(self, record, answer=None, tool=DRIVE, given=None):
        """The hook for the create_file call of a record's copy; given is the call's base64Content (None: no content)."""
        answer = {"id": "1AbCdEfGhIjKlMnOp", "title": record["title"]} if answer is None else answer
        call = {"title": record["title"], **({"base64Content": given} if given is not None else {})}
        return store.uploaded(self.port, Event("PostToolUse", tool, call, "s1", self.work, answer))

    def local(self, record, size, folder=None):
        """The local gzipped copy of a record, of size bytes: where export.py puts it, or in folder. Returns its path."""
        folder = folder or os.path.join(self.work, store.COPY_FOLDER)
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, record["title"] + ".xz")
        with open(path, "wb") as copy:
            copy.write(b"x" * size)
        return path

    def named(self, path):
        """The call's base64Content for the file at path: its sha256 reference (utils/ledger/export.py kept_call)."""
        return f"sha256:{'ab' * 32}:{path}"

    def answer(self, record, size):
        """Drive's answer to the create_file call of a record's copy, holding fileSize size."""
        return {"id": "1AbCdEfGhIjKlMnOp", "title": record["title"], "fileSize": str(size)}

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
            (kept,) = [r for r in self.port.rows("SELECT text FROM pl_notes WHERE kind = 'fill.call' AND target = "
                                                 "'search_files'")]
            self.assertIn(f"title = 'AISDLC' and mimeType = '{kind}' and parentId = '{root}'", kept["text"])
            self.assertIn("Level 1 of 3, AISDLC", words)
            self.assertNotIn("<the id Drive gave", words)
            self.assertEqual(target, "<the id Drive gave for api>")
            project = {"id": "1ProjectFolder001", "title": "AISDLC", "mimeType": kind, "parentId": root}
            (note,) = answer({}, project)
            self.assertTrue(note.startswith("The store's AISDLC folder is Drive folder 1ProjectFolder001."))
            self.assertIn("Level 2 of 3, P51-login", note)
            self.assertEqual(layout.held_path(self.port, names), ("1ProjectFolder001", 1))
            listing = json.dumps({"files": [{"id": "1PlanFolder000001", "title": "P51-login", "mimeType": kind}]})
            answer({"query": "title = 'P51-login' and parentId = '1ProjectFolder001'"}, listing)  # parent from the call
            self.assertEqual(answer({}, {"id": "1OtherPlan0000001", "title": "P51-login", "mimeType": kind,
                                         "parentId": "1ProjectFolder001"}), [])  # the first one seen counts
            answer({}, {"id": "1Elsewhere0000001", "title": "api", "mimeType": kind, "parentId": "1UnknownParent001"})
            self.assertEqual(layout.held_path(self.port, names), ("1PlanFolder000001", 2))
            words, _ = layout.path_words(self.port, "s1", names)
            self.assertTrue(words.startswith("First find the store's folder AISDLC/P51-login/api"))
            self.assertIn("Level 3 of 3, api", words)
            self.assertNotIn("Level 1 of", words)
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
                          "commit": "abcdef0", "repo": "app", "branch": "work", "mark": [1, 0, 0, 0]})  # 4th: user turns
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
        path = self.local(record, 9)
        text = json.dumps({"id": "1AbCdEfGhIjKlMnOp", "title": record["title"], "fileSize": "9"})
        for answer in ([{"type": "text", "text": text}], text):  # as a tool's content blocks, or as plain text
            self.assertEqual(self.upload(record, answer, given=self.named(path)),
                             [f"The store holds copy 1 of this ledger: {record['title']}."])
        held = store.saved(self.port)
        self.assertEqual((held["seq"], held["title"], held["file_id"]), (1, record["title"], "1AbCdEfGhIjKlMnOp"))
        second = store.begin(self.port, "s1", "manual")  # a connector Claude Code names by its id, a plain JSON answer
        path = self.local(second, 409600)
        by_id = "mcp__caaed075-fab9-4852-ba97-a638e8eac9e4__create_file"
        text = json.dumps({"fileSize": "409600", "id": "1o4T5wPp6eX9DAvKctWEdmzH8bD6", "title": second["title"]},
                          separators=(",", ":"))
        self.assertEqual(self.upload(second, text, by_id, given=self.named(path)),
                         [f"The store holds copy 2 of this ledger: {second['title']}."])
        self.assertEqual(store.saved(self.port)["file_id"], "1o4T5wPp6eX9DAvKctWEdmzH8bD6")
        self.assertEqual(len(self.port.rows("SELECT 1 AS x FROM pl_notes WHERE kind = 'store.uploaded'")), 2)

    def test_sizecheck_ac1_a_drive_answer_with_the_local_copys_size_is_recorded_as_a_copy(self):
        """p110.sizecheck.ac1: a Drive answer whose fileSize equals the local copy's size is recorded as a copy."""
        record = store.begin(self.port, "s1", "manual")
        path = self.local(record, 9)
        answer = {"id": "1AbCdEfGhIjKlMnOp", "title": record["title"], "fileSize": "9"}
        self.assertEqual(self.upload(record, answer, given=self.named(path)),
                         [f"The store holds copy 1 of this ledger: {record['title']}."])
        self.assertEqual(store.saved(self.port)["file_id"], "1AbCdEfGhIjKlMnOp")

    def test_sizecheck_ac2_a_drive_answer_with_another_size_is_not_recorded(self):
        """p110.sizecheck.ac2: a Drive answer with another fileSize is not recorded; the note names both sizes and says
        to export again."""
        record = store.begin(self.port, "s1", "manual")
        path = self.local(record, 9)
        answer = {"id": "1AbCdEfGhIjKlMnOp", "title": record["title"], "fileSize": "12"}
        (note,) = self.upload(record, answer, given=self.named(path))
        self.assertIn("12 bytes", note)
        self.assertIn("9 bytes", note)
        self.assertIn("export again", note.lower())
        self.assertIsNone(store.saved(self.port))
        self.assertEqual(self.port.rows("SELECT 1 AS x FROM pl_notes WHERE kind = 'store.uploaded'"), [])

    def test_sizecheck_ac3_a_drive_answer_with_no_filesize_is_recorded_as_before(self):
        """p110.sizecheck.ac3: a Drive answer with no fileSize is recorded as before."""
        record = store.begin(self.port, "s1", "manual")  # no local copy is needed: the answer says no size
        self.assertEqual(self.upload(record), [f"The store holds copy 1 of this ledger: {record['title']}."])
        self.assertEqual(store.saved(self.port)["file_id"], "1AbCdEfGhIjKlMnOp")

    def test_sizefix_ac1_the_local_size_is_that_of_the_file_the_upload_call_names(self):
        """p110.sizefix.ac1: the local size is that of the file the upload call names: its sha256 reference's path, or
        its inline base64's length; the working folder's copy of another size is not the one measured."""
        decoy = store.begin(self.port, "s1", "manual")
        self.local(decoy, 12)  # the working folder's copy, not named by the call
        record = store.begin(self.port, "s1", "manual")
        path = self.local(record, 9, folder=tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, os.path.dirname(path), True)
        (note,) = self.upload(record, self.answer(record, 12), given=self.named(path))
        self.assertIn("12 bytes", note)
        self.assertIn("9 bytes", note)
        self.assertEqual(self.upload(record, self.answer(record, 9), given=self.named(path)),
                         [f"The store holds copy 2 of this ledger: {record['title']}."])
        inline = store.begin(self.port, "s1", "manual")
        self.local(inline, 12)  # the working folder's copy again: the call's inline content is 9 bytes
        body = base64.b64encode(b"x" * 9).decode()
        self.assertEqual(self.upload(inline, self.answer(inline, 9), given=body),
                         [f"The store holds copy 3 of this ledger: {inline['title']}."])
        wrong = store.begin(self.port, "s1", "manual")
        (note,) = self.upload(wrong, self.answer(wrong, 12), given=body)
        self.assertIn("9 bytes", note)
        self.assertEqual(self.port.rows("SELECT 1 AS x FROM pl_notes WHERE kind = 'store.uploaded' AND key = '4'"), [])

    def test_sizefix_ac2_a_copy_exported_outside_the_working_folder_is_recorded_when_sizes_match(self):
        """p110.sizefix.ac2: a copy exported outside the session's working folder is recorded when Drive's size matches."""
        outside = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, outside, True)
        record = store.begin(self.port, "s1", "manual")
        path = self.local(record, 9, folder=outside)
        self.assertEqual(self.upload(record, self.answer(record, 9), given=self.named(path)),
                         [f"The store holds copy 1 of this ledger: {record['title']}."])
        self.assertEqual(store.saved(self.port)["seq"], 1)
        other = store.begin(self.port, "s1", "manual")
        path = self.local(other, 9, folder=outside)
        (note,) = self.upload(other, self.answer(other, 12), given=self.named(path))
        self.assertIn("export again", note.lower())
        self.assertEqual(store.saved(self.port)["seq"], 1)  # the mismatched copy is not held

    def test_sizefix_ac3_when_the_local_size_cannot_be_known_the_copy_is_recorded_as_before(self):
        """p110.sizefix.ac3: when the local size cannot be known, the copy is recorded as before, not refused."""
        missing = store.begin(self.port, "s1", "manual")  # the call names a file that is not there
        gone = os.path.join(self.work, "gone", missing["title"] + ".xz")
        self.assertEqual(self.upload(missing, self.answer(missing, 9), given=self.named(gone)),
                         [f"The store holds copy 1 of this ledger: {missing['title']}."])
        bare = store.begin(self.port, "s1", "manual")  # the call names no content at all
        self.assertEqual(self.upload(bare, self.answer(bare, 12)),
                         [f"The store holds copy 2 of this ledger: {bare['title']}."])
        broken = store.begin(self.port, "s1", "manual")  # the content is not base64 and names no file
        self.assertEqual(self.upload(broken, self.answer(broken, 12), given="not base64 !!"),
                         [f"The store holds copy 3 of this ledger: {broken['title']}."])
        self.assertEqual(len(self.port.rows("SELECT 1 AS x FROM pl_notes WHERE kind = 'store.uploaded'")), 3)

    def test_an_xz_copy_is_the_copy_of_its_name(self):
        """p134.xzcopy.ac3: Drive answering with <name>.db.xz records copy <name>.db as held, as .db.gz does (ac6)."""
        record = store.begin(self.port, "s1", "manual")
        packed = record["title"] + ".xz"
        answer = {"id": "1XzCopyFileId0001", "title": packed}
        notes = store.uploaded(self.port, Event("PostToolUse", DRIVE, {"title": packed}, "s1", "/w", answer))
        self.assertEqual(notes, [f"The store holds copy 1 of this ledger: {packed}."])
        self.assertEqual(store.saved(self.port)["seq"], 1)
        self.assertEqual(store.unsaved(self.port), [])

    def test_a_gzipped_copy_is_the_copy_of_its_name(self):
        """s1.store.gz: Drive answering with <name>.db.gz records copy <name>.db as held; a child copy .db.gz is
        found by the parent's search."""
        record = store.begin(self.port, "s1", "manual")
        packed = record["title"] + ".xz"
        answer = {"id": "1GzCopyFileId0001", "title": packed}
        notes = store.uploaded(self.port, Event("PostToolUse", DRIVE, {"title": packed}, "s1", "/w", answer))
        self.assertEqual(notes, [f"The store holds copy 1 of this ledger: {packed}."])
        self.assertEqual(store.saved(self.port)["seq"], 1)
        self.assertEqual(store.unsaved(self.port), [])
        child = layout.short_name("child", "handback", 0, 2)
        self.assertEqual(synced.COPY.match(child)["stamp"], "1970-01-01-0000")  # the parent reads a child copy's time

    def test_a_copy_uploaded_by_its_short_name_is_held_once(self):
        """s1.short-name: the record keeps the short Drive name; Drive answering with it records that copy as held,
        once, and two copies of the same minute keep their own names (the copy number)."""
        first = store.begin(self.port, "s1", "turn-end", now=0,
                            name=lambda seq, ms: layout.short_name("child", "turn-end", ms, seq))
        second = store.begin(self.port, "s1", "turn-end", now=1,
                             name=lambda seq, ms: layout.short_name("child", "turn-end", ms, seq))
        self.assertEqual((first["name"], second["name"]),
                         ("child-turn-1970-01-01-0000-1.db.xz", "child-turn-1970-01-01-0000-2.db.xz"))
        answer = {"id": "1ShortNameFile001", "title": second["name"]}
        event = Event("PostToolUse", DRIVE, {"title": second["name"]}, "s1", "/w", answer)
        self.assertEqual(store.uploaded(self.port, event), [f"The store holds copy 2 of this ledger: {second['name']}."])
        store.uploaded(self.port, event)
        self.assertEqual(len(self.port.rows("SELECT 1 AS x FROM pl_notes WHERE kind = 'store.uploaded'")), 1)
        self.assertEqual((store.saved(self.port)["seq"], store.saved(self.port)["title"]), (2, second["name"]))
        self.assertEqual(layout.short_name("plan", "plan-close", 0, 7), "plan-close-1970-01-01-0000-7.db.xz")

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

    # p97.folderfill: short calls the hook fills
    def asked(self, names):
        """The words and kept calls for a path with its first level (AISDLC) known under the store folder."""
        self.root, self.kind = "1RootFolder000001", store.FOLDER_MIME
        env = mock.patch.dict("os.environ", {store.ENV: self.root})
        env.start()
        self.addCleanup(env.stop)
        layout.path_words(self.port, "s1", names)
        self.drive(layout.placed, {"id": "1AisdlcFolder001", "title": "AISDLC", "mimeType": self.kind,
                                   "parentId": self.root})
        return layout.path_words(self.port, "s1", names)

    def drive(self, fn, response, given=None, tool="mcp__Google_Drive__search_files"):
        return fn(self.port, Event("PostToolUse", tool, given or {}, "s1", "/w", response))

    def kept(self, tool):
        return [json.loads(r["text"]) for r in self.port.rows(
            "SELECT text FROM pl_notes WHERE kind = 'fill.call' AND target = ? ORDER BY rowid", (tool,))]

    def test_ac1_path_words_for_a_known_project_gives_short_calls_for_the_plan_level_only(self):
        """p97.folderfill.ac1: path_words for AISDLC/P9-t with AISDLC known gives short search_files and create_file
        calls for P9-t only."""
        words, _ = self.asked(["AISDLC", "P9-t"])
        self.assertIn("Level 2 of 2, P9-t", words)
        self.assertNotIn("Level 1", words)
        self.assertEqual(len(re.findall(r"harness-fill:[0-9a-f]{12}", words)), 2)
        self.assertIn("search_files with query: harness-fill:", words)
        self.assertIn("create_file with title: harness-fill:", words)
        self.assertNotIn("mimeType", words)  # the long words stay in the ledger

    def test_ac2_the_kept_calls_name_the_real_id_of_the_known_parent(self):
        """p97.folderfill.ac2: their kept calls name AISDLC's real Drive id as parent, no answer holds <the id Drive
        gave for ...>."""
        words, parent = self.asked(["AISDLC", "P9-t"])
        search, create = self.kept("search_files")[-1], self.kept("create_file")[-1]
        self.assertIn("title = 'P9-t'", search["query"])
        self.assertIn("parentId = '1AisdlcFolder001'", search["query"])
        self.assertEqual(create, {"title": "P9-t", "contentMimeType": self.kind, "parentId": "1AisdlcFolder001"})
        self.assertNotIn("<the id Drive gave", words)

    def test_ac3_a_recorded_level_gives_the_next_levels_short_calls(self):
        """p97.folderfill.ac3: after a Drive answer records P9-t, placed's note gives the short calls for the next level
        under its new id."""
        self.asked(["AISDLC", "P9-t", "kid"])
        (note,) = self.drive(layout.placed, {"id": "1PlanFolder00009", "title": "P9-t", "mimeType": self.kind,
                                             "parentId": "1AisdlcFolder001"})
        self.assertIn("Level 3 of 3, kid", note)
        self.assertNotIn("<the id Drive gave", note)
        self.assertIn("parentId = '1PlanFolder00009'", self.kept("search_files")[-1]["query"])
        self.assertEqual(self.kept("create_file")[-1]["parentId"], "1PlanFolder00009")
        (last,) = self.drive(layout.placed, {"id": "1KidFolder000009", "title": "kid", "mimeType": self.kind,
                                             "parentId": "1PlanFolder00009"})
        self.assertEqual(last, "The store's kid folder is Drive folder 1KidFolder000009.")  # nothing deeper

    def test_ac4_the_tickets_answer_gives_each_upload_as_a_short_call_with_a_store_path(self):
        """p97.folderfill.ac4: the tickets answer gives each ticket.csv upload as a short create_file call whose kept
        parentId is a storePath."""
        from harness.utils.orchestra import issues
        self.asked(["AISDLC", "P9-t"])
        plan = {"id": 9, "title": "t", "repos": {"u": {"url": "https://github.com/o/AISDLC"}}}
        files = {"kid": {"title": "d__kid__s.csv", "drive": "ticket.csv", "sha256": "ab" * 32, "path": "/w/t.csv"}}
        text = issues.upload_words(self.port, "s1", plan, files, self.root)
        self.assertRegex(text, r"create_file with title: harness-fill:[0-9a-f]{12}")
        self.assertNotIn("base64Content", text)
        self.assertNotIn("<the id Drive gave", text)
        call = self.kept("create_file")[-1]
        self.assertEqual(call["parentId"], {"storePath": ["AISDLC", "P9-t", "kid"]})
        self.assertEqual((call["title"], call["base64Content"]), ("ticket.csv", f"sha256:{'ab' * 32}:/w/t.csv"))

    def test_ac5_each_short_call_sent_through_the_hook_is_filled_and_allowed(self):
        """p97.folderfill.ac5: each of these short calls, sent through the hook, is filled with its kept call and
        allowed."""
        from harness.tests.e2e import copy_tree, git_repo
        from harness.assemble.engine.build import run_hook
        claude_dir, repo = copy_tree(self), git_repo(self, {"a.py": "X = 1\n"})
        self.port = LedgerPort(claude_dir)
        self.port.touch_session("s1")
        words, _ = self.asked(["AISDLC", "P9-t"])
        tags = re.findall(r"(?:query|title): (harness-fill:[0-9a-f]{12})", words)
        self.assertEqual(len(tags), 2)

        def send(tool, given):
            payload = {"hook_event_name": "PreToolUse", "tool_name": "mcp__Google_Drive__" + tool,
                       "tool_input": given, "session_id": "s1", "cwd": str(repo)}
            return json.loads(run_hook(json.dumps(payload), claude_dir))["hookSpecificOutput"]
        found = send("search_files", {"query": tags[0]})
        self.assertEqual(found["permissionDecision"], "allow", found)
        self.assertIn("parentId = '1AisdlcFolder001'", found["updatedInput"]["query"])
        made = send("create_file", {"title": tags[1]})
        self.assertEqual(made["permissionDecision"], "allow", made)
        self.assertEqual(made["updatedInput"]["parentId"], "1AisdlcFolder001")


class NoDriveIdTest(unittest.TestCase):
    def test_s2_the_store_folder_id_is_in_no_file_of_the_repository(self):
        """s2.store.id-in-no-file (plan 215): the store folder id this machine uses (HARNESS_DRIVE_FOLDER) is in no
        text file under harness/ or .claude/docs, as the user asked; skipped where it is not set (CI)."""
        from harness.tests import CODE_DIR, USER_STORE as real
        self.assertTrue(real or self.skipTest("no store folder id is set on this machine"))
        files = [f for root in ("harness", ".claude/docs") for f in (CODE_DIR / root).rglob("*.*") if f.is_file()
                 and "__pycache__" not in f.parts and f.suffix in (".py", ".md", ".json", ".csv", ".txt", ".sql")]
        self.assertEqual([str(f.relative_to(CODE_DIR)) for f in files if real in f.read_text("utf-8", "ignore")], [])


if __name__ == "__main__":
    unittest.main()
