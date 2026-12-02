"""Resume (plan 212, utils/sessions/resume.py): sessions.resume loads an old session's context from the store one move
at a time (search, download, brief), and its brief holds the rules in force, the last turns typed with my replies, the
open plan and crew, and the user's last request. By name (plan 214): the sessions index, the row's folder, its newest
copy, the brief, with no store-wide search."""
import base64
import json
import os
import shutil
import unittest
from pathlib import Path
from unittest import mock

from harness.assemble.engine.ports import LedgerPort
from harness.tests.e2e import copy_tree
from harness.utils.contracts import EXECUTE, Event
from harness.utils.ledger import fetch, replies, store, storeplans
from harness.utils.ledger.join import memory_of
from harness.utils.plan import tickets
from harness.utils.sessions import resume, rules

ROOT = "fakestoreroot000000001"  # a made-up store id: no real Drive id in the repository
INDEX, FOLDER = "idx0000000001", "fold0000000001"  # the sessions index and AHN's folder
OTHER = "session-turn-end-2026-12-01-0210-301.db.xz"  # the newest copy of the old session
OWN = "session-turn-end-2026-12-01-0300-5.db.xz"  # a copy this session made


def shown(*titles):
    """A store-wide newest-first Drive search answer showing these copies, newest first."""
    files = [{"id": f"file-id-{i}", "title": t, "mimeType": "application/x-xz", "parentId": "fs"}
             for i, t in enumerate(titles)]
    return Event("PostToolUse", "mcp__Google_Drive__search_files",
                 {"query": f"'{ROOT}' in ancestors and mimeType = 'application/x-xz'", "orderBy": "modifiedTime desc"},
                 "s9", "/w", json.dumps({"files": files}), call="toolu_1")


def old_session(port):
    """The old session s1 as its copy holds it: 12 turns typed (a peer's message between), my replies, a rule, its
    model, its open plan with a child, and the record of its copy OTHER."""
    def change(con, rec):
        for n in range(1, 14):
            peer = int(n == 6)
            con.execute("INSERT INTO pl_prompts VALUES ('s1', ?, ?, 9, 0, ?, 'live', '', ?)",
                        (n, "x" * 2500 if n == 13 else f"ask {n}", peer, n * 1000))
            replies.keep(con, "s1", n, f"answer {n}")
        con.execute("INSERT INTO pl_session_meta VALUES ('s1', 'claude-opus-5-5', 'high', 1)")
        store.note(con, rules.RULE, "2", "r1234abcd", "Sonnet is the default model", "s1", 5)
        store.note(con, store.EXPORT, "long-name.db", 301, json.dumps({"name": OTHER, "session": "s1"}), "s1", 6)
        body = {"id": "t1", "sid": "s1", "seq": 4, "state": tickets.OPEN, "phase": EXECUTE, "step": 1,
                "plan": {"type": tickets.APPROVED_PLAN, "id": 7, "title": "Add the export door", "plan_id": "pd-x-abc123",
                         "steps": [{}, {}]}, "crew": {"kid": {"state": "running", "sid": "session_01KID"}}}
        con.execute("INSERT INTO pl_tickets VALUES ('t1', 's1', 4, 'open', '[]', ?, 7)", (json.dumps(body),))
    port.write(change)


def drive(tool, given, files, call):
    """A Drive answer of this session (s9) showing these files."""
    return Event("PostToolUse", f"mcp__Google_Drive__{tool}", given, "s9", "/w", json.dumps({"files": files}), call=call)


def index_read(port, text, found=True):
    """The newest index search (showing one sessions.csv, or none) and, when found, its download as the hook reads
    it."""
    storeplans.seen(port, drive("search_files", {"query": f"title = 'sessions.csv' and '{ROOT}' in ancestors",
                                                 "orderBy": "modifiedTime desc"},
                                [{"id": INDEX, "title": "sessions.csv", "parentId": ROOT}] if found else [], "toolu_i"))
    if found:
        state = Path(port.path).parent
        fetch.expect(state, [{"fileId": INDEX, "child": "the sessions index", "title": "sessions.csv", "kind": "index"}])
        fetch.caught(state, port.path, {"hook_event_name": "PostToolUse",
                                        "tool_name": "mcp__Google_Drive__download_file_content",
                                        "tool_input": {"fileId": INDEX}, "tool_response": {"content": [
                                            {"type": "text", "text": base64.b64encode(text.encode()).decode()}]}})


AHN_INDEX = ("session,address\nOLD,https://drive.google.com/drive/folders/old00000001\n"
             f"AHN,https://drive.google.com/drive/folders/{FOLDER}\n")


