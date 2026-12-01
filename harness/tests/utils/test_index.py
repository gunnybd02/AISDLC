"""The sessions index (plan 214, utils/sessions/index.py): sessions.csv at the store's top, session,address, children as
<title>_child<k>; a session that owes rows is led through the title, the newest index's search and download, then one
create call of the merged index, each move said once; a child session and a lane write no row."""
import base64
import hashlib
import json
import os
import unittest
from pathlib import Path
from unittest import mock

from harness.assemble.engine.ports import LedgerPort
from harness.tests import tree
from harness.tests.e2e import copy_tree
from harness.utils.contracts import Event
from harness.utils.forge import fill
from harness.utils.ledger import fetch, layout, places, store, storeplans
from harness.utils.plan import tickets
from harness.utils.sessions import index, names

ROOT = "fakestoreroot000000001"  # a made-up store id: no real Drive id in the repository
URL = "https://github.com/gunnybd02/AISDLC"


class RowsTest(unittest.TestCase):
    def test_s4_rows_parse_write_and_merge(self):
        """s4.index.csv-rows: rows parse and write as session,address; merging keeps every name once, the newest
        address."""
        text = index.render([("AHN", "fold0000001"), ("AHN_child1", "fold0000002")])
        self.assertEqual(text, "session,address\nAHN,https://drive.google.com/drive/folders/fold0000001\n"
                               "AHN_child1,https://drive.google.com/drive/folders/fold0000002\n")
        self.assertEqual(index.parse(text), [("AHN", "fold0000001"), ("AHN_child1", "fold0000002")])
        self.assertEqual(index.parse("session,address\nraw,fold0000009\nbad,not a link\n,fold0000001\n"),
                         [("raw", "fold0000009")])
        self.assertEqual(index.merge([("A", "f1"), ("B", "f2")], [("B", "f3"), ("C", "f4")]),
                         [("A", "f1"), ("B", "f3"), ("C", "f4")])


