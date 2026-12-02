"""Storestats (plan 229, utils/report/storestats.py): the store part of a report from the copies the hook kept, the
newest listing and the memory's Drive ids."""
import json
import os
import unittest
from unittest import mock

from harness.assemble.engine.ports import LedgerPort
from harness.tests.e2e import copy_tree
from harness.utils.contracts import Event
from harness.utils.ledger import join, store, storeplans
from harness.utils.report import storestats

ROOT = "fakestoreroot000000001"


def copy(title, fid, parent, size):
    return {"id": fid, "title": title, "mimeType": "application/x-xz", "parentId": parent, "fileSize": str(size)}


class StoreStatsTest(unittest.TestCase):
    def setUp(self):
        self.port = LedgerPort(copy_tree(self))
        self.port.touch_session("s1")

    def test_s4_report_store_stats_kinds_loaded_own_missing_folders_size_and_days(self):
        """s4.report.store-stats: copies by kind, how many the memory holds, this session's own, the missing ones, the
        folders, the newest listing's copies and bytes, and the copies per day of their names."""
        self.assertEqual(storestats.analyze(self.port)["copies"], 0)  # nothing kept yet: zeros, not an error
        self.port.write(lambda con, rec: store.note(con, store.FOLDER, "session_01x", "fsessions", "fmine", "s1", 1))
        files = [copy("session-turn-2026-12-01-0441-3.db.xz", "c1", "fmine", 1000),
                 copy("session-turn-2026-12-02-0101-1.db.xz", "c2", "fother", 2000),
                 copy("plan-close-2026-12-02-0202-1.db.xz", "c3", "fplan", 300),
                 copy("child-stop-2026-11-30-0250-2.db.xz", "c4", "fkid", 200)]
        with mock.patch.dict(os.environ, {store.ENV: ROOT}):
            args = json.loads(storeplans.load_call().split(" ", 1)[1])
            storeplans.seen(self.port, Event("PostToolUse", "mcp__Google_Drive__search_files", args, "s1", "/w",
                                             json.dumps({"files": files}), call="q1"))
        join.keep_drive(self.port.path, "c2", "c2")
        found = storestats.analyze(self.port)
        self.assertEqual(found["kinds"], {"session": 2, "plan": 1, "parent": 0, "child": 1, "old": 0})
        self.assertEqual((found["copies"], found["loaded"], found["own"], found["missing"], found["folders"]),
                         (4, 1, 1, 2, 4))
        self.assertEqual((found["listed"], found["bytes"], found["first"], found["last"]), (4, 3500, "2026-11-30",
                                                                                          "2026-12-02"))
        self.assertEqual(found["days"], {"2026-11-30": 1, "2026-12-01": 1, "2026-12-02": 2})
        self.assertEqual(storestats.text(found), [
            "Store: 4 ledger copies (2 session, 1 plan, 1 child) in 4 folders, 0.0 MB listed, 2026-11-30 to 2026-12-02; "
            "in the memory 1, this session's own 1, missing 2."])

    def test_s3_store_old_copies_are_counted_with_their_day(self):
        """s3.store.old-copies (plan 230): a copy named the long way (before short names) is counted as old, its day
        read from its long name, and is missing until it is loaded."""
        old = copy("330e9430-888c-5a3d-888b-9df46a0b1e0c__9f6eee-064__20261121T094559Z__plan-close__c300e36__s3f1.db.gz",
                   "o1", "fdb", 2598522)
        with mock.patch.dict(os.environ, {store.ENV: ROOT}):
            args = json.loads(storeplans.load_call().split(" ", 1)[1])
            storeplans.seen(self.port, Event("PostToolUse", "mcp__Google_Drive__search_files", args, "s1", "/w",
                                             json.dumps({"files": [old]}), call="q1"))
        found = storestats.analyze(self.port)
        self.assertEqual((found["copies"], found["kinds"]["old"], found["missing"], found["first"]),
                         (1, 1, 1, "2026-11-21"))
        self.assertIn("(1 old)", storestats.text(found)[0])


if __name__ == "__main__":
    unittest.main()
