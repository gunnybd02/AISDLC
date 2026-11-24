"""Acceptance tests of the folderfill child (locked): the folder steps of a store path are short calls (fill tags) for
its first unknown level only, kept with the real id of the known parent; a Drive answer that records that level gives
the next level's short calls (layout.placed); each ticket upload is a short create_file call whose kept parentId is
the storePath of its child folder (issues.upload_words)."""
import re
import unittest
from unittest import mock

from harness.assemble.engine.ports import LedgerPort
from harness.utils.contracts import Event
from harness.utils.forge import fill
from harness.utils.ledger import layout, store
from harness.utils.orchestra import issues
from harness.tests import tree

ROOT = "RootFolder0001"
TAG = re.compile(r"harness-fill:([0-9a-f]{12})")
PATH = ["proj", "P9-t", "api"]


class FolderFillAcceptanceTest(unittest.TestCase):
    def setUp(self):
        env = mock.patch.dict("os.environ", {store.ENV: ROOT})
        env.start()
        self.addCleanup(env.stop)
        self.port = LedgerPort(tree(self, {}))

    def kept(self, text):
        """(tool, kept call) of each fill tag in a text, in order."""
        out = []
        for code in TAG.findall(text):
            row = fill.kept(self.port, code)
            self.assertIsNotNone(row, code)
            out.append((row["tool"], row["call"]))
        return out

    def test_ac1_and_ac2_the_first_unknown_level_is_two_short_calls_with_the_real_parent(self):
        words, _ = layout.path_words(self.port, "s1", PATH)
        self.assertNotIn("<the id Drive gave for", words)
        calls = self.kept(words)
        self.assertEqual([t for t, _ in calls], ["search_files", "create_file"], words)
        search, make = calls[0][1], calls[1][1]
        self.assertIn("title = 'proj'", search["query"])
        self.assertIn(f"parentId = '{ROOT}'", search["query"])
        self.assertEqual((make["title"], make["contentMimeType"], make["parentId"]), ("proj", store.FOLDER_MIME, ROOT))

    def test_ac3_a_recorded_level_gives_the_next_levels_short_calls(self):
        layout.path_words(self.port, "s1", PATH)
        notes = layout.placed(self.port, Event(
            "PostToolUse", "mcp__Google_Drive__create_file",
            {"title": "proj", "contentMimeType": store.FOLDER_MIME, "parentId": ROOT}, "s1", "/w",
            {"id": "ProjFolder0001", "title": "proj", "mimeType": store.FOLDER_MIME, "parentId": ROOT}))
        calls = self.kept("\n".join(notes))
        self.assertEqual([t for t, _ in calls], ["search_files", "create_file"], notes)
        self.assertIn("title = 'P9-t'", calls[0][1]["query"])
        self.assertIn("parentId = 'ProjFolder0001'", calls[0][1]["query"])
        self.assertEqual((calls[1][1]["title"], calls[1][1]["parentId"]), ("P9-t", "ProjFolder0001"))

    def test_ac4_each_ticket_upload_is_a_short_call_with_a_store_path(self):
        plan = {"id": 9, "title": "t", "repos": {"h": {"url": "https://github.com/o/proj"}},
                "children": [{"name": "api"}, {"name": "web"}]}
        files = {name: {"title": f"pd-x__{name}__abc.csv", "drive": "ticket.csv", "sha256": "0" * 64,
                        "path": f"/w/.harness-export/pd-x__{name}__abc.csv"} for name in ("api", "web")}
        text = issues.upload_words(self.port, "s1", plan, files, ROOT)
        uploads = [c for t, c in self.kept(text) if t == "create_file" and c.get("title") == "ticket.csv"]
        self.assertEqual([u["parentId"] for u in uploads],
                         [{"storePath": layout.run_path(plan, n)} for n in ("api", "web")], text)
        self.assertNotIn("sha256:", text)


if __name__ == "__main__":
    unittest.main()
