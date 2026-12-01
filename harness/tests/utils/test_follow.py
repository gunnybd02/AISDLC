"""Follow (plan 220, utils/sessions/follow.py): after one sessions.resume call the hook names each next step of the
load: a note after a store search, the download's own answer after a download, and the copy's download answers with
the brief. Every test here goes through the real hook (run_hook) with Drive's answers given."""
import base64
import json
import os
import unittest
from pathlib import Path
from unittest import mock

from harness.assemble.engine.build import run_hook
from harness.assemble.engine.ports import LedgerPort
from harness.mcp.actions.sessions import Resume
from harness.tests import tree
from harness.tests.e2e import copy_tree
from harness.tests.utils.test_resume import AHN_INDEX, FOLDER, INDEX, OTHER, ROOT, old_session
from harness.utils.contracts import ActionContext
from harness.utils.ledger import fetch, store
from harness.utils.ledger.export import snapshot
from harness.utils.secret import vault
from harness.utils.sessions import follow, index, resume

READ_LINE = "The harness read the sessions index: 2 session(s): OLD, AHN."
JOINED = f"The harness joined resume's ledger copy {OTHER} into the memory: "
AGAIN = 'Only when it names none, run sessions.resume {"name": "AHN"} again.'


def query_of(call):
    """The input of a search the harness named ("search_files {...}")."""
    return json.loads(call.split(" ", 1)[1])


