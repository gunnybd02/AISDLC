"""s1.store.numbers (plan 188): every ledger numbers its plans from 1, so a new session's plan 1 would clash with the
older plan 1 the store names. A Drive answer to a search under the store keeps each plan folder and ledger copy it
shows (utils/ledger/storeplans.py); a plan the form approves takes the next number after the highest the ledger or the
store holds; a child's grant plan keeps the ledger's own count; a fresh ledger's plan_present names the one search."""
import json
import os
import unittest
from unittest import mock

from harness.assemble.engine.ports import LedgerPort
from harness.utils.contracts import YES, Event
from harness.utils.ledger import store, storeplans
from harness.utils.plan.approval import approvals
from harness.tests import tree
from harness.tests.e2e import copy_tree

ROOT = "1zYO2PjIXKTvO06DYcK-y_izEMnEVMh0G"
FOLDER = "application/vnd.google-apps.folder"


def answer(*entries):
    """A Drive search answer, as the tool gives it: {files: [...]}, as JSON text."""
    return json.dumps({"files": [dict(e) for e in entries]})


def folder(title, fid, parent="1Ofh2eFndzw31R1wrL2AGmLfWQINJLSgX"):
    return {"id": fid, "title": title, "mimeType": FOLDER, "parentId": parent}


def copy(title, fid, parent):
    return {"id": fid, "title": title, "mimeType": "application/x-xz", "parentId": parent}


def search(query, response, tool="mcp__Google_Drive__search_files"):
    return Event("PostToolUse", tool, {"query": query}, "s1", "/w", response)


