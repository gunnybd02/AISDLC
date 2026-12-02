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

ROOT = "fakestoreroot000000001"
FOLDER = "application/vnd.google-apps.folder"


def answer(*entries):
    """A Drive search answer, as the tool gives it: {files: [...]}, as JSON text."""
    return json.dumps({"files": [dict(e) for e in entries]})


def folder(title, fid, parent="fakeprojectfolder00001"):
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
                folder("P186-aegis-salute-a-live-test", "f186", "fakeaegisfolder000001"),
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
                             "P186-aegis-salute-a-live-test", "parent": "fakeaegisfolder000001"}])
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

    def test_s2_store_load_pages_the_hook_names_the_next_page_then_says_the_listing_is_done(self):
        """s2.store.load-pages (plan 229): each answer of the load listing is kept as a page (its next token, copies and
        bytes); the hook's line names the next page's call with that token, then says the listing is done; listing
        sums the newest listing from its first page; another search is no page."""
        def page(call, token, files, given=""):
            body = {"files": files, **({"nextPageToken": token} if token else {})}
            args = json.loads(storeplans.load_call(given).split(" ", 1)[1])
            return Event("PostToolUse", "mcp__Google_Drive__search_files", args, "s1", "/w", json.dumps(body), call=call)
        with mock.patch.dict(os.environ, {store.ENV: ROOT}):
            first = json.loads(storeplans.load_call().split(" ", 1)[1])
            self.assertEqual((first["pageSize"], first["excludeContentSnippets"]), (50, True))
            self.assertIn(f"'{ROOT}' in ancestors", first["query"])
            self.assertNotIn("pageToken", first)
            self.assertIsNone(storeplans.listing(self.port, 0))
            a = dict(copy("session-turn-2026-12-02-0441-3.db.xz", "c1", "fs1"), fileSize="1000")
            b = dict(copy("child-stop-2026-12-01-0250-2.db.xz", "c2", "fk1"), fileSize="500")
            said = storeplans.seen(self.port, page("q1", "T2", [a, b]))
            self.assertIn("Store listing: 1 page(s) read, 2 copies so far.", "\n".join(said))
            self.assertEqual(json.loads(said[-1].split(" ", 1)[1])["pageToken"], "T2")
            c = dict(copy("plan-close-2026-11-30-0101-1.db.xz", "c3", "fp1"), fileSize="250")
            said = storeplans.seen(self.port, page("q2", "", [c], given="T2"))
            self.assertEqual(said[-1], "Store listing done: 3 copies in 2 page(s). Make the load call that named this "
                                       "search again: it now names the downloads the memory lacks.")
            self.assertEqual(storeplans.listing(self.port, 0), {"next": "", "files": 3, "bytes": 1750, "pages": 2})
            self.assertEqual({c["id"] for c in storeplans.copies(self.port)}, {"c1", "c2", "c3"})
            storeplans.seen(self.port, page("q3", "T9", [a]))  # a new listing starts at its own first page
            self.assertEqual(storeplans.listing(self.port, 0), {"next": "T9", "files": 1, "bytes": 1000, "pages": 1})
            other = search(f"'{ROOT}' in ancestors and title contains 'P'", answer(a))
            self.assertNotIn("Store listing", "\n".join(storeplans.seen(self.port, other)))
            self.assertEqual(storeplans.listing(self.port, 0)["pages"], 1)


if __name__ == "__main__":
    unittest.main()
