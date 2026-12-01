"""p102.copies: each ledger row is in one stored copy; a session's copies go to <project>/sessions/; a copy's slice
starts where the copy it follows was made, or at its plan's first event for a child."""
import json
from unittest import mock
import unittest

from harness.assemble.engine.ports import LedgerPort
from harness.utils.contracts import Event
from harness.utils.ledger import layout, store
from harness.utils.ledger.db import LedgerError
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

    def test_short_name_is_an_xz_name(self):
        """p134.xzcopy.ac2: short_name gives <scope>-<why>-<UTC date>-<time>-<number>.db.xz."""
        self.assertEqual(layout.short_name("child", "handback", 0, 12), "child-handback-1970-01-01-0000-12.db.xz")

    def test_ac1_a_session_copy_goes_to_the_project_sessions_folder(self):
        """AC1: scope_path with no plan open gives ('session', [<project>, 'sessions', <its folder>]): session copies go
        to <project>/sessions/<platform id>/ (plan 214)"""
        with mock.patch.dict("os.environ", {"CLAUDE_CODE_REMOTE_SESSION_ID": "cse_01ABC"}):
            self.assertEqual(layout.scope_path(None, "turn-end", REPO, "s1"),
                             ("session", ["AISDLC", "sessions", "session_01ABC"]))
            self.assertEqual(layout.scope_path({}, "push", REPO), ("session", ["AISDLC", "sessions", "session_01ABC"]))

    def test_s3_every_copy_but_a_close_or_a_childs_goes_to_the_sessions_own_folder(self):
        """s3.layout.session-folder (plan 214): turn-end, push and manual copies, open-plan ones too, go to the
        session's own folder; close and child copies keep their folders."""
        plan = {"type": "ApprovedPlan", "id": 85, "title": "t", "plan_id": "pd-a",
                "repos": {"h": {"url": "https://github.com/o/harness"}}}
        open_ = {"state": "open", "phase": "execute", "plan": plan, "rootId": 85}
        parent = {**open_, "plan": {**plan, "children": [{"name": "api"}]}}
        with mock.patch.dict("os.environ", {"CLAUDE_CODE_REMOTE_SESSION_ID": ""}):
            for reason in ("turn-end", "push", "manual"):
                with self.subTest(reason=reason):  # the working folder's project (AISDLC here), not the plan's
                    self.assertEqual(layout.scope_path(open_, reason, REPO, "s1"), ("session", ["AISDLC", "sessions", "s1"]))
                    self.assertEqual(layout.scope_path(parent, reason, REPO, "s1")[1], ["AISDLC", "sessions", "s1"])
            self.assertEqual(layout.scope_path(open_, "plan-close", "", "s1"), ("plan", ["harness", "P85-t"]))
            self.assertEqual(layout.scope_path({**parent, "state": "closed"}, "plan-close", "", "s1"),
                             ("parent", ["harness", "P85-t"]))
            child = {"child": {"record": {"store": {"path": ["harness", "P85-t", "api"]}}}}
            self.assertEqual(layout.scope_path(child, "stop", "", "s9"), ("child", ["harness", "P85-t", "api"]))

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


class StorefixPlacesTest(unittest.TestCase):
    def setUp(self):
        self.port = LedgerPort(tree(self, {}))

    def test_ac1_a_copy_from_a_folder_with_no_repository_goes_to_the_harness_project(self):
        """p119.storefix.ac1: AC1: scope_path with no repository names the harness project's sessions/, never project"""
        from harness.utils.ledger import places
        with mock.patch.dict("os.environ", {"CLAUDE_CODE_REMOTE_SESSION_ID": ""}):
            scope, path = layout.scope_path(None, "manual", "", "s1")
            self.assertEqual((scope, path), ("session", [places.harness_project(), "sessions", "s1"]))
            self.assertEqual(layout.scope_path(None, "manual", "other", "s1")[1], ["other", "sessions", "s1"])
        self.assertNotEqual(path[0], "project")
        self.assertNotEqual(layout.project_of(""), "project")
        self.assertEqual(layout.plan_path("", 9, "t")[0], places.harness_project())