class StorePlansTest(unittest.TestCase):
    def setUp(self):
        self.port = LedgerPort(copy_tree(self))
        self.port.touch_session("s1")
        self.root = tree(self, {"a.py": "X = 1\n"})

    def approve(self, title, sid="s1", by=""):
        """Present and approve a plan in sid (by the form, or by a grant); its plan number."""
        _, _, q = self.port.present({"title": title, "files": ["a.py"], "root": str(self.root)}, sid=sid)
        if by:
            from harness.utils.plan.opening import open_plan
            waiting = self.port.revision(self.port.rows("SELECT plan_id FROM pl_plan_revs ORDER BY at DESC LIMIT 1")[0]
                                         ["plan_id"])
            return self.port.write(lambda con, rec: open_plan(con, rec, sid, waiting, None, by))
        approvals(self.port, sid, {q: YES})
        return self.port.ticket(sid)["plan"]["id"]

    def test_the_named_search_is_small_enough_for_the_hook_to_read(self):
        """s1.store.search-small (plan 189): a 100-folder answer was too big for the hook to read (plan 188 live)."""
        with mock.patch.dict(os.environ, {store.ENV: ROOT}):
            call = json.loads(storeplans.search_call().split(" ", 1)[1])
        self.assertEqual((call["pageSize"], call["orderBy"], call["excludeContentSnippets"]), (20, "modifiedTime desc", True))
        self.assertIn(f"'{ROOT}' in ancestors", call["query"])

    def test_a_store_search_keeps_its_plan_folders_and_copies_and_numbers_carry_on(self):
        with mock.patch.dict(os.environ, {store.ENV: ROOT}):
            self.assertTrue(storeplans.fresh(self.port))
            self.assertIn(ROOT, storeplans.search_call())
            said = storeplans.seen(self.port, search(f"mimeType = '{FOLDER}' and '{ROOT}' in ancestors", answer(
                folder("P187-design-look-back-a-proposal-no-code", "f187"),
                folder("P186-aegis-salute-a-live-test", "f186", "12pyb1Z0xGU0aFY5ps3_g2j5H1feNyMGw"),
                folder("salute", "fsal", "f186"), folder("Plans of mine", "fx"),
                copy("plan-close-2026-11-30-0309-254.db.xz", "c254", "f187"),
                copy("child-stop-2026-11-30-0240-2.db.xz", "c2", "fsal"),
                copy("notes.txt", "n1", "f187"))))
            self.assertEqual(said, ["The store shows plan folders up to P187: a plan approved here takes a higher "
                                    "number (2 plan folders and 2 ledger copies kept)."])
            self.assertFalse(storeplans.fresh(self.port))  # the store was searched
            self.assertEqual(storeplans.floor_of(self.port), 187)
            self.assertEqual({c["title"]: (c["id"], c["parent"]) for c in storeplans.copies(self.port)},
                             {"plan-close-2026-11-30-0309-254.db.xz": ("c254", "f187"),
                              "child-stop-2026-11-30-0240-2.db.xz": ("c2", "fsal")})
            self.assertEqual(storeplans.plan_folders(self.port, 186), [{"id": "f186", "title":
                             "P186-aegis-salute-a-live-test", "parent": "12pyb1Z0xGU0aFY5ps3_g2j5H1feNyMGw"}])
            self.assertEqual(storeplans.seen(self.port, search(f"'{ROOT}' in ancestors", answer(
                folder("P187-design-look-back-a-proposal-no-code", "f187")))), [])  # kept once: nothing new
            self.assertEqual(self.approve("first plan here"), 188)  # carries on from the store
            self.assertEqual(self.approve("second plan here"), 189)
            self.assertEqual(self.approve("a child's card plan", sid="s2", by="grant of plan 188 (s1)"), 190)

    def test_a_plan_folders_newest_first_copy_search_is_kept_as_searched(self):
        """s2.story.close-first (plan 192): the hook keeps that a plan folder's copies were searched newest first, so
        story.missing knows when an older copy may be named; a search with no order is not that search."""
        with mock.patch.dict(os.environ, {store.ENV: ROOT}):
            query = f"'F190' in parents and '{ROOT}' in ancestors"
            unordered = search(query, answer(copy("parent-turn-2026-11-30-0457-259.db.xz", "c259", "F190")))
            storeplans.seen(self.port, unordered)
            self.assertFalse(storeplans.searched(self.port, "F190"))
            ordered = Event("PostToolUse", "mcp__Google_Drive__search_files",
                            {"query": query, "orderBy": "modifiedTime desc"}, "s1", "/w",
                            answer(copy("parent-close-2026-11-30-0508-260.db.xz", "c260", "F190")))
            self.assertEqual(storeplans.seen(self.port, ordered), [
                "The store shows plan folders up to P0: a plan approved here takes a higher number (0 plan folders and 1 "
                "ledger copies kept)."])
            self.assertTrue(storeplans.searched(self.port, "F190"))
            self.assertFalse(storeplans.searched(self.port, "F191"))

    def test_s4_a_newest_first_search_of_the_store_is_kept_once_with_its_copies_in_order(self):
        """s4.storeplans.newest-search: a newest-first search of the store is kept once, with its copies in order;
        other searches are not."""
        with mock.patch.dict(os.environ, {store.ENV: ROOT}):
            query = f"'{ROOT}' in ancestors and mimeType = 'application/x-xz'"
            files = answer(copy("session-turn-end-2026-12-01-0210-301.db.xz", "c301", "fs"),
                           copy("plan-close-2026-11-30-0309-254.db.xz", "c254", "f187"))
            storeplans.seen(self.port, search(query, files))  # no order: not the newest
            storeplans.seen(self.port, Event("PostToolUse", "mcp__Google_Drive__search_files",
                                             {"query": f"'F1' in parents and {query}", "orderBy": "modifiedTime desc"},
                                             "s1", "/w", files, call="toolu_8"))  # one folder only: its own target
            self.assertIsNone(storeplans.newest_copies(self.port, 0))  # no store-wide search yet
            self.assertEqual([c["id"] for c in storeplans.newest_copies(self.port, 0, "F1")], ["c301", "c254"])  # 214
            newest = Event("PostToolUse", "mcp__Google_Drive__search_files",
                           {"query": query, "orderBy": "modifiedTime desc"}, "s1", "/w", files, call="toolu_9")
            storeplans.seen(self.port, newest)
            storeplans.seen(self.port, newest)  # the same answer read twice is kept once
            self.assertEqual([c["id"] for c in storeplans.newest_copies(self.port, 0)], ["c301", "c254"])
            self.assertEqual(len(self.port.rows("SELECT 1 AS x FROM pl_notes WHERE kind = ? AND target = 'store'",
                                                (storeplans.NEWEST,))), 1)
            self.assertIsNone(storeplans.newest_copies(self.port, 2 ** 62))  # none read since then

    def test_a_grant_plan_keeps_the_ledgers_count_and_other_searches_keep_nothing(self):
        with mock.patch.dict(os.environ, {store.ENV: ROOT}):
            self.assertEqual(storeplans.seen(self.port, search("title contains 'P'", answer(  # not under the store
                folder("P900-not-ours", "f900")))), [])
            self.assertEqual(storeplans.seen(self.port, search(f"'{ROOT}' in ancestors", answer(
                folder("P900-not-ours", "f900")), tool="mcp__github__search_code")), [])  # not a Drive search
            self.assertEqual(storeplans.floor_of(self.port), 0)
            storeplans.seen(self.port, search(f"'{ROOT}' in ancestors", answer(folder("P50-old", "f50"))))
            self.assertEqual(self.approve("a child's card plan", sid="s2", by="grant of plan 3 (s1)"), 1)  # its own count
            self.assertEqual(self.approve("a plan by the form"), 51)
        with mock.patch.dict(os.environ, {store.ENV: ""}):
            self.assertFalse(storeplans.fresh(LedgerPort(copy_tree(self))))  # no store: nothing to search


if __name__ == "__main__":
    unittest.main()
