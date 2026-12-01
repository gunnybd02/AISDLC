"""Auto (plan 219, utils/ledger/auto.py): at a due backup the harness sends the copy itself to the upload address the
user set up, and the turn is not held; its answer is kept as a model's upload is (the copy, each folder of its path).
When no address is set, or it fails, the turn is held for the model's one call, with the reason (copies.due)."""
import base64
import hashlib
import http.server
import json
import os
import threading
import unittest
from unittest import mock

from harness.assemble.engine.ports import LedgerPort, PlanState
from harness.tests import tree
from harness.utils.contracts import Event
from harness.utils.ledger import auto, copies, layout, pace, store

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


if __name__ == "__main__":
    unittest.main()