class StorefixTest(unittest.TestCase):
    def setUp(self):
        from harness.utils.ledger import places
        self.places, self.port = places, LedgerPort(tree(self, {}))
        self.work = tree(self, {"w/x": ""}) / "w"
        self.clone = tree(self, {"c/y": ""}) / "c"

    def event(self, cwd):
        return Event("PostToolUse", "mcp__d__create_file", {"title": "x"}, "s1", str(cwd), "{}")

    def test_ac2_a_copy_run_from_the_clone_is_written_in_the_sessions_working_folder(self):
        """p119.storefix.ac2: AC2: with the session's folder kept, an into that is the clone's folder (the process
        folder) becomes the working folder; the copy and the status name it"""
        self.places.keep_working(self.port, "s1", str(self.work))
        with mock.patch("os.getcwd", return_value=str(self.clone)):
            self.assertEqual(self.places.working_folder(self.port, "s1", self.clone), self.work.resolve())
        self.assertIn(f"Working folder used: {self.work.resolve()}.", store.status(self.port))

    def test_ac4_a_folder_the_drive_tool_cannot_read_is_refused(self):
        """p119.storefix.ac4: AC4: a folder outside the working folder that is not the process folder, or no folder,
        is refused; with no working folder kept the folder is used as given"""
        self.assertEqual(self.places.working_folder(self.port, "s1", self.clone), self.clone)
        self.places.keep_working(self.port, "s1", str(self.work))
        with self.assertRaises(LedgerError):
            self.places.working_folder(self.port, "s1", self.clone)
        with self.assertRaises(LedgerError):
            self.places.working_folder(self.port, "s1", self.work / "nope")
        self.assertEqual(self.places.working_folder(self.port, "s1", self.work / ".."/ "w"), self.work / ".." / "w")

    def test_ac3_a_childs_answers_keep_the_project_and_plan_ids_so_no_second_project_is_made(self):
        """p119.storefix.ac3: AC3: Drive's answer for the plan folder keeps its parent as the project folder; the
        child's path then needs no find or make for the levels above it"""
        root, kind = "1RootFolder000001", store.FOLDER_MIME
        env = mock.patch.dict("os.environ", {store.ENV: root})
        env.start()
        self.addCleanup(env.stop)
        path = ["AISDLC", "P9-t", "kid"]
        answer = {"files": [{"id": "1PlanFolder00009", "title": "P9-t", "mimeType": kind, "parentId": "1AisdlcFolder001"}]}
        self.places.keep_path(self.port, Event("PostToolUse", "mcp__d__search_files", {}, "s1", str(self.work), answer), path)
        self.assertEqual(layout.held_path(self.port, path), ("1PlanFolder00009", 2))
        words, _ = layout.path_words(self.port, "s1", path)
        self.assertIn("Level 3 of 3, kid", words)
        self.assertNotIn("Level 1", words)
        self.places.keep_path(self.port, Event("PostToolUse", "mcp__d__search_files", {}, "s1", "", answer), path)
        self.assertEqual(len(self.port.rows("SELECT 1 FROM pl_notes WHERE kind = ?", (store.FOLDER,))), 2)  # kept once


