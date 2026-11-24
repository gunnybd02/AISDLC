"""Acceptance tests of the copyfill child (locked): a ledger copy's answer (utils/ledger/copies.make) is one short
create_file call whose only value is a fill tag; the harness keeps the whole call: the copy's title, gzip, no
conversion, its sha256 reference, and parentId the storePath of its folder, or the id of a folder given by hand."""
import hashlib
import json
import re
import unittest
from pathlib import Path
from unittest import mock

from harness.assemble.engine.ports import LedgerPort
from harness.utils.contracts import Event
from harness.utils.forge import fill
from harness.utils.ledger import copies, layout, store
from harness.tests.e2e import copy_tree, git_repo

ROOT = "RootFolder0001"
TAG = re.compile(r"harness-fill:[0-9a-f]{12}")


class CopyFillAcceptanceTest(unittest.TestCase):
    def setUp(self):
        env = mock.patch.dict("os.environ", {store.ENV: ROOT})
        env.start()
        self.addCleanup(env.stop)
        self.port = LedgerPort(copy_tree(self))
        self.port.touch_session("s1")
        self.into = git_repo(self, {"a.py": "X = 1\n"})
        self.path = layout.scope_path(None, "manual", self.into.name)[1]
        layout.path_words(self.port, "s1", self.path)  # its folder is known: the answer holds no folder step
        layout.placed(self.port, Event("PostToolUse", "mcp__Google_Drive__search_files", {"query": "q"}, "s1", "/w",
                                       {"files": [{"id": "ProjFolder0001", "title": self.path[0],
                                                   "mimeType": store.FOLDER_MIME, "parentId": ROOT}]}))

    def short(self, text):
        """The one short create_file call of an answer, as a dict."""
        self.assertEqual(len(TAG.findall(text)), 1, text)
        found = re.search(r"create_file\s*(\{[^{}]*\})", text)
        self.assertIsNotNone(found, text)
        return json.loads(found.group(1))

    def test_ac1_the_answer_is_one_short_call(self):
        text = copies.make(self.port, "s1", "manual", str(self.into))
        call = self.short(text)
        self.assertEqual([TAG.fullmatch(str(v)) is not None for v in call.values()], [True])
        self.assertNotIn("sha256:", text)
        self.assertNotIn("parentId", text)
        self.assertNotIn("ProjFolder0001", text)

    def test_ac2_the_kept_call_is_whole(self):
        text = copies.make(self.port, "s1", "manual", str(self.into))
        kept = fill.call_in(self.port, text)
        self.assertIsNotNone(kept, text)
        self.assertEqual(kept["parentId"], {"storePath": self.path})
        self.assertEqual((kept["contentMimeType"], kept["disableConversionToGoogleType"]), ("application/gzip", True))
        sha, path = re.fullmatch(r"sha256:([0-9a-f]{64}):(.+)", kept["base64Content"]).groups()
        self.assertEqual(hashlib.sha256(Path(path).read_bytes()).hexdigest(), sha)
        self.assertTrue(kept["title"].endswith(".db.gz"), kept)

    def test_ac3_a_folder_given_by_hand_keeps_its_id(self):
        text = copies.make(self.port, "s1", "manual", str(self.into), folder="HandFolder0001")
        kept = fill.call_in(self.port, text)
        self.assertIsNotNone(kept, text)
        self.assertEqual(kept["parentId"], "HandFolder0001")


if __name__ == "__main__":
    unittest.main()
