"""s2.lookback.story (plan 188): lookback.plan tells one plan's story from the ledger and the memory, by number or by
desk id (utils/ledger/story.py). A later revision's id names its plan; a child's own record is read from the memory
(a real child ledger, exported and joined); a child's copy not in the memory, and a plan in neither, name their copy
and its download, expected so the hook joins it."""
import json
import os
import unittest
from unittest import mock

from harness.assemble.engine.ports import LedgerPort
from harness.utils.contracts import YES
from harness.utils.ledger import fetch, store, storeplans, story
from harness.utils.ledger.export import snapshot
from harness.utils.ledger.join import join
from harness.utils.ledger.store import note
from harness.utils.plan import opening, tickets
from harness.utils.plan.approval import approvals
from harness.tests import tree
from harness.tests.e2e import copy_tree

ROOT = "1zYO2PjIXKTvO06DYcK-y_izEMnEVMh0G"


class StoryBase(unittest.TestCase):
    """A parent ledger: plan 1 (two revisions: ids 1 and 2) with a commit, two verifies, a refusal, a merged pull
    request and its delivery; plan 3 with two children: kid, whose own ledger is joined into the memory, and old, whose
    copy is known only by its Drive id. The child's own plan is plan 1 of its ledger."""

    def setUp(self):
        self.port = LedgerPort(copy_tree(self))
        self.port.touch_session("s1")
        self.root = tree(self, {"a.py": "X = 1\n"})
        self.desk = self.approve(self.port, "s1", "Add the export door")
        items = dict(self.port.revision(self.desk)["items"], what=["the export door, revised"])
        _, _, q = self.port.present(items, self.desk, sid="s1")
        approvals(self.port, "s1", {q: YES})  # revision 2: plan id 2
        self.port.write(self.rows_of_plan_1)
        self.parent = self.approve(self.port, "s1", "Greet people with children")  # plan 3
        self.port.write(self.children_of_plan_3)
        self.child_desk = self.join_child()

    def approve(self, port, sid, title):
        """Present and approve a plan by the form; its desk id."""
        desk, _, q = port.present({"title": title, "files": ["a.py"], "root": str(self.root)}, sid=sid)
        approvals(port, sid, {q: YES})
        return desk

    def rows_of_plan_1(self, con, rec):
        rec.insert(con, "rec_commits", {"plan_id": 2, "service": "", "commit_sha": "abc123def4567890", "at": 1000,
                                        "uid": "c1"})
        for ok in (0, 1):
            rec.insert(con, "pl_verify", {"uid": f"v{ok}", "sid": "s1", "plan_id": 2, "repo": "", "files": "[]",
                                          "tests": "[]", "commands": "[]", "code": 1 - ok, "ok": ok, "why": "",
                                          "ms": 5, "at": 2000 + ok})
        con.execute("INSERT INTO act_rule_decisions (uid, sid, agent, plan_id, rule, kind, tool, service, verdict, "
                    "detail, at) VALUES ('d1', 's1', '', 1, 'plan.outside', '', 'Edit', '', 'deny', '', 3000)")
        note(con, "mr.merged", "o/r", 7, json.dumps({"number": 7, "title": "Add the export door", "plan": 1,
                                                       "desk": self.desk, "child": "", "repo": "o/r"}), "s1", 4000)
        opening.event(con, rec, self.desk, "delivered", 2, 2, "s1")

    def children_of_plan_3(self, con, rec):
        for name, state in (("kid", "accepted"), ("old", "accepted")):
            con.execute("INSERT INTO pl_children (uid, plan_id, name, unit, state, round, sid, model, goal, ac, at) "
                        "VALUES (?, 3, ?, 'u', ?, 0, ?, 'claude-haiku-5-5', 'g', '[]', 5000)",
                        (f"k-{name}", name, state, f"session_{name}"))
        fresh = tickets.latest(con, "s1")
        tickets.save(con, {**fresh, "crew": {"old": {"state": "accepted", "stored": {
            "fileId": "F-old-copy-1234", "title": "child-stop-2026-11-28-1642-3.db.xz"}}}})

    def join_child(self):
        """kid's own ledger: its card plan (plan 1 there) and its role, exported as the store holds it and joined into
        the parent's memory. Its desk id."""
        kid = LedgerPort(copy_tree(self))
        kid.touch_session("c1")
        desk = self.approve(kid, "c1", "Card plan of kid")
        kid.write(lambda con, rec: tickets.save(con, {**tickets.latest(con, "c1"), "child": {
            "name": "kid", "plan": 3, "parent": "s1"}, "handback": {"at": 1795773371600},
            "orderTaken": {"round": 1, "kind": "stop", "at": 1795773509950}}))
        out = tree(self, {})
        path = snapshot(kid.path, out / "kid", {"title": "kid__x-001__t__stop__c__c1.db", "session": "c1"})["path"]
        join(self.port.path, [str(path)])
        return desk


