"""Auto (plan 219, utils/ledger/auto.py): at a due backup the harness sends the copy itself to the upload address the
user set up, and the turn is not held; its answer is kept as a model's upload is (the copy, each folder of its path).
When no address is set, or it fails, the turn is held for the model's one call, with the reason (copies.due). The
address's own side is the Google Apps Script upload.gs (plan 222): run here in node on a stand-in of Google's services,
it saves what the harness sends and refuses anything that is no ledger copy under the store. The loader (plan 223),
pasted once, runs upload.gs only from a verified merge by the owner, read at that commit."""
import base64
import hashlib
import http.server
import json
import os
import re
import shutil
import subprocess
import threading
import unittest
from pathlib import Path
from unittest import mock

from harness.assemble.engine.ports import LedgerPort, PlanState
from harness.tests import tree
from harness.utils.contracts import Event
from harness.utils.ledger import auto, copies, layout, pace, store
from harness.utils.sessions import index

ROOT = "fakestoreroot000000001"  # a made-up store id: no real Drive id in the repository


class Endpoint:
    """A local upload address, answering as the user's endpoint would: in Drive's own shape."""

    def __init__(self, test):
        self.got, self.reply = [], None  # reply(body) -> the answer to give, in place of the good one
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                outer.got.append(body)
                answer = outer.reply(body) if outer.reply else outer.good(body)
                data = answer if isinstance(answer, bytes) else json.dumps(answer).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args):
                pass

        self.server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        test.addCleanup(self.server.server_close)
        test.addCleanup(self.server.shutdown)
        self.url = f"http://127.0.0.1:{self.server.server_port}/upload"

    @staticmethod
    def good(body):
        """The file added under its path, each folder made on the way: {ok, file, folders (top first)}."""
        parent, folders = ROOT, []
        for depth, name in enumerate(body["path"]):
            made = "fold" + hashlib.sha256("/".join(body["path"][:depth + 1]).encode()).hexdigest()[:12]
            folders.append({"id": made, "title": name, "mimeType": store.FOLDER_MIME, "parentId": parent})
            parent = made
        size = len(base64.b64decode(body["content"]))
        return {"ok": True, "folders": folders,
                "file": {"id": "file0000000001", "title": body["name"], "fileSize": str(size), "parentId": parent}}


