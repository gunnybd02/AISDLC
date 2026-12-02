"""The store read through the user's script (ggdrive/upload.gs list and get, utils/ledger/storescript.py): the real
script runs in node on the stand-in of Google's services behind a local address; it lists and reads only the ledger
copies under the store, changes nothing, and the harness keeps the listing and joins what it reads."""
import base64
import hashlib
import json
import os
import shutil
import subprocess
import unittest
from pathlib import Path
from unittest import mock

from harness.assemble.engine.ports import LedgerPort
from harness.tests import tree
from harness.tests.utils.test_auto import SCRIPT, STUB, Endpoint
from harness.utils.ledger import auto, join, store, storeplans, storescript
from harness.utils.ledger.db import Ledger
from harness.utils.ledger.export import snapshot

ROOT = "fakestoreroot000000001"
COPY_A, COPY_B = "plan-close-2026-12-01-0101-5.db.xz", "session-turn-2026-12-01-0202-6.db.xz"


@unittest.skipUnless(shutil.which("node"), "no node on this machine: the store script is not run")
class StoreScriptTest(unittest.TestCase):
    def setUp(self):
        self.root = tree(self, {})
        self.port = LedgerPort(tree(self, {}))
        self.port.touch_session("s1")
        data = Path(self.copy_of("other", [("u1", "one"), ("u2", "two")])).read_bytes()
        b64 = base64.b64encode(data).decode()
        self.data = data
        folders = {ROOT: ("AI-WORKER", ""), "projfolder00001": ("AISDLC", ROOT), "planfolder00001": ("P10-a-plan",
                   "projfolder00001"), "sessfolder00001": ("sessions", "projfolder00001"),
                   "outside0000001": ("elsewhere", "")}
        files = {"fileaaaa000001": (COPY_A, "planfolder00001", b64), "filebbbb000001": (COPY_B, "sessfolder00001", b64),
                 "notacopy000001": ("notes.txt", "projfolder00001", base64.b64encode(b"hi").decode()),
                 "outcopy0000001": (COPY_A, "outside0000001", b64)}
        self.state = {"props": {"KEY": "the-word", "STORE_FOLDER": ROOT},
                      "folders": {k: {"name": n, "parent": p, "created": "2026-11-01T00:00:00Z"}
                                  for k, (n, p) in folders.items()},
                      "files": {k: {"name": n, "parent": p, "size": len(base64.b64decode(b)), "mime": "application/x-xz",
                                    "b64": b} for k, (n, p, b) in files.items()}}
        (self.root / "state.json").write_text(json.dumps(self.state), encoding="utf-8")
        self.endpoint = Endpoint(self)
        self.endpoint.reply = lambda body: self.script(json.dumps(body))
        env = mock.patch.dict(os.environ, {store.ENV: ROOT, auto.URL_ENV: self.endpoint.url, auto.KEY_ENV: "the-word"})
        env.start()
        self.addCleanup(env.stop)

    def copy_of(self, name, rows):
        """A real ledger with these pl_logs rows, exported as the store holds it (.db.xz)."""
        db = self.root / name / "harness.db"
        db.parent.mkdir()
        ledger = Ledger.open(db)
        ledger.write(lambda con: con.executemany("INSERT INTO pl_logs (uid, body, at) VALUES (?, ?, 1)", rows))
        ledger.close()
        return snapshot(db, self.root / "out" / name, {"title": f"{name}__x-001__t__stop__c__s1.db", "session": name})["path"]

    def script(self, body):
        """One post to the real script: its answer's bytes."""
        done = subprocess.run(["node", str(STUB), str(SCRIPT), str(self.root / "state.json"), "post"],
                              input=body, capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout.encode("utf-8")

    def drive(self):
        return json.loads((self.root / "state.json").read_text(encoding="utf-8"))

    def test_s1_storescript_list_get_reads_only_the_stores_copies(self):
        """s1.storescript.list-get: list shows every ledger copy and plan folder under the store and nothing outside;
        get gives a copy's bytes with a matching sha256; a wrong key, a file outside the store, a file that is no copy
        and a bad id are refused; the store is unchanged."""
        listed = json.loads(self.script(json.dumps({"key": "the-word", "action": "list"})))
        self.assertTrue(listed["ok"])
        self.assertEqual(sorted(f["id"] for f in listed["files"]), ["fileaaaa000001", "filebbbb000001", "planfolder00001"])
        shown = {f["id"]: f for f in listed["files"]}
        self.assertEqual(shown["fileaaaa000001"]["parentId"], "planfolder00001")
        self.assertEqual(shown["filebbbb000001"]["fileSize"], str(len(self.data)))
        got = json.loads(self.script(json.dumps({"key": "the-word", "action": "get", "id": "fileaaaa000001"})))
        self.assertTrue(got["ok"])
        self.assertEqual(base64.b64decode(got["content"]), self.data)
        self.assertEqual(got["sha256"], hashlib.sha256(self.data).hexdigest())
        self.assertEqual(got["file"]["title"], COPY_A)
        for body, error in (({"key": "wrong", "action": "list"}, "wrong key"),
                            ({"key": "the-word", "action": "get", "id": "outcopy0000001"}, "not a ledger copy"),
                            ({"key": "the-word", "action": "get", "id": "notacopy000001"}, "not a ledger copy"),
                            ({"key": "the-word", "action": "get", "id": "nosuchfile0001"}, "no such file"),
                            ({"key": "the-word", "action": "get", "id": "../x"}, "not a Drive id")):
            with self.subTest(body=body):
                said = json.loads(self.script(json.dumps(body)))
                self.assertFalse(said["ok"])
                self.assertIn(error, said["error"])
        after = self.drive()
        self.assertEqual((after["files"], after["folders"]), (self.state["files"], self.state["folders"]))

    def test_s1_storescript_join_keeps_the_listing_and_joins_each_copy(self):
        """s1.storescript.join: listing keeps the copies as a whole, fresh load listing; fetch joins a copy into the
        memory and keeps its Drive id; a copy whose bytes do not match the sha256 joins nothing."""
        self.assertEqual(storescript.listing(self.port, "s1"), (2, 2))
        listed = storeplans.listing(self.port, 0)
        self.assertEqual((listed["next"], listed["files"], listed["pages"]), ("", 2, 1))
        self.assertEqual(sorted(c["id"] for c in storeplans.copies(self.port)), ["fileaaaa000001", "filebbbb000001"])
        self.assertEqual(storescript.listing(self.port, "s1"), (2, 0))  # listed again: nothing new
        lines = storescript.fetch(self.port, [{"id": "fileaaaa000001", "title": COPY_A}])
        self.assertEqual(len(lines), 1)
        self.assertTrue(lines[0].startswith(COPY_A + ": "), lines[0])
        self.assertIn("fileaaaa000001", join.drive_ids(self.port.path))
        good = self.endpoint.reply
        self.endpoint.reply = lambda body: {**json.loads(good(body)), "sha256": "0" * 64}
        bad = storescript.fetch(self.port, [{"id": "filebbbb000001", "title": COPY_B}])
        self.assertIn("do not match", bad[0])
        self.assertNotIn("filebbbb000001", join.drive_ids(self.port.path))
        self.assertEqual(storescript.fetch(self.port, [{"id": "fileaaaa000001", "title": COPY_A}], budget_s=-1), [])


class SlowListTest(unittest.TestCase):
    def test_s1_storescript_slow_list_waits_longer_than_an_upload(self):
        """s1.storescript.slow-list: a script that answers its listing after longer than an upload may wait is still
        read; an upload keeps its own, shorter wait and gives up."""
        import inspect
        import time
        from harness.tests.utils.test_auto import ROOT as STORE
        port = LedgerPort(tree(self, {}))
        port.touch_session("s1")
        endpoint = Endpoint(self)

        def late(body):
            time.sleep(1.0)
            return {"ok": True, "files": [{"id": "fileaaaa000001", "title": COPY_A, "mimeType": "application/x-xz",
                                           "fileSize": "10", "parentId": "planfolder00001"}]}
        endpoint.reply = late
        self.assertEqual(inspect.signature(auto.send).parameters["timeout"].default, auto.TIMEOUT)
        self.assertGreater(storescript.LIST_WAIT, 104)  # the real store took 104 s
        self.assertGreater(storescript.COPY_WAIT, auto.TIMEOUT)
        with mock.patch.dict(os.environ, {store.ENV: STORE, auto.URL_ENV: endpoint.url, auto.KEY_ENV: "the-word"}):
            with mock.patch.object(storescript, "LIST_WAIT", 5):
                self.assertEqual(storescript.listing(port, "s1"), (1, 1))
            with mock.patch.object(auto, "post", return_value=b'{"ok": true}') as post:
                auto.send({"name": "x"})  # an upload: its own, shorter wait
            self.assertEqual(post.call_args.args[3], auto.TIMEOUT)


if __name__ == "__main__":
    unittest.main()