class StoryTest(StoryBase):
    def test_each_behaviour_once_and_a_childs_card_plan_ends_with_its_handback_and_stop(self):
        """s2.story.tidy (plan 189): plan 179's story showed 12 behaviours for 6; a child's card plan read executing."""
        def kept(con, rec):
            for n, (plan, bid) in enumerate(((1, "s1.export"), (2, "s1.export"), (2, "s2.door"))):
                rec.insert(con, "pl_behaviors", {"uid": f"b{n}", "sid": "s1", "plan_id": plan, "repo": "", "op": "add",
                                                 "id": bid, "entry": "{}", "at": 100 + n})
        self.port.write(kept)
        text = story.tell(self.port.path, story.find(self.port.path, plan=1))
        self.assertIn("Behaviours (2): s1.export, s2.door", text)
        child = story.tell(self.port.path, story.find(self.port.path, desk=self.child_desk))
        self.assertIn("Now: the card plan of child kid (plan 3): handed back 2026-11-27 09:56; stopped 2026-11-27 09:58",
                      child)
        self.assertNotIn("Now: executing", child)

    def test_a_plan_by_number_tells_its_story_from_the_ledger(self):
        found = story.find(self.port.path, plan=1)
        self.assertEqual([(f.where, f.number, f.ids, f.desk) for f in found if f.where == "ledger"],
                         [("ledger", 1, [1, 2], self.desk)])
        text = story.tell(self.port.path, found)
        for part in (f'Plan 1 "Add the export door" ({self.desk}), read from the ledger',
                     "2 revisions: rev 1 approved", "rev 2 approved", "Now: delivered",
                     "Commits (1): abc123def456", "Verify: 2 runs, 1 green, 1 red", "Merged: #7 Add the export door (o/r)",
                     "Refused 1 time: plan.outside (1)",
                     "Also 1 more plan numbered 1 in the memory (another session's own numbering): "
                     f"{self.child_desk}"):
            self.assertIn(part, text)

    def test_a_later_revisions_id_names_its_plan(self):
        text = story.tell(self.port.path, story.find(self.port.path, plan=2))
        self.assertIn("id 2 is revision 2 of plan 1", text)
        self.assertIn('Plan 1 "Add the export door"', text)

    def test_a_childs_own_record_is_read_from_the_memory_and_a_missing_copy_is_named(self):
        text = story.tell(self.port.path, story.find(self.port.path, plan=3))
        self.assertIn("Children (2):", text)
        self.assertIn("- kid: accepted, round 0, claude-haiku-5-5; its own record is in the memory "
                      f"(its plan {self.child_desk})", text)
        self.assertIn("- old: accepted, round 0, claude-haiku-5-5; its own record is not in the memory: download "
                      'its copy child-stop-2026-11-28-1642-3.db.xz with download_file_content {"fileId": '
                      '"F-old-copy-1234"}; the hook joins it', text)
        self.assertIn("F-old-copy-1234", fetch.read(self.port.path.parent))  # expected: the hook joins it
        child = story.tell(self.port.path, story.find(self.port.path, desk=self.child_desk))
        self.assertIn(f'Plan 1 "Card plan of kid" ({self.child_desk}), read from the memory', child)

    def test_a_folder_with_no_close_copy_kept_names_its_newest_copy_and_the_search_asks_newest_first(self):
        """s1.story.copy-newest (plan 191): plan 190's folder showed only turn and push copies on Drive's first page, so
        lookback asked the same search 12 times; the copy search now asks newest first, and with no close copy kept the
        folder's newest copy (by its number) is named and expected."""
        with mock.patch.dict(os.environ, {store.ENV: ROOT}):
            self.port.write(lambda con, rec: note(con, "store.plan_folder", "P90-a-plan", "F90", ROOT, "s1", 1))
            text = story.missing(self.port, 90)
            call = json.loads(text.split("search_files ", 1)[1].split("; the harness", 1)[0])
            self.assertEqual((call["orderBy"], call["pageSize"], call["excludeContentSnippets"]),
                             ("modifiedTime desc", 20, True))
            self.assertIn("'F90' in parents", call["query"])
            self.port.write(lambda con, rec: [note(con, "store.copy", t, k, p, "s1", n) for n, (t, k, p) in enumerate((
                ("parent-turn-2026-11-30-0455-99.db.xz", "C99", "F90"),
                ("parent-push-2026-11-30-0457-258.db.xz", "C258", "F90"),
                ("parent-turn-2026-11-30-0457-259.db.xz", "C259", "F90"),
                ("child-stop-2026-11-30-0456-300.db.xz", "K300", "FKID")), start=2)])
            self.port.write(lambda con, rec: note(con, "store.folder_searched", "F90", "F90", "", "s1", 8))  # plan 192
            text = story.missing(self.port, 90)
            self.assertIn('its newest copy parent-turn-2026-11-30-0457-259.db.xz: download_file_content {"fileId": "C259"}',
                          text)
            self.assertIn("C259", fetch.read(self.port.path.parent))
            self.port.write(lambda con, rec: note(con, "store.copy", "parent-close-2026-11-30-0508-260.db.xz", "C260",
                                                  "F90", "s1", 9))
            self.assertIn('its copy parent-close-2026-11-30-0508-260.db.xz: download_file_content {"fileId": "C260"}',
                          story.missing(self.port, 90))

    def test_s2_story_close_first_the_newest_first_search_comes_before_an_older_copy(self):
        """s2.story.close-first (plan 192): the fresh session kept copies 258 and 259 of plan 190's folder from a search
        with no order; plan 191's fix would then name 259, made before the close. With no close copy kept and no
        newest-first search of the folder seen, missing names that search; once it is seen, the close copy it showed;
        a folder whose newest-first search showed no copy says so."""
        with mock.patch.dict(os.environ, {store.ENV: ROOT}):
            self.port.write(lambda con, rec: [note(con, "store.plan_folder", "P90-a-plan", "F90", ROOT, "s1", 1)] + [
                note(con, "store.copy", t, k, "F90", "s1", n) for n, (t, k) in enumerate((
                    ("parent-push-2026-11-30-0457-258.db.xz", "C258"), ("parent-turn-2026-11-30-0457-259.db.xz",
                                                                        "C259")), start=2)])
            text = story.missing(self.port, 90)
            self.assertNotIn("download_file_content", text)
            call = json.loads(text.split("search_files ", 1)[1].split("; the harness", 1)[0])
            self.assertEqual((call["orderBy"], call["pageSize"]), ("modifiedTime desc", 20))
            from harness.utils.contracts import Event
            self.assertIn("1 ledger copies kept", " ".join(storeplans.seen(self.port, Event(
                "PostToolUse", "mcp__Google_Drive__search_files", call, "s1", "/w", json.dumps({"files": [{
                    "id": "C260", "title": "parent-close-2026-11-30-0508-260.db.xz", "mimeType": "application/x-xz",
                    "parentId": "F90"}]})))))
            self.assertIn('its copy parent-close-2026-11-30-0508-260.db.xz: download_file_content {"fileId": "C260"}',
                          story.missing(self.port, 90))
            self.port.write(lambda con, rec: [note(con, "store.plan_folder", "P91-empty", "F91", ROOT, "s1", 9),
                                              note(con, "store.folder_searched", "F91", "F91", "", "s1", 10)])
            self.assertIn("The store's folder P91-empty shows no ledger copy of it", story.missing(self.port, 91))

    def test_s3_story_other_sessions_a_number_this_ledger_holds_names_the_other_sessions_folder(self):
        """s3.story.other-sessions (plan 192): plan 191 was this session's and the fresh session's; lookback.plan 191
        here told only this ledger's. story.others names each kept store folder of the number that is not this
        ledger's own (its store.folder notes), with its copy or its search; this ledger's own folder is not named."""
        with mock.patch.dict(os.environ, {store.ENV: ROOT}):
            self.port.write(lambda con, rec: [
                note(con, "store.folder", "P1-add-the-export-door", "FPROJ", "FOWN", "s1", 1),  # this ledger's own
                note(con, "store.plan_folder", "P1-add-the-export-door", "FOWN", "FPROJ", "s1", 2),
                note(con, "store.plan_folder", "P1-notes-of-another-session", "FOTHER", "FPROJ2", "s1", 3),
                note(con, "store.copy", "plan-turn-2026-11-30-0954-1.db.xz", "C1", "FOTHER", "s1", 4),
                note(con, "store.folder_searched", "FOTHER", "FOTHER", "", "s1", 5)])
            lines = story.others(self.port, 1)
            self.assertEqual(len(lines), 1)
            self.assertIn("Another session's plan 1 is in the store, folder P1-notes-of-another-session:", lines[0])
            self.assertIn('download_file_content {"fileId": "C1"}', lines[0])
            self.assertNotIn("P1-add-the-export-door", lines[0])
            self.assertEqual(story.others(self.port, 3), [])
            from harness.mcp.actions.lookback import Plan
            from harness.utils.contracts import ActionContext
            text = Plan().run(ActionContext({"ledger": self.port}), {"plan": 1})
            self.assertIn('Plan 1 "Add the export door"', text)
            self.assertIn("Another session's plan 1 is in the store, folder P1-notes-of-another-session", text)

    def test_a_plan_in_neither_names_its_copy_or_the_store_search(self):
        with mock.patch.dict(os.environ, {store.ENV: ROOT}):
            self.assertEqual(story.find(self.port.path, plan=9), [])
            text = story.missing(self.port, 9)
            self.assertIn("Plan 9 is in neither this ledger nor the memory.", text)
            self.assertIn("search_files", text)
            self.assertIn(ROOT, text)
            self.port.write(lambda con, rec: (note(con, "store.plan_folder", "P9-an-old-plan", "F9", ROOT, "s1", 1),
                                              note(con, "store.copy", "plan-close-2026-11-01-1000-3.db.xz", "C9",
                                                   "F9", "s1", 2)))
            text = story.missing(self.port, 9)
            self.assertIn('its copy plan-close-2026-11-01-1000-3.db.xz: download_file_content {"fileId": "C9"}', text)
            self.assertIn("C9", fetch.read(self.port.path.parent))
        self.assertIn("no store folder is set", story.missing(LedgerPort(copy_tree(self)), 9))


if __name__ == "__main__":
    unittest.main()