class AutoTest(unittest.TestCase):
    def setUp(self):
        self.port = LedgerPort(tree(self, {}))
        self.port.touch_session("s1")
        self.work = tree(self, {})  # the session's working folder
        self.endpoint = Endpoint(self)
        env = mock.patch.dict(os.environ, {store.ENV: ROOT, auto.URL_ENV: self.endpoint.url, auto.KEY_ENV: "the-word"})
        env.start()
        self.addCleanup(env.stop)
        self.port.write(lambda con, rec: con.execute(
            "INSERT INTO pl_prompts VALUES ('s1', 1, 'ask 1', 9, 0, 0, 'live', '', 1000)"))  # one typed turn
        self.path = layout.scope_path(None, "turn-end", "", "s1")[1]  # <project>/sessions/<the session's folder>

    def due(self):
        return copies.due(self.port, "s1", str(self.work))

    def test_s2_a_due_backup_is_sent_by_the_harness_and_its_answer_is_kept(self):
        """s2.auto.first-then-model and s2.auto.answer-kept: with an address set and working, the harness posts the
        copy (key, name, path, hash, content) and the turn is not held; the answer records the copy as held by the
        store and each folder of its path."""
        self.assertTrue(auto.configured())
        self.assertIn("set up (host 127.0.0.1)", auto.status())
        self.assertEqual(self.due(), ([], ""))  # not held: the harness sent it
        (body,) = self.endpoint.got
        self.assertEqual((body["key"], body["path"], body["mime"]), ("the-word", self.path, "application/x-xz"))
        self.assertRegex(body["name"], r"^session-turn-\d{4}-\d\d-\d\d-\d{4}-1\.db\.xz$")
        data = base64.b64decode(body["content"])
        self.assertEqual(hashlib.sha256(data).hexdigest(), body["sha256"])
        (local,) = (self.work / ".harness-export").glob("*.db.xz")
        self.assertEqual(local.read_bytes(), data)  # the copy itself
        held = store.saved(self.port)
        self.assertEqual((held["seq"], held["file_id"]), (1, "file0000000001"))  # the store holds the copy
        self.assertEqual(layout.held_path(self.port, self.path)[1], len(self.path))  # each folder of its path is known
        self.assertEqual((pace.due(self.port), self.due()), ([], ([], "")))  # nothing more is due or sent
        self.assertEqual(len(self.endpoint.got), 1)

    def test_s2_the_ports_hold_looks_once_and_is_not_for_a_copy_the_harness_sent(self):
        """s2.auto.first-then-model: the port's two facts of a Stop come from one look: one copy is sent, and the
        turn is not held for it."""
        facts = PlanState(self.port).read(Event("Stop", "", {"stop_hook_active": False}, "s1", str(self.work)))
        owed, words = facts["store_owed"](), facts["store_copy"]()
        self.assertNotIn("1 user turn(s)", owed)
        self.assertNotIn("Upload it now", words)
        self.assertEqual(len(self.endpoint.got), 1)
        self.assertIsNotNone(store.saved(self.port))

    def test_s2_when_the_harness_cannot_send_it_the_model_uploads_with_the_reason(self):
        """s2.auto.first-then-model: a refusal, an answer that is not JSON or names another file, an address that
        does not answer or is not https: the turn is held for the model's one call, and the words say why."""
        cases = [(lambda body: {"ok": False, "error": "wrong key"}, None, "the upload address refused: wrong key"),
                 (lambda body: b"<html>", None, "the upload address did not answer in JSON"),
                 (lambda body: {"ok": True, "file": {"id": "file0000000002", "title": "other.txt"}}, None,
                  "the upload address's answer does not name the copy"),
                 (None, "http://127.0.0.1:1/upload", "the upload address did not answer (URLError)"),
                 (None, "http://example.com/upload", "the upload address is not https")]
        for reply, url, why in cases:
            with self.subTest(why=why), mock.patch.dict(os.environ, {auto.URL_ENV: url or self.endpoint.url}):
                self.endpoint.reply = reply
                owed, words = self.due()
                self.assertEqual(owed, ["1 user turn(s)"])
                self.assertTrue(words.startswith(f"The harness could not upload this copy by itself ({why}): the model "
                                                 "uploads it.\n"), words[:200])
                self.assertRegex(words, r"(?m)^  title: harness-fill:[0-9a-f]{12}$")  # the model's one call
                self.assertNotIn("the-word", words)
        self.assertIsNone(store.saved(self.port))

    def test_s2_with_no_address_the_model_uploads_as_before(self):
        """s2.auto.first-then-model: with no address or no key the harness tries nothing: the model's call, as
        before."""
        for unset in (auto.URL_ENV, auto.KEY_ENV):
            with self.subTest(unset=unset), mock.patch.dict(os.environ, {unset: ""}):
                self.assertFalse(auto.configured())
                self.assertIn("not set up", auto.status())
                owed, words = self.due()
                self.assertEqual(owed, ["1 user turn(s)"])
                self.assertTrue(words.startswith("Exported the ledger: "), words[:80])
        self.assertEqual(self.endpoint.got, [])


GG = Path(auto.__file__).resolve().parents[2] / "ggdrive"  # harness/ggdrive: the Google scripts and their stand-in
SCRIPT, LOADER, STUB = GG / "upload.gs", GG / "loader.gs", GG / "stub.js"
OWNER, SHA = "gunnybd02", "a1b2c3d4e5" * 4  # a made-up commit of main
API = f"https://api.github.com/repos/{OWNER}/AISDLC/commits/main"
RAW = f"https://raw.githubusercontent.com/{OWNER}/AISDLC/{SHA}/harness/ggdrive/upload.gs"


