"""Indexsync (plan 223, utils/sessions/indexsync.py): with the harness's own upload set up, the session list's moves but
the title are made by the harness with the real upload script (run in node on harness/ggdrive/stub.js), which keeps one
sessions.csv in place: no model move, no new file, no row lost, and the model's way when there is no script or it
fails."""
import hashlib
import json
import os
import shutil
import subprocess
import unittest
from unittest import mock

from harness.assemble.engine.ports import LedgerPort
from harness.tests import tree
from harness.tests.utils.test_auto import ROOT, SCRIPT, STUB, Endpoint
from harness.utils.ledger import auto, layout, places, store
from harness.utils.sessions import index, indexsync, names, resume


@unittest.skipUnless(shutil.which("node"), "no node on this machine: the upload script is not run")
class IndexSyncTest(unittest.TestCase):
    def setUp(self):
        self.port = LedgerPort(tree(self, {}))
        self.dir = tree(self, {})
        env = mock.patch.dict(os.environ, {store.ENV: ROOT, names.ENV: "cse_01ABCDEFGH"})
        env.start()
        self.addCleanup(env.stop)
        places.keep_working(self.port, "s1", str(tree(self, {})))
        self.path = layout.scope_path(None, "turn-end", "", "s1")[1]  # <project>/sessions/session_01ABCDEFGH
        self.folder = self.held()
        self.state = {"props": {"KEY": "the-word", "STORE_FOLDER": ROOT}, "files": {},
                      "folders": {ROOT: {"name": "AI-WORKER", "parent": "", "created": "2026-11-01T00:00:00Z"}}}
        self.save()
        self.endpoint = Endpoint(self)
        self.endpoint.reply = self.script
        self.scripted()

    def scripted(self, url=None):
        """The harness's own upload set up (the endpoint's address), or not (url "")."""
        env = mock.patch.dict(os.environ, {auto.URL_ENV: self.endpoint.url if url is None else url,
                                           auto.KEY_ENV: "the-word"})
        env.start()
        self.addCleanup(env.stop)

    def script(self, body):
        """The real upload.gs answering one post."""
        done = subprocess.run(["node", str(STUB), str(SCRIPT), str(self.dir / "state.json"), "post"],
                              input=json.dumps(body), capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout.encode("utf-8")

    def save(self):
        (self.dir / "state.json").write_text(json.dumps(self.state), encoding="utf-8")

    def drive(self):
        return json.loads((self.dir / "state.json").read_text(encoding="utf-8"))

    def csv(self, fid, rows, updated):
        """A sessions.csv at the store's top, as a model's create call left it."""
        self.state = self.drive()
        self.state["files"][fid] = {"name": "sessions.csv", "parent": ROOT, "size": 1, "mime": "text/csv",
                                    "content": index.render(rows), "updated": updated}
        self.save()

    def held(self):
        """This session's folder as the hook keeps it from the backup's answer: each level under its parent."""
        def change(con, rec):
            parent = ROOT
            for i, name in enumerate(self.path):
                fid = "id" + hashlib.sha256("/".join(self.path[:i + 1]).encode()).hexdigest()[:14]
                store.note(con, store.FOLDER, name, parent, fid, "s1", 1)
                parent = fid
            return parent
        return self.port.write(change)

    def titled(self, title="AHN"):
        self.port.write(lambda con, rec: store.note(con, names.TITLE, "session", names.own_id("s1"), title, "s1", 2))

    def later(self, minutes):
        """That many minutes pass: every note of the ledger is that much older."""
        self.port.write(lambda con, rec: con.execute("UPDATE pl_notes SET at = at - ?", (minutes * 60_000,)))

    def lists(self):
        """The sessions.csv files of the stand-in's store: {id: rows}."""
        return {k: index.parse(f["content"]) for k, f in self.drive()["files"].items() if f["name"] == "sessions.csv"}

    def test_s3_a_session_gets_its_row_through_the_script_with_no_model_move(self):
        """s3.indexsync.rows-by-script: the title is the model's one move; then the harness reads and writes the list
        with the script: the same file gains the row, no file is added, and resume by name finds the folder."""
        self.csv("idx0000000001", [("OLD", "old00000001")], "2026-12-01T15:06:00Z")
        self.assertEqual(index.owed(self.port, "s1"), ["the sessions index"])
        self.assertIn("Call get_session", index.held(self.port, "s1"))  # the title: the model's move
        self.assertEqual(self.endpoint.got, [])
        self.titled()
        self.assertEqual((index.owed(self.port, "s1"), index.held(self.port, "s1")), ([], ""))  # nothing for the model
        self.assertEqual([b["rows"] for b in self.endpoint.got], [[], [["AHN", self.folder]]])  # a read, a write
        self.assertEqual(self.lists(), {"idx0000000001": [("OLD", "old00000001"), ("AHN", self.folder)]})
        self.assertEqual(index.move(self.port, "s1"), ("", "", None))
        kind, words = resume.flow(self.port, "AHN")
        self.assertEqual(kind, resume.MOVE)
        self.assertIn(f"AHN is the folder https://drive.google.com/drive/folders/{self.folder}", words)

    def test_s3_a_row_lost_to_a_model_writer_is_put_back_at_the_check(self):
        """s3.indexsync.repair-and-fallback: a model session writes a newer sessions.csv without this session's row; at
        the check the harness reads it with the script and merges the row back into that file; no file is added."""
        self.titled()
        index.owed(self.port, "s1")
        self.csv("idxmodel00002", [("BOB", "bob00000001")], "2099-01-01T00:00:00Z")  # newer, made from an older list
        self.assertEqual(index.owed(self.port, "s1"), [])  # no check yet
        self.later(3)
        index.owed(self.port, "s1")
        lists = self.lists()
        self.assertEqual(len(lists), 2)
        self.assertEqual(lists["idxmodel00002"], [("BOB", "bob00000001"), ("AHN", self.folder)])
        self.assertEqual(index.move(self.port, "s1"), ("", "", None))

    def test_s3_one_title_in_two_sessions_does_not_write_in_turns(self):
        """s3.indexsync.repair-and-fallback: another session of the same title took the name in the one file; at its
        check this session reads it and writes nothing."""
        self.titled()
        index.owed(self.port, "s1")
        ((fid, _),) = self.lists().items()
        self.state = self.drive()
        self.state["files"][fid]["content"] = index.render([("AHN", "other0000001")])
        self.save()
        posts = len(self.endpoint.got)
        self.later(3)
        self.assertEqual(index.owed(self.port, "s1"), [])
        self.assertEqual([b["rows"] for b in self.endpoint.got[posts:]], [[]])  # one read, no write
        self.assertEqual(self.lists(), {fid: [("AHN", "other0000001")]})

    def test_s3_no_script_or_a_failing_one_leaves_the_model_moves(self):
        """s3.indexsync.repair-and-fallback: with no script the moves are the model's, as before; a failing script is
        tried once for a move, which then is the model's."""
        self.titled()
        self.scripted("")
        self.assertIn("Search the sessions index", index.held(self.port, "s1"))
        self.assertEqual(self.endpoint.got, [])
        self.scripted()
        self.endpoint.reply = lambda body: {"ok": False, "error": "the name is not a ledger copy's"}  # an older script
        self.assertEqual(index.owed(self.port, "s1"), [])  # this move was asked already (ASKED), and the script failed
        self.assertEqual(len(self.endpoint.got), 1)
        self.assertEqual(indexsync.failed(self.port), "search:")
        index.owed(self.port, "s1")
        self.assertEqual(len(self.endpoint.got), 1)  # not tried again for the same move


if __name__ == "__main__":
    unittest.main()
