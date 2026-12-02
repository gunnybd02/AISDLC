"""Load (plan 229, utils/report/load.py): the store's copies come into the memory with only the Drive calls the harness
names: the listing first, then the downloads the memory lacks in batches, then done."""
import json
import os
import time
import unittest
from pathlib import Path
from unittest import mock

from harness.assemble.engine.ports import LedgerPort
from harness.tests.e2e import copy_tree
from harness.utils.contracts import Event
from harness.tests import tree
from harness.tests.utils.test_auto import Endpoint
from harness.utils.ledger import auto, fetch, join, store, storeplans
from harness.utils.ledger.db import Ledger
from harness.utils.ledger.export import snapshot
from harness.utils.report import load

ROOT = "fakestoreroot000000001"


def copy(title, fid, parent):
    return {"id": fid, "title": title, "mimeType": "application/x-xz", "parentId": parent, "fileSize": "100"}


class LoadTest(unittest.TestCase):
    def setUp(self):
        self.port = LedgerPort(copy_tree(self))
        self.port.touch_session("s1")
        self.port.write(lambda con, rec: store.note(con, store.FOLDER, "session_01x", "fsessions", "fmine", "s1", 1))
        env = mock.patch.dict(os.environ, {store.ENV: ROOT})
        env.start()
        self.addCleanup(env.stop)

    def page(self, call, files, token="", given=""):
        """One answer of the load listing, read by the hook."""
        args = json.loads(storeplans.load_call(given).split(" ", 1)[1])
        body = {"files": files, **({"nextPageToken": token} if token else {})}
        return storeplans.seen(self.port, Event("PostToolUse", "mcp__Google_Drive__search_files", args, "s1", "/w",
                                                json.dumps(body), call=call))

    def test_s3_report_load_steps_list_then_download_what_the_memory_lacks_then_done(self):
        """s3.report.load-steps: no fresh listing names the search; a listing not done names its next page; listed,
        up to BATCH downloads of copies not in the memory and not this session's own (a child's copy in its own plan
        folder is loaded), each expected; a copy the memory holds is not named again; none left: done and analyze."""
        said = load.step(self.port)
        self.assertIn("Step 1, list the store", said[0])
        self.assertEqual(said[1], storeplans.load_call())
        mine = copy("session-turn-2026-12-02-0441-3.db.xz", "c1", "fmine")  # this session's own
        kid = copy("child-stop-2026-12-01-0250-2.db.xz", "c2", "fmine")  # a child's, in a folder this ledger made
        old = [copy(f"session-turn-2026-11-2{n}-0101-1.db.xz", f"o{n}", "fother") for n in range(3)]
        self.page("q1", [mine, kid], token="T2")
        said = load.step(self.port)
        self.assertIn("not done", said[0])
        self.assertIn('"pageToken": "T2"', said[1])
        self.page("q2", old, given="T2")
        with mock.patch.object(load, "BATCH", 2):
            said = load.step(self.port)
        self.assertIn("Step 2, load: 2 of the 4 copies the memory lacks (1 of this session's own left out)", said[0])
        self.assertEqual(said[1:], ['download_file_content {"fileId": "c2"} (child-stop-2026-12-01-0250-2.db.xz)',
                                    'download_file_content {"fileId": "o0"} (session-turn-2026-11-20-0101-1.db.xz)'])
        self.assertEqual(fetch.read(Path(self.port.path).parent)["o0"]["child"], "the store")
        join.keep_drive(self.port.path, "c2", "child")
        join.keep_drive(self.port.path, "o0", "o0")
        with mock.patch.object(load, "BATCH", 2):
            said = load.step(self.port)
        self.assertEqual([s.split('"')[3] for s in said[1:]], ["o1", "o2"])
        join.keep_drive(self.port.path, "o1", "o1")
        join.keep_drive(self.port.path, "o2", "o2")
        self.assertEqual(load.step(self.port), [
            "Loaded: the memory holds every copy the store showed (4 copies; 1 of this session's own left out, its "
            "ledger holds their rows). Next: run('report', 'analyze', {}) writes the page and answers the core results."])
        later = time.time() + 2 * 3600  # an hour on, the listing is old: the store is listed again
        with mock.patch.object(load.time, "time", return_value=later):
            self.assertEqual(load.step(self.port)[1], storeplans.load_call())

    def copy_bytes(self, name, uid):
        """A real ledger copy (.db.xz) of a session with one pl_logs row, as the store holds it."""
        root = tree(self, {})
        ledger = Ledger.open(root / "harness.db")
        ledger.write(lambda con: con.execute("INSERT INTO pl_logs (uid, body, at) VALUES (?, 'x', 1)", (uid,)))
        ledger.close()
        return Path(snapshot(root / "harness.db", root / "out", {"title": f"{name}__x-001__t__stop__c__s1.db",
                                                                  "session": name})["path"]).read_bytes()

    def test_s2_report_load_script_lists_and_joins_with_no_drive_call(self):
        """s2.report.load-script and s1.report.load-list-alone: with the store script set, a load call with no fresh
        listing only lists; the next calls join the copies the memory lacks, a batch per call, naming no Drive call; a script that fails falls back to the Drive calls with
        the reason."""
        import base64
        import hashlib
        kid, other = "child-stop-2026-12-01-0250-2.db.xz", "session-turn-2026-11-20-0101-1.db.xz"
        data = {"c2": self.copy_bytes("kid", "k1"), "o1": self.copy_bytes("other", "o1")}
        listing = [copy(kid, "c2", "fmine"), copy(other, "o1", "fother"),
                   copy("session-turn-2026-12-02-0441-3.db.xz", "c1", "fmine")]  # the last: this session's own
        titles = {"c2": kid, "o1": other}

        def reply(body):
            if body.get("action") == "list":
                return {"ok": True, "files": listing}
            raw = data[body["id"]]
            return {"ok": True, "file": {"id": body["id"], "title": titles[body["id"]]},
                    "content": base64.b64encode(raw).decode(), "sha256": hashlib.sha256(raw).hexdigest()}
        endpoint = Endpoint(self)
        endpoint.reply = reply
        with mock.patch.dict(os.environ, {auto.URL_ENV: endpoint.url, auto.KEY_ENV: "the-word"}):
            with mock.patch.object(load, "BATCH", 1):
                listed = load.step(self.port)
                first = load.step(self.port)
                second = load.step(self.port)
            third = load.step(self.port)
        self.assertEqual(listed, ["Listed through the store script: 3 copies (3 not known before), 2 the memory lacks. "
                                  "Make this load call again: it reads them."])  # s1.report.load-list-alone
        self.assertIn("Loaded through the store script: 1 of the 2 copies the memory lacked", first[0])
        self.assertIn("1 left: make this load call again", first[0])
        self.assertIn("none left", second[0])
        self.assertTrue(third[0].startswith("Loaded: the memory holds every copy the store showed (2 copies; 1 of"))
        self.assertFalse([x for x in listed + first + second + third
                          if "download_file_content" in x or "search_files" in x])
        self.assertLessEqual({"c2", "o1"}, set(join.drive_ids(self.port.path)))
        self.assertEqual([b.get("action") for b in endpoint.got], ["list", "get", "get"])

        endpoint.reply = lambda body: {"ok": False, "error": "boom"}
        fresh = LedgerPort(copy_tree(self))
        fresh.write(lambda con, rec: store.note(con, store.FOLDER, "session_01x", "fsessions", "fmine", "s1", 1))
        with mock.patch.dict(os.environ, {auto.URL_ENV: endpoint.url, auto.KEY_ENV: "the-word"}):
            said = load.step(fresh)
        self.assertIn("The store script could not be used", said[0])
        self.assertIn("boom", said[0])
        self.assertIn("Step 1, list the store", said[1])
        self.assertEqual(said[2], storeplans.load_call())

    def test_s3_report_load_steps_with_no_store_is_refused(self):
        """s3.report.load-steps: with no store folder set there is nothing to load."""
        with mock.patch.dict(os.environ, {store.ENV: ""}):
            with self.assertRaisesRegex(load.LoadError, "no store to load from"):
                load.step(self.port)

    def test_s3_store_old_copies_a_load_page_keeps_them_apart_and_load_names_their_downloads(self):
        """s3.store.old-copies (plan 230): 9 copies named the long way were never loaded. A load page keeps them as old
        copies (counted in the listing, apart from the short-named ones other code reads), and load names their
        downloads after the others."""
        name = "330e9430-888c-5a3d-888b-9df46a0b1e0c__9f6eee-064__20261121T094559Z__plan-close__c300e36__s3f1.db.gz"
        new = copy("child-stop-2026-12-01-0250-2.db.xz", "c2", "fkid")
        said = self.page("q1", [copy(name, "o1", "fdb"), new])
        self.assertIn("Store listing done: 2 copies in 1 page(s).", "\n".join(said))
        self.assertEqual([c["id"] for c in storeplans.copies(self.port)], ["c2"])
        self.assertEqual([c["id"] for c in storeplans.copies(self.port, old=True)], ["c2", "o1"])
        downloads = load.step(self.port)[1:]
        self.assertEqual(downloads, ['download_file_content {"fileId": "c2"} (child-stop-2026-12-01-0250-2.db.xz)',
                                     f'download_file_content {{"fileId": "o1"}} ({name})'])


if __name__ == "__main__":
    unittest.main()