class FlowTest(unittest.TestCase):
    def setUp(self):
        self.port = LedgerPort(copy_tree(self))
        self.state = Path(self.port.path).parent
        env = mock.patch.dict(os.environ, {store.ENV: ROOT, names.ENV: "cse_01ABCDEFGH"})
        env.start()
        self.addCleanup(env.stop)
        work = tree(self, {})
        places.keep_working(self.port, "s1", str(work))
        self.own = layout.scope_path(None, "turn-end", "", "s1")[1]  # <project>/sessions/session_01ABCDEFGH
        self.own_folder = self.held(self.own)
        plan = {"type": tickets.APPROVED_PLAN, "id": 7, "title": "t", "plan_id": "pd-a", "repos": {"h": {"url": URL}}}
        crew = {"api": {"sid": "session_kid0000001", "at": 2}, "web": {"sid": "session_kid0000002", "at": 1},
                "quit": {"sid": "s1~quit", "at": 3}}  # a lane: no row
        self.port.write(lambda con, rec: tickets.save(con, {**tickets.blank("s1"), "plan": plan, "crew": crew}))
        self.kid = {name: self.held(layout.run_path(plan, name)) for name in ("api", "web", "quit")}

    def held(self, path, tag=""):
        """The store folders of a path as the hook keeps them: each level's id under its parent, one id per folder
        (taken from its path), kept once; the id of the path's last folder."""
        def change(con, rec):
            parent = ROOT
            for i in range(len(path)):
                fid = "id" + hashlib.sha256("/".join(path[:i + 1]).encode()).hexdigest()[:14]
                if not con.execute("SELECT 1 FROM pl_notes WHERE kind = ? AND target = ? AND key = ?",
                                   (store.FOLDER, path[i], parent)).fetchone():
                    store.note(con, store.FOLDER, path[i], parent, fid, "s1", 1)
                parent = fid
            return parent
        return self.port.write(change)

    def answer(self, tool, given, response, call="c1"):
        return Event("PostToolUse", f"mcp__Google_Drive__{tool}", given, "s1", "/w", json.dumps(response), call=call)

    def test_s4_a_session_is_led_through_title_search_read_and_write_once_each(self):
        """s4.index.write-flow: a missing row asks the title, the newest index's search and download, then one create
        call of the merged index; a present row asks nothing."""
        own = self.own_folder
        self.assertEqual(index.wanted(self.port, "s1"), [(names.own_id("s1"), own), (f"{names.own_id('s1')}_child1",
                         self.kid["web"]), (f"{names.own_id('s1')}_child2", self.kid["api"])])  # by start order
        self.assertEqual(index.move(self.port, "s1")[1], "title")
        self.assertEqual(index.owed(self.port, "s1"), ["the sessions index"])
        self.assertIn("Call get_session with no session_id", index.held(self.port, "s1"))
        self.assertEqual(index.owed(self.port, "s1"), [])  # held once for the same move
        self.port.write(lambda con, rec: store.note(con, names.TITLE, "session", names.own_id("s1"), "AHN", "s1", 2))
        said = index.seen(self.port, Event("PostToolUse", "mcp__claude-code-remote__get_session", {}, "s1", "/w", "{}"))
        self.assertEqual(len(said), 1)
        self.assertIn(index.search_call(), said[0])
        self.assertEqual(index.seen(self.port, self.answer("search_files", {}, {})), [])  # said once
        found = {"files": [{"id": "idx0000000001", "title": "sessions.csv", "parentId": ROOT}]}
        storeplans.seen(self.port, self.answer("search_files", {"query": f"title = 'sessions.csv' and '{ROOT}' in "
                                                                          "ancestors", "orderBy": "modifiedTime desc"},
                                               found))
        said = index.seen(self.port, self.answer("search_files", {}, {}, "c2"))
        self.assertIn('download_file_content {"fileId": "idx0000000001"}', said[0])
        self.assertEqual(fetch.read(self.state)["idx0000000001"]["kind"], "index")
        old = "session,address\nOLD,https://drive.google.com/drive/folders/old00000001\n"
        shown = fetch.caught(self.state, self.port.path, {
            "hook_event_name": "PostToolUse", "tool_name": "mcp__Google_Drive__download_file_content",
            "tool_input": {"fileId": "idx0000000001"},
            "tool_response": {"content": [{"type": "text", "text": base64.b64encode(old.encode()).decode()}]}})
        self.assertIn("1 session(s): OLD", json.dumps(shown))
        self.assertEqual(index.rows_of(self.port, "idx0000000001"), [("OLD", "old00000001")])
        said = index.seen(self.port, self.answer("download_file_content", {"fileId": "idx0000000001"}, {}, "c3"))
        tag = said[0].split("title: ")[1].split(",")[0]
        call = fill.kept(self.port, tag[len("harness-fill:"):])["call"]
        self.assertEqual((call["title"], call["parentId"], call["contentMimeType"]), ("sessions.csv", ROOT, "text/csv"))
        self.assertEqual(index.parse(call["textContent"]), [("OLD", "old00000001"), ("AHN", own),
                                                            ("AHN_child1", self.kid["web"]),
                                                            ("AHN_child2", self.kid["api"])])
        self.assertEqual(index.seen(self.port, self.answer("create_file", call, {"id": "idx0000000002",
                                                                                 "title": "sessions.csv"}, "c4")), [])
        self.assertEqual(index.rows_of(self.port)[-1], ("AHN_child2", self.kid["api"]))
        self.assertEqual(index.move(self.port, "s1"), ("", "", None))  # every row is in the newest index
        self.assertEqual(index.owed(self.port, "s1"), [])

    def test_s4_with_no_index_yet_the_first_holds_this_sessions_rows_alone(self):
        """s4.index.write-flow: an index search that shows none leads straight to the write."""
        self.port.write(lambda con, rec: store.note(con, names.TITLE, "session", names.own_id("s1"), "AHN", "s1", 2))
        storeplans.seen(self.port, self.answer("search_files", {"query": f"title = 'sessions.csv' and '{ROOT}' in "
                                                                          "ancestors", "orderBy": "modifiedTime desc"},
                                               {"files": []}))
        key, kind, rows = index.move(self.port, "s1")
        self.assertEqual((kind, rows[0]), ("write", ("AHN", self.own_folder)))

    def test_s2_the_index_search_asks_for_csv_files_and_a_folder_holding_the_word_does_not_hide_it(self):
        """s2.index.csv-only (plan 216): Drive's title = matches words; the search asks for text/csv files only, up
        to 10, and an answer that shows a newer folder holding the word before the file keeps the file."""
        call = json.loads(index.search_call().split(" ", 1)[1])
        self.assertIn("mimeType = 'text/csv'", call["query"])
        self.assertEqual((call["pageSize"], call["orderBy"]), (10, "modifiedTime desc"))
        folder = {"id": "fold0000000099", "title": "P216-fix-sessions-index", "mimeType": store.FOLDER_MIME,
                  "parentId": ROOT}
        storeplans.seen(self.port, self.answer("search_files", call, {"files": [
            folder, {"id": "idx0000000007", "title": "sessions.csv", "mimeType": "text/csv", "parentId": ROOT}]}))
        self.assertEqual(index.read_move(self.port), ("read", "idx0000000007"))

    def test_s1_an_index_this_session_writes_is_the_newest_at_once(self):
        """s1.index.written-newest (plan 215): after the create call of sessions.csv, read_move answers ready with the
        new file; the older search that showed none no longer hides it, and resume by name goes on to the folder."""
        from harness.utils.sessions import resume
        self.port.write(lambda con, rec: store.note(con, names.TITLE, "session", names.own_id("s1"), "AHN", "s1", 2))
        storeplans.seen(self.port, self.answer("search_files", {"query": f"title = 'sessions.csv' and '{ROOT}' in "
                                                                          "ancestors", "orderBy": "modifiedTime desc"},
                                               {"files": []}))
        self.assertEqual(index.read_move(self.port), ("ready", ""))  # the store holds none yet
        call = {"title": "sessions.csv", "parentId": ROOT, "textContent": index.render(index.move(self.port, "s1")[2])}
        index.seen(self.port, self.answer("create_file", call, {"id": "idx0000000002", "title": "sessions.csv"}, "c9"))
        self.assertEqual(index.read_move(self.port), ("ready", "idx0000000002"))
        self.assertEqual(index.move(self.port, "s1"), ("", "", None))
        said = resume.resume(self.port, name="AHN")
        self.assertIn(f"AHN is the folder https://drive.google.com/drive/folders/{self.own_folder}", said)

    def test_s4_a_child_session_a_lane_or_a_store_less_session_writes_no_row(self):
        """s4.index.write-flow: a child's row is its parent's to write; a lane has none; no store, no index."""
        self.port.write(lambda con, rec: tickets.save(con, {**tickets.blank("kid"), "child": {"name": "api"}}))
        self.assertEqual(index.move(self.port, "kid"), ("", "", None))
        self.assertEqual(index.move(self.port, "s1~quit"), ("", "", None))
        with mock.patch.dict(os.environ, {store.ENV: ""}):
            self.assertEqual(index.move(self.port, "s1"), ("", "", None))
        self.assertEqual(index.seen(self.port, Event("PostToolUse", "Bash", {}, "s1", "/w", "")), [])


if __name__ == "__main__":
    unittest.main()