@unittest.skipUnless(shutil.which("node"), "no node on this machine: the upload script is not run")
class ScriptTest(unittest.TestCase):
    """The real upload.gs behind a local address, run in node on ggdrive/stub.js, the store's Drive a stand-in: two
    folders named as the project, the older the one the harness's finds take."""
    code = SCRIPT  # the script the address runs

    def setUp(self):
        self.port = LedgerPort(tree(self, {}))
        self.port.touch_session("s1")
        self.work, self.dir = tree(self, {}), tree(self, {})
        self.path = layout.scope_path(None, "turn-end", "", "s1")[1]  # <project>/sessions/<the session's folder>
        self.state = {"props": {"KEY": "the-word", "STORE_FOLDER": ROOT}, "files": {}, "folders": {
            ROOT: {"name": "AI-WORKER", "parent": "", "created": "2026-11-01T00:00:00Z"},
            "projnew0000001": {"name": self.path[0], "parent": ROOT, "created": "2026-12-01T05:29:00Z"},
            "projold0000001": {"name": self.path[0], "parent": ROOT, "created": "2026-11-21T09:34:00Z"}}}
        (self.dir / "state.json").write_text(json.dumps(self.state), encoding="utf-8")
        self.endpoint = Endpoint(self)
        self.endpoint.reply = lambda body: self.script("post", json.dumps(body))
        env = mock.patch.dict(os.environ, {store.ENV: ROOT, auto.URL_ENV: self.endpoint.url, auto.KEY_ENV: "the-word"})
        env.start()
        self.addCleanup(env.stop)

    def script(self, mode, body=""):
        """One run of the script: its answer's bytes."""
        done = subprocess.run(["node", str(STUB), str(self.code), str(self.dir / "state.json"), mode],
                              input=body, capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout.encode("utf-8")

    def drive(self):
        return json.loads((self.dir / "state.json").read_text(encoding="utf-8"))

    def typed(self, n):
        self.port.write(lambda con, rec: con.execute(
            "INSERT INTO pl_prompts VALUES ('s1', ?, ?, 9, 0, 0, 'live', '', ?)", (n, f"ask {n}", n * 1000)))

    def test_s1_a_backup_sent_through_the_real_script_lands_under_its_store_path(self):
        """s1.upload.script-saves: the turn-end backup goes through the real script, the turn is not held; the copy is
        under its store path in the older of two same-name folders; the store holds it and knows each folder; a second
        backup reuses the folders."""
        self.assertTrue(self.script("get").startswith(b"AISDLC store upload: ready"))
        self.typed(1)
        self.assertEqual(copies.due(self.port, "s1", str(self.work)), ([], ""))  # sent by the harness itself
        drive = self.drive()
        ((fid, file),) = drive["files"].items()
        self.assertRegex(file["name"], r"^session-turn-\d{4}-\d\d-\d\d-\d{4}-1\.db\.xz$")
        self.assertEqual(file["mime"], "application/x-xz")
        chain, at = [], file["parent"]
        while at != ROOT:
            chain.insert(0, at)
            at = drive["folders"][at]["parent"]
        self.assertEqual([drive["folders"][f]["name"] for f in chain], self.path)
        self.assertEqual(chain[0], "projold0000001")  # the older of the two project folders
        self.assertEqual(drive["locks"], 0)  # the lock was taken and let go
        self.assertEqual(store.saved(self.port)["file_id"], fid)
        self.assertEqual(layout.held_path(self.port, self.path), (file["parent"], len(self.path)))
        self.typed(2)
        self.assertEqual(copies.due(self.port, "s1", str(self.work)), ([], ""))
        drive = self.drive()
        self.assertEqual(sorted(f["parent"] for f in drive["files"].values()), [file["parent"]] * 2)
        self.assertEqual(len(drive["folders"]), 3 + len(self.path) - 1)  # no folder made twice
        self.assertEqual(store.saved(self.port)["seq"], 2)

    def test_s1_the_script_adds_only_ledger_copies_under_the_store(self):
        """s1.upload.script-guards: a wrong key, a name that is no ledger copy, a bad folder name, too deep a path, a
        mime that is no copy's, content not matching its sha256 and missing properties are refused with why; nothing
        is saved until a good copy comes."""
        data = b"a ledger copy"
        good = {"name": "session-turn-2026-12-01-1200-7.db.xz", "path": list(self.path), "mime": "application/x-xz",
                "sha256": hashlib.sha256(data).hexdigest(), "content": base64.b64encode(data).decode("ascii")}
        cases = [({}, "the-other-word", "wrong key"), ({"name": "notes.txt"}, "", "the name is not a ledger copy's"),
                 ({"path": [self.path[0], "..", "x"]}, "", "a folder name of the path is not a plain name"),
                 ({"path": ["a"] * 7}, "", "the path is 1 to 6 folder names"),
                 ({"mime": "text/plain"}, "", "the mime is not a ledger copy's"),
                 ({"sha256": "0" * 64}, "", "the content does not match its sha256")]
        for change, key, why in cases:
            with self.subTest(why=why), mock.patch.dict(os.environ, {auto.KEY_ENV: key or "the-word"}):
                with self.assertRaises(auto.AutoError) as said:
                    auto.send({**good, **change})
                self.assertEqual(str(said.exception), f"the upload address refused: {why}")
        self.state["props"] = {}
        (self.dir / "state.json").write_text(json.dumps(self.state), encoding="utf-8")
        with self.assertRaises(auto.AutoError) as said:
            auto.send(good)
        self.assertIn("the script has no KEY or STORE_FOLDER property", str(said.exception))
        self.assertEqual(self.drive()["files"], {})
        self.state["props"] = {"KEY": "the-word", "STORE_FOLDER": ROOT}
        (self.dir / "state.json").write_text(json.dumps(self.state), encoding="utf-8")
        answer = auto.send(good)
        self.assertEqual((answer["ok"], answer["file"]["title"], answer["file"]["fileSize"]),
                         (True, good["name"], str(len(data))))
        self.assertEqual([f["name"] for f in self.drive()["files"].values()], [good["name"]])

    def csv(self, fid, rows, updated, name="sessions.csv"):
        """A sessions.csv at the store's top, as the model's create call left it."""
        text = index.render(rows)
        self.state["files"][fid] = {"name": name, "parent": ROOT, "size": len(text), "mime": "text/csv",
                                    "content": text, "updated": updated}
        (self.dir / "state.json").write_text(json.dumps(self.state), encoding="utf-8")

    def test_s2_the_script_keeps_one_sessions_csv_in_place(self):
        """s2.upload.index-in-place: a read gives the newest sessions.csv's rows; rows sent are merged into that same
        file in place (a name's newest address wins, the others stay, the older file untouched); the same rows again
        change nothing; no new file is made."""
        self.csv("idxold0000001", [("OLD", "old00000001")], "2026-12-01T05:25:00Z")
        newest = [("OLD", "old00000001"), ("AHN", "ahn00000001")]
        self.csv("idxnew0000002", newest, "2026-12-01T15:06:00Z")
        self.assertEqual(auto.index_call([]), ("idxnew0000002", newest))
        self.assertEqual(self.drive()["files"]["idxnew0000002"]["updated"], "2026-12-01T15:06:00Z")  # a read changes nothing
        self.assertEqual(auto.index_call([("Hello", "hel00000001")]), ("idxnew0000002", newest + [("Hello", "hel00000001")]))
        moved = auto.index_call([("AHN", "ahn00000002")])[1]
        self.assertEqual(moved, [("OLD", "old00000001"), ("AHN", "ahn00000002"), ("Hello", "hel00000001")])
        drive = self.drive()
        self.assertEqual(sorted(drive["files"]), ["idxnew0000002", "idxold0000001"])  # one file changed, none added
        self.assertEqual(drive["files"]["idxnew0000002"]["content"], index.render(moved))
        self.assertEqual(drive["files"]["idxold0000001"]["content"], index.render([("OLD", "old00000001")]))
        stamp = drive["files"]["idxnew0000002"]["updated"]
        self.assertEqual(auto.index_call([("AHN", "ahn00000002")])[1], moved)
        self.assertEqual((self.drive()["files"]["idxnew0000002"]["updated"], self.drive()["locks"]), (stamp, 0))

    def test_s2_the_script_makes_the_list_when_none_and_refuses_bad_rows(self):
        """s2.upload.index-in-place: with no sessions.csv a read gives none and a write makes one at the store's top;
        rows that are not [a plain name, a folder id], or too many, are refused and nothing is written."""
        self.assertEqual(auto.index_call([]), ("", []))
        for rows, why in (([("a,b", "ahn00000001")], "a row is not [a plain name, a folder id]"),
                          ([("AHN", "not an id")], "a row is not [a plain name, a folder id]"),
                          ([("session", "ahn00000001")], "a row is not [a plain name, a folder id]"),
                          ([(" AHN", "ahn00000001")], "a row is not [a plain name, a folder id]"),
                          ([(f"S{n}", "ahn00000001") for n in range(201)], "rows is a list of at most 200")):
            with self.subTest(why=why):
                with self.assertRaises(auto.AutoError) as said:
                    auto.index_call(rows)
                self.assertEqual(str(said.exception), f"the upload address refused: {why}")
        self.assertEqual(self.drive()["files"], {})
        fid, rows = auto.index_call([("AHN", "ahn00000001")])
        ((made, file),) = self.drive()["files"].items()
        self.assertEqual((fid, rows), (made, [("AHN", "ahn00000001")]))
        self.assertEqual((file["name"], file["parent"], file["mime"]), ("sessions.csv", ROOT, "text/csv"))
        self.assertEqual(file["content"], index.render(rows))


class LoaderTest(ScriptTest):
    """The same through the loader (plan 223): main's newest commit a verified merge by the owner, GitHub stood in; the
    tests above run again through it."""
    code = LOADER

    def setUp(self):
        super().setUp()
        self.github(self.head())

    @staticmethod
    def head(**change):
        """main's newest commit as GitHub's API shows a merge the harness made, with changes."""
        commit = {"sha": SHA, "author": {"login": OWNER}, "committer": {"login": "web-flow"},
                  "commit": {"verification": {"verified": True}}, "parents": [{"sha": "1" * 40}, {"sha": "2" * 40}]}
        return {**commit, **change}

    def github(self, head, code=200, raw=True):
        """What GitHub answers from now; the script cache emptied."""
        self.state["github"] = {"api": {API: {"code": code, "text": json.dumps(head)}},
                                "raw": {RAW: str(SCRIPT)} if raw else {}}
        (self.dir / "state.json").write_text(json.dumps(self.state), encoding="utf-8")

    def test_s1_the_loader_names_every_drive_method_upload_gs_calls(self):
        """s1.gg.loader-full-drive (plan 225): Google asks only the permissions it sees named in the pasted code, so the
        loader's permissions_ names each Drive method upload.gs calls, its writes above all, and the loader names the
        web fetch."""
        upload, loader = SCRIPT.read_text(encoding="utf-8"), LOADER.read_text(encoding="utf-8")
        not_drive = {"createTextOutput", "setMimeType"}  # ContentService's, which asks no permission
        pattern = r"\.(getFolderById|get(?:Folders|Files)ByName|create\w+|set\w+|add\w+|move\w+|remove\w+|trash\w*)\("
        called = set(re.findall(pattern, upload)) - not_drive
        self.assertLessEqual({"getFolderById", "getFoldersByName", "getFilesByName", "createFolder", "createFile",
                              "setContent"}, called)
        named = loader[loader.index("function permissions_"):]
        self.assertEqual(sorted(m for m in called if f".{m}(" not in named), [])
        self.assertIn("UrlFetchApp.fetch(", loader)

    def test_s1_the_loader_runs_upload_gs_from_the_owners_merge_at_that_commit(self):
        """s1.gg.loader-owner-only: a verified merge by the owner is loaded, upload.gs read at its commit (never at
        main), and kept: a second call fetches nothing."""
        self.assertEqual(self.script("get"), f"AISDLC store upload: ready (main {SHA[:12]})".encode())
        self.assertEqual(self.drive()["fetches"], [API, RAW])
        self.assertEqual(self.script("get")[:26], b"AISDLC store upload: ready")
        self.assertEqual(len(self.drive()["fetches"]), 2)  # from the cache

    def test_s1_the_loader_refuses_any_other_commit(self):
        """s1.gg.loader-owner-only: another author, a direct commit, an unsigned one, one that is no merge, GitHub's
        refusal and a missing file are not loaded; the answer says why, nothing is saved, and the harness's turn is held
        for the model's upload with that reason."""
        data = b"a ledger copy"
        good = {"name": "session-turn-2026-12-01-1200-7.db.xz", "path": list(self.path), "mime": "application/x-xz",
                "sha256": hashlib.sha256(data).hexdigest(), "content": base64.b64encode(data).decode("ascii")}
        cases = [(self.head(author={"login": "mallory"}), 200, True, f"main's newest commit is not by {OWNER}"),
                 (self.head(committer={"login": "mallory"}), 200, True, "was not made by GitHub as a merge"),
                 (self.head(commit={"verification": {"verified": False}}), 200, True, "is not verified by GitHub"),
                 (self.head(parents=[{"sha": "1" * 40}]), 200, True, "is not a merge"),
                 (self.head(), 403, True, "GitHub answered 403 for /repos/gunnybd02/AISDLC/commits/main"),
                 (self.head(), 200, False, "GitHub answered 404 for /gunnybd02/AISDLC/")]
        for head, code, raw, why in cases:
            with self.subTest(why=why):
                self.github(head, code, raw)
                with self.assertRaises(auto.AutoError) as said:
                    auto.send(good)
                self.assertTrue(str(said.exception).startswith("the upload address refused: the loader: "), said.exception)
                self.assertIn(why, str(said.exception))
        self.github(self.head(author={"login": "mallory"}))
        self.typed(1)
        owed, words = copies.due(self.port, "s1", str(self.work))
        self.assertEqual(owed, ["1 user turn(s)"])  # the model uploads it
        self.assertIn(f"(the upload address refused: the loader: main's newest commit is not by {OWNER}", words)
        self.assertEqual(self.drive()["files"], {})


if __name__ == "__main__":
    unittest.main()