class ResumeTest(unittest.TestCase):
    def setUp(self):
        self.port = LedgerPort(copy_tree(self))
        self.port.touch_session("s9")
        env = mock.patch.dict(os.environ, {store.ENV: ROOT})
        env.start()
        self.addCleanup(env.stop)
        self.port.write(lambda con, rec: store.note(con, store.EXPORT, "own.db", 5, json.dumps({"name": OWN}), "s9", 1))

    def joined(self):
        """The memory as the hook's join of OTHER leaves it (the join itself is test_join's)."""
        other = LedgerPort(copy_tree(self))
        old_session(other)
        shutil.copy(other.path, memory_of(self.port.path))

    def test_s4_no_search_then_the_download_then_the_brief(self):
        """s4.resume.search-download-brief: no fresh search: the search call; a fresh search: the newest other
        session's copy with its download call, expected; joined: the brief."""
        first = resume.resume(self.port)
        self.assertIn("search_files", first)
        self.assertIn(f"'{ROOT}' in ancestors and mimeType = 'application/x-xz'", first)
        storeplans.seen(self.port, shown(OWN, "child-stop-2026-12-01-0250-2.db.xz", OTHER))
        second = resume.resume(self.port)
        self.assertIn(f"The newest other session's copy is {OTHER}: download_file_content", second)
        self.assertTrue(second.endswith("Only when it names none, run sessions.resume {} again."))  # plan 220
        self.assertEqual(resume.flow(self.port), (resume.MOVE, second))
        self.assertIn(json.dumps({"fileId": "file-id-2"}), second)
        self.assertIn("file-id-2", fetch.read(Path(self.port.path).parent))  # expected: the hook joins it
        self.joined()
        third = resume.resume(self.port)
        self.assertTrue(third.startswith(f"Session s1 (model claude-opus-5-5), read from the store's copy {OTHER}"))
        self.port.write(lambda con, rec: con.execute("UPDATE pl_notes SET at = 1 WHERE kind = ?", (storeplans.NEWEST,)))
        self.assertIn("search_files", resume.resume(self.port))  # an old search is made again

    def test_s4_only_this_sessions_or_a_childs_copies_leave_nothing_to_resume(self):
        """s4.resume.search-download-brief: no other session's copy, no download."""
        storeplans.seen(self.port, shown(OWN, "child-stop-2026-12-01-0250-2.db.xz"))
        self.assertIn("no other session to resume", resume.resume(self.port))
        with mock.patch.dict(os.environ, {store.ENV: ""}):
            self.assertIn("No store folder is set", resume.resume(self.port))

    def test_s4_the_brief_holds_the_rules_the_turns_the_open_plan_and_the_last_request(self):
        """s4.resume.brief-content: the brief holds the rules in force, the last turns with replies, the open plan,
        children and lanes, and the last request; turn gives one turn in full."""
        self.joined()
        text = resume.resume(self.port, "s1")
        self.assertIn("12 turns typed by the user are held", text)
        self.assertIn("- [r1234abcd] Sonnet is the default model", text)
        self.assertIn('Open work: plan 7 "Add the export door" (execute, step 2 of 2; desk id pd-x-abc123)', text)
        self.assertIn("- crew kid: running (session session_01KID)", text)
        self.assertIn("Its last 10 turns typed by the user", text)
        self.assertNotIn("Turn 2 ", text)
        self.assertNotIn("ask 6", text)  # a peer's message is no turn typed by the user
        self.assertIn("Turn 3 (1970-01-01 00:00 UTC) the user: ask 3\n  my reply: answer 3", text)
        self.assertIn("[... 500 more characters]", text)  # each text cut at 2000 characters
        self.assertIn("The user's last request (turn 13)", text)
        three = resume.resume(self.port, "s1", 3)
        self.assertIn("Its last 3 turns", three)
        self.assertNotIn("Turn 10 ", three)
        whole = resume.resume(self.port, "s1", turn=13)
        self.assertIn("x" * 2500, whole)
        self.assertIn("My final reply:\nanswer 13", whole)

    def test_s4_brief_takeover_an_open_plan_names_the_takeover_call(self):
        """s4.brief.takeover (plan 226): the brief of a session whose open plan has no crew names the takeover call;
        with a crew it says the plan cannot be taken over yet."""
        self.joined()
        self.assertIn("A plan with children or lanes cannot be taken over yet", resume.resume(self.port, "s1"))
        lines = resume.work_lines({"sid": "s7", "state": tickets.OPEN, "phase": EXECUTE, "step": 0, "plan": {
            "type": tickets.APPROVED_PLAN, "id": 9, "title": "Fix it", "plan_id": "pd-y-abc123", "steps": [{}]}})
        self.assertIn("To carry it on here when the user asks: run('plan', 'takeover', {\"sid\": \"s7\"}); the user's "
                      "Approve in its form moves it here and archives that session.", lines[0])

    def test_s4_a_bad_argument_or_a_session_held_nowhere_is_refused(self):
        """s4.resume.brief-content: turns is 1 to 20; turn needs sid; a session or a turn held nowhere is refused."""
        self.joined()
        for kwargs in ({"count": 0}, {"count": 21}, {"turn": 3}, {"sid": "s404"}, {"sid": "s1", "turn": 99}):
            with self.assertRaises(ValueError):
                resume.resume(self.port, **kwargs)

    def test_s1_the_brief_skips_an_old_row_that_holds_a_helpers_report(self):
        """s1.resume.skips-reports (plan 213): the brief skips an old row that holds a helper report, as a turn and as
        the last request."""
        old_session(self.port)
        self.port.write(lambda con, rec: con.execute(  # stored as the user's before plan 213
            "INSERT INTO pl_prompts VALUES ('s1', 14, ?, 40, 0, 0, 'live', '', 14000)",
            ('<agent-message from="a1">\n[Subagent hand-back] the helper report',)))
        text = resume.resume(self.port, "s1", 20)
        self.assertIn("12 turns typed by the user are held", text)
        self.assertNotIn("the helper report", text)
        self.assertIn("The user's last request (turn 13)", text)

    def test_s5_a_name_leads_to_its_folders_newest_copy_and_the_brief(self):
        """s5.resume.by-name: the index search and download, the row's folder searched newest first, its newest copy's
        download, expected, then the brief; no store-wide search is asked."""
        said = [resume.resume(self.port, name="AHN")]
        self.assertIn("title = 'sessions.csv'", said[0])
        self.assertTrue(said[0].endswith('Only when it names none, run sessions.resume {"name": "AHN"} again.'))
        self.assertEqual(resume.flow(self.port, "AHN")[0], resume.MOVE)  # plan 220: every answer has its kind
        storeplans.seen(self.port, drive("search_files", {"query": f"title = 'sessions.csv' and '{ROOT}' in ancestors",
                                                          "orderBy": "modifiedTime desc"},
                                         [{"id": INDEX, "title": "sessions.csv", "parentId": ROOT}], "toolu_i"))
        said.append(resume.resume(self.port, name="AHN"))
        self.assertIn(f'download_file_content {{"fileId": "{INDEX}"}}', said[1])
        self.assertEqual(fetch.read(Path(self.port.path).parent)[INDEX]["kind"], "index")  # the hook reads its rows
        index_read(self.port, AHN_INDEX)
        said.append(resume.resume(self.port, name="ahn"))  # any letter case
        self.assertIn(f"AHN is the folder https://drive.google.com/drive/folders/{FOLDER}", said[2])
        self.assertIn(resume.folder_call(FOLDER), said[2])
        older = "session-turn-end-2026-12-01-0100-300.db.xz"
        storeplans.seen(self.port, drive("search_files", json.loads(resume.folder_call(FOLDER).split(" ", 1)[1]),
                                         [{"id": "c301", "title": OTHER, "mimeType": "application/x-xz",
                                           "parentId": FOLDER},
                                          {"id": "c300", "title": older, "mimeType": "application/x-xz",
                                           "parentId": FOLDER}], "toolu_f"))
        said.append(resume.resume(self.port, name="AHN"))
        self.assertIn(f'AHN\'s newest copy is {OTHER}: download_file_content {{"fileId": "c301"}}', said[3])
        self.assertIn("c301", fetch.read(Path(self.port.path).parent))  # expected: the hook joins it
        self.joined()
        said.append(resume.resume(self.port, name="AHN"))
        self.assertTrue(said[4].startswith(f"Session s1 (model claude-opus-5-5), named AHN in the sessions index, read "
                                           f"from its copy {OTHER}"))
        self.assertIn("- [r1234abcd] Sonnet is the default model", said[4])
        self.assertFalse([s for s in said if resume.search_call() in s])  # never the store-wide search
        self.assertEqual(resume.flow(self.port, "AHN"), (resume.BRIEF, said[4]))
        self.assertEqual(resume.answer(self.port, "s1")[0], resume.BRIEF)  # a session held here is a brief at once

    def test_s5_an_unknown_name_lists_the_names_and_no_index_says_so(self):
        """s5.resume.by-name: an unknown name answers the names the index holds; a store with no index says so; name
        with sid is refused; with no name the old way stays."""
        index_read(self.port, AHN_INDEX)
        text = resume.resume(self.port, name="BOB")
        self.assertIn("No session is named BOB in the sessions index. It names: OLD, AHN.", text)
        self.assertEqual(resume.flow(self.port, "BOB"), (resume.END, text))  # plan 220: nothing can be loaded, and why
        with self.assertRaises(ValueError):
            resume.resume(self.port, "s1", name="AHN")
        self.assertIn(resume.search_call(), resume.resume(self.port))  # no name: the newest other session, as before
        fresh = LedgerPort(copy_tree(self))
        index_read(fresh, "", found=False)
        self.assertIn("no sessions index yet", resume.resume(fresh, name="AHN"))
        with mock.patch.dict(os.environ, {store.ENV: ""}):
            self.assertIn("No store folder is set", resume.resume(self.port, name="AHN"))


if __name__ == "__main__":
    unittest.main()