class FolderCaseTest(unittest.TestCase):
    def setUp(self):
        self.port = LedgerPort(tree(self, {}))
        self.root, self.kind = "1RootFolder000001", store.FOLDER_MIME
        env = mock.patch.dict("os.environ", {store.ENV: self.root})
        env.start()
        self.addCleanup(env.stop)

    def shown(self, *entries):
        """Drive's answer to a search, showing these folders under the store folder; the notes placed gives."""
        files = [{"id": i, "title": t, "mimeType": self.kind, "parentId": self.root} for i, t in entries]
        return layout.placed(self.port, Event("PostToolUse", "mcp__Google_Drive__search_files", {}, "s1", "",
                                              {"files": files}))

    def test_a_store_folder_drive_shows_in_another_case_is_kept_for_the_asked_name(self):
        """s1.store.case (plan 171): Drive's title search ignores case; a folder it shows as Aegis is kept for the
        asked aegis, under the asked name, so one repository keeps one store folder; a longer name is not taken."""
        layout.path_words(self.port, "s1", ["aegis", "P1-x"])
        self.assertEqual(self.shown(("1OldAegisFolder01", "Aegis-old")), [])  # only starts the same: not taken
        notes = self.shown(("1OldAegisFolder01", "Aegis"))
        self.assertEqual(len(notes), 1)
        self.assertTrue(notes[0].startswith("The store's aegis folder is Drive folder 1OldAegisFolder01."))
        self.assertEqual(layout.folder_id(self.port, "aegis", self.root), "1OldAegisFolder01")
        self.assertEqual(layout.held_path(self.port, ["aegis", "P1-x"]), ("1OldAegisFolder01", 1))
        self.assertEqual(self.shown(("1NewAegisFolder02", "aegis")), [])  # the first one kept still counts

    def test_s1_the_find_call_asks_for_the_oldest_first(self):
        """s1.layout.sorted-find (plan 217): unsorted, the Drive tool's title = matches words and gives 5 a page, so the
        old sessions folder was on a later page; sorted by modifiedTime asc it shows only the exact name, oldest first."""
        from harness.utils.forge import fill
        words = layout.path_words(self.port, "s1", ["sessions", "session_x"])[0]
        tag = words.split("search_files with query: ")[1].split("\n")[0]
        call = fill.kept(self.port, tag[len("harness-fill:"):])["call"]
        self.assertEqual(call["orderBy"], "modifiedTime asc")
        self.assertIn(f"title = 'sessions' and mimeType = '{self.kind}' and parentId = '{self.root}'", call["query"])

    def test_s1_the_find_asks_for_many_and_the_oldest_same_name_folder_is_kept(self):
        """s1.layout.oldest-exact (plan 216): Drive's title = matches words, so the find call asks for 100 results; of
        the folders an answer shows, word matches are not taken, and of two named sessions the oldest is kept."""
        from harness.utils.forge import fill
        words = layout.path_words(self.port, "s1", ["sessions", "session_x"])[0]
        tag = words.split("search_files with query: ")[1].split("\n")[0]
        call = fill.kept(self.port, tag[len("harness-fill:"):])["call"]
        self.assertEqual((call["pageSize"], call["excludeContentSnippets"]), (100, True))
        folder = {"mimeType": self.kind, "parentId": self.root}
        files = [{**folder, "id": f"1PlanFolder0000{n}", "title": f"P21{n}-fix-sessions-index",
                  "createdTime": "2026-12-01T05:00:00Z"} for n in range(5)]  # word matches, shown first
        files += [{**folder, "id": "1NewSessions0001", "title": "sessions", "createdTime": "2026-12-01T05:29:59Z"},
                  {**folder, "id": "1OldSessions0001", "title": "sessions", "createdTime": "2026-11-25T11:16:39Z"}]
        notes = layout.placed(self.port, Event("PostToolUse", "mcp__Google_Drive__search_files", {}, "s1", "",
                                               {"files": files}))
        self.assertEqual(len(notes), 1)
        self.assertTrue(notes[0].startswith("The store's sessions folder is Drive folder 1OldSessions0001."))
        self.assertEqual(layout.folder_id(self.port, "sessions", self.root), "1OldSessions0001")

    def test_s2_the_words_say_choose_none_and_the_note_names_the_count(self):
        """s2.layout.choose-none (plan 218): a Haiku session asked which of two sessions folders to use; the folder
        words say each tag is a complete call and to choose none, and the kept note says how many Drive showed."""
        words = " ".join(layout.path_words(self.port, "s1", ["sessions", "session_x"])[0].split())
        self.assertIn("Each tag is a complete call: the harness's hook puts the whole call it kept in its place.", words)
        self.assertIn("When Drive shows several folders of this name, choose none and make none: the harness keeps the "
                      "oldest and says the next call", words)
        folder = {"mimeType": self.kind, "parentId": self.root}
        two = [{**folder, "id": "1NewSessions0001", "title": "sessions", "createdTime": "2026-12-01T05:29:59Z"},
               {**folder, "id": "1OldSessions0001", "title": "sessions", "createdTime": "2026-11-25T11:16:39Z"}]
        note = layout.placed(self.port, Event("PostToolUse", "mcp__Google_Drive__search_files", {}, "s1", "",
                                              {"files": two}))[0]
        self.assertIn("The store's sessions folder is Drive folder 1OldSessions0001. Drive showed 2 folders named "
                      "sessions: the harness kept the oldest, this one; choose none, make none.", note)
        self.assertIn("search_files with query: harness-fill:", note)  # the next level's calls follow
        layout.path_words(self.port, "s1", ["aegis"])
        one = layout.placed(self.port, Event("PostToolUse", "mcp__Google_Drive__search_files", {}, "s1", "", {
            "files": [{**folder, "id": "1AegisFolder0001", "title": "aegis"}]}))[0]
        self.assertNotIn("Drive showed", one)  # one folder: no count