class FollowTest(unittest.TestCase):
    def setUp(self):
        self.home = copy_tree(self)
        self.port = LedgerPort(self.home)
        self.port.touch_session("s9")
        self.state = Path(self.port.path).parent
        self.ctx = ActionContext({"ledger": self.port, "session": lambda: "s9"})
        self.calls = 0
        env = mock.patch.dict(os.environ, {store.ENV: ROOT})
        env.start()
        self.addCleanup(env.stop)

    def hook(self, tool, given, response):
        """One Drive answer of session s9 through the real hook: (the notes, the answer the model sees or None)."""
        self.calls += 1
        payload = {"hook_event_name": "PostToolUse", "tool_name": f"mcp__Google_Drive__{tool}", "tool_input": given,
                   "session_id": "s9", "cwd": str(self.home), "tool_response": response,
                   "tool_use_id": f"toolu_{self.calls}"}
        out = run_hook(json.dumps(payload), self.home)
        spec = json.loads(out).get("hookSpecificOutput", {}) if out.strip() else {}
        return spec.get("additionalContext", ""), spec.get("updatedMCPToolOutput")

    def index_search(self, found=True):
        files = [{"id": INDEX, "title": "sessions.csv", "parentId": ROOT}] if found else []
        return self.hook("search_files", query_of(index.search_call()), json.dumps({"files": files}))

    def index_download(self):
        return self.hook("download_file_content", {"fileId": INDEX}, {"content": [
            {"type": "text", "text": base64.b64encode(AHN_INDEX.encode()).decode()}]})

    def folder_search(self, titles=(OTHER, "session-turn-end-2026-12-01-0100-300.db.xz")):
        files = [{"id": f"c{n}", "title": t, "mimeType": "application/x-xz", "parentId": FOLDER}
                 for n, t in enumerate(titles, 301)]
        return self.hook("search_files", query_of(resume.folder_call(FOLDER)), json.dumps({"files": files}))

    def copy_download(self, real=True):
        """The download of the copy c301: a real copy of the old session saved where Claude Code saves one (or a
        file that is no ledger copy)."""
        saved = tree(self, {}) / "tool-results" / f"mcp-drive-blob-{self.calls}-abc.bin"
        saved.parent.mkdir()
        if real:
            other = LedgerPort(copy_tree(self))
            old_session(other)
            made = snapshot(other.path, saved.parent / "out", {"title": "old__x-301__t__turn-end__c__s1.db",
                                                               "session": "s1"})
            saved.write_bytes(Path(made["path"]).read_bytes())
        else:
            saved.write_bytes(b"not a ledger copy")
        answer = f"[Resource] Binary content (application/x-xz) saved to {saved}" + json.dumps(
            {"id": "c301", "content": "(file sent separately)"})
        return self.hook("download_file_content", {"fileId": "c301"}, answer), saved

    def to_the_copy(self, name="AHN"):
        """A load up to the copy's download: resume once, then the three Drive answers before it."""
        first = Resume().run(self.ctx, {"name": name})
        return first, self.index_search(), self.index_download(), self.folder_search()

    def test_s1_one_resume_call_and_four_drive_answers_give_the_brief(self):
        """s1.follow.next-step: after one resume call, each Drive answer carries the next step once (a note after a
        search, the download's own answer after a download), and the copy's download answers with the brief and its
        end line; no second resume call is made."""
        first, (note1, _), (_, shown2), (note3, _) = self.to_the_copy()
        self.assertIn("title = 'sessions.csv'", first)
        self.assertTrue(first.endswith(AGAIN), first[-160:])  # the old way stays the fallback
        self.assertIn(f'Session load: Read the sessions index: download_file_content {{"fileId": "{INDEX}"}}', note1)
        text2 = shown2["content"][0]["text"]
        self.assertTrue(text2.startswith(READ_LINE + follow.NEXT + "AHN is the folder "), text2[:200])
        self.assertIn(resume.folder_call(FOLDER), text2)
        self.assertIn(f"Session load: AHN's newest copy is {OTHER}: download_file_content "
                      '{"fileId": "c301"}', note3)
        (_, shown4), saved = self.copy_download()
        self.assertTrue(shown4.startswith(JOINED), shown4[:200])
        self.assertIn(follow.BRIEF_HEAD + "Session s1 (model claude-opus-5-5), named AHN in the sessions index, read "
                      f"from its copy {OTHER}", shown4)
        self.assertIn("- [r1234abcd] Sonnet is the default model", shown4)
        self.assertIn("The user's last request (turn 13)", shown4)
        self.assertTrue(shown4.endswith(follow.END_LINE))  # the brief is whole
        self.assertNotIn("tool-results", shown4)
        self.assertFalse(saved.exists())  # the saved file is deleted, as for any joined copy
        self.assertIsNone(follow.wanted(self.port, "s9"))  # the load is done: nothing more is followed
        self.assertEqual(self.calls, 4)  # 1 resume call + 4 Drive calls
        note, _ = self.index_search()
        self.assertNotIn(follow.HEAD, note)

    def test_s1_the_newest_other_session_is_followed_the_same_way(self):
        """s1.follow.next-step: with no name, the store search's answer carries the download, and the download's
        answer the brief: 3 tool calls."""
        first = Resume().run(self.ctx, {})
        self.assertIn(resume.search_call(), first)
        files = [{"id": "c301", "title": OTHER, "mimeType": "application/x-xz", "parentId": FOLDER}]
        note, _ = self.hook("search_files", query_of(resume.search_call()), json.dumps({"files": files}))
        self.assertIn(f"Session load: The newest other session's copy is {OTHER}: download_file_content", note)
        (_, shown), _ = self.copy_download()
        self.assertIn(follow.BRIEF_HEAD + f"Session s1 (model claude-opus-5-5), read from the store's copy {OTHER}", shown)
        self.assertTrue(shown.endswith(follow.END_LINE))

    def test_s1_a_move_is_said_once_and_any_other_store_search_adds_nothing(self):
        """s1.follow.next-step: the same move is not said twice: a search that changes nothing gives no note."""
        Resume().run(self.ctx, {"name": "AHN"})
        note, _ = self.hook("search_files", {"query": f"'{ROOT}' in ancestors and title contains 'P'"},
                            json.dumps({"files": []}))
        self.assertNotIn(follow.HEAD, note)  # the index search is still the next move, said by resume itself
        note, _ = self.index_search()
        self.assertIn(follow.HEAD + "Read the sessions index", note)
        note, _ = self.index_search()
        self.assertNotIn(follow.HEAD, note)

    def test_s1_a_key_file_and_a_childs_copy_get_nothing_added(self):
        """s1.follow.only-its-own: a key file's download and a child's copy at a close, made while a load is
        followed, are answered as today: no step of the load in them."""
        Resume().run(self.ctx, {"name": "AHN"})
        vault.expect(self.state, "f1", "Aegis")
        env = base64.b64encode(b"NEW_KEY=fresh-value-77\n").decode()
        _, shown = self.hook("download_file_content", {"fileId": "f1"},
                             [{"type": "text", "text": json.dumps({"content": env})}])
        self.assertIn("NEW_KEY", shown[0]["text"])
        self.assertNotIn("load", shown[0]["text"])
        fetch.expect(self.state, [{"fileId": "kid1", "child": "kid", "title": "child-stop-2026-12-01-0250-2.db.xz"}])
        _, shown = self.hook("download_file_content", {"fileId": "kid1"}, "nothing saved")
        self.assertTrue(shown.startswith("The harness joined kid's ledger copy"), shown)
        self.assertNotIn(follow.NEXT, shown)
        self.assertTrue(follow.wanted(self.port, "s9"))  # the load is still followed

    def test_s1_no_want_an_old_one_and_an_ended_one_are_not_followed(self):
        """s1.follow.only-its-own: with no resume call, a want older than 10 minutes, or an ended one, a Drive answer
        gets nothing added."""
        self.index_search()
        index.words(self.port, "", "read", INDEX)  # the index's own read, expected with no load
        _, shown = self.index_download()
        self.assertEqual(shown["content"][0]["text"], READ_LINE)
        fresh = LedgerPort(copy_tree(self))  # an old want
        self.home, self.port = Path(fresh.path).parent.parent, fresh
        self.port.touch_session("s9")
        Resume().run(ActionContext({"ledger": self.port, "session": lambda: "s9"}), {"name": "AHN"})
        self.port.write(lambda con, rec: con.execute("UPDATE pl_notes SET at = at - ? WHERE kind = ?",
                                                     (follow.FRESH_MS, follow.WANTED)))
        note, _ = self.index_search()
        self.assertNotIn(follow.HEAD, note)
        Resume().run(ActionContext({"ledger": self.port, "session": lambda: "s9"}), {"name": "AHN"})  # followed again
        with mock.patch.dict(os.environ, {store.ENV: ""}):  # an end: the want ends
            Resume().run(ActionContext({"ledger": self.port, "session": lambda: "s9"}), {"name": "AHN"})
        self.assertIsNone(follow.wanted(self.port, "s9"))

    def test_s1_a_failed_join_and_an_empty_folder_say_no_step_twice(self):
        """s1.follow.fault-safe: a copy that is no ledger copy is answered as today (why it was not joined) and is
        expected again; a folder that shows no copy gives no new note, and resume's own words say it holds none."""
        self.to_the_copy()
        (_, shown), _ = self.copy_download(real=False)
        self.assertTrue(shown.startswith(JOINED), shown)
        self.assertIn("refused, it is no ledger copy", shown)
        self.assertNotIn(follow.NEXT, shown)  # the download is the same next step: not said twice
        self.assertIn("c301", fetch.read(self.state))  # still expected: the next download joins
        (_, shown), _ = self.copy_download()
        self.assertTrue(shown.endswith(follow.END_LINE))
        fresh = LedgerPort(copy_tree(self))  # an empty folder
        self.home, self.port = Path(fresh.path).parent.parent, fresh
        self.port.touch_session("s9")
        self.ctx = ActionContext({"ledger": self.port, "session": lambda: "s9"})
        Resume().run(self.ctx, {"name": "AHN"})
        self.index_search()
        self.index_download()
        note, _ = self.folder_search(titles=())
        self.assertNotIn(follow.HEAD, note)
        self.assertIn("a folder that shows no copy holds none yet", Resume().run(self.ctx, {"name": "AHN"}))

    def test_s1_an_unknown_name_and_no_index_end_the_load_with_why(self):
        """s1.follow.fault-safe: an unknown name ends in the index download's own answer with the names it holds; a
        store with no index ends in the search's note; each ends the want."""
        Resume().run(self.ctx, {"name": "BOB"})
        self.index_search()
        _, shown = self.index_download()
        self.assertEqual(shown["content"][0]["text"], READ_LINE + "\nNo session is named BOB in the sessions index. It "
                         "names: OLD, AHN. Ask the user which one; never guess.")
        self.assertIsNone(follow.wanted(self.port, "s9"))
        fresh = LedgerPort(copy_tree(self))
        self.home, self.port = Path(fresh.path).parent.parent, fresh
        self.port.touch_session("s9")
        Resume().run(ActionContext({"ledger": self.port, "session": lambda: "s9"}), {"name": "AHN"})
        note, _ = self.index_search(found=False)
        self.assertIn(follow.HEAD + "The store holds no sessions index yet", note)
        self.assertIsNone(follow.wanted(self.port, "s9"))

    def test_s1_a_brief_over_the_cap_asks_for_one_resume_call(self):
        """s1.follow.fault-safe: a brief longer than the cap is not added: the answer asks for one resume call, once,
        and that call gives the brief and ends the want."""
        self.to_the_copy()
        with mock.patch.object(follow, "MOST", 100):
            (_, shown), _ = self.copy_download()
        self.assertTrue(shown.startswith(JOINED), shown)
        self.assertTrue(shown.endswith(follow.NEXT + 'Its brief is too long to ride in this answer: run sessions.resume '
                                       '{"name": "AHN"} once for it.'), shown[-200:])
        self.assertNotIn("Session s1", shown)
        self.assertTrue(follow.wanted(self.port, "s9"))
        self.assertTrue(Resume().run(self.ctx, {"name": "AHN"}).startswith("Session s1 (model claude-opus-5-5)"))
        self.assertIsNone(follow.wanted(self.port, "s9"))

    def test_s1_a_fault_in_the_follow_never_changes_a_hook_answer(self):
        """s1.follow.fault-safe: when the follow raises, a search gets no note and a download keeps the answer the
        catch gave (the joined copy's line); the hook does not fail."""
        Resume().run(self.ctx, {"name": "AHN"})
        with mock.patch.object(resume, "flow", side_effect=RuntimeError("boom")):
            note, _ = self.index_search()
            self.assertNotIn(follow.HEAD, note)
        note, _ = self.index_search()  # the follow goes on once it works again
        self.assertIn(follow.HEAD + "Read the sessions index", note)
        with mock.patch.object(resume, "flow", side_effect=RuntimeError("boom")):
            _, shown = self.index_download()
            self.assertEqual(shown["content"][0]["text"], READ_LINE)
        note, _ = self.folder_search()
        self.assertIn(f"Session load: AHN's newest copy is {OTHER}", note)
        with mock.patch.object(resume, "flow", side_effect=RuntimeError("boom")):
            (_, shown), saved = self.copy_download()
        self.assertTrue(shown.startswith(JOINED) and shown.endswith("The file's content is hidden from you."), shown)
        self.assertFalse(saved.exists())
        self.assertEqual(follow.added({"odd": 1}, "x"), {"odd": 1})  # a shape with no text is left as it is
        self.assertEqual(follow.added("a", "b"), "ab")


if __name__ == "__main__":
    unittest.main()
