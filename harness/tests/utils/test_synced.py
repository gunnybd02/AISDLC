"""orchestra and the store: each child's copies are in its own folder of the project tree with a short child- name;
the hook reads Drive's own answer and tells whose copy it is by that folder; a plan is delivered and a child archived
only once its database is in the store (newer than its handback, a minute of slack), or the user waived it for a child
that can never upload."""
import re
import time
import unittest
from unittest import mock

from harness.assemble.engine.runner import Act
from harness.utils.contracts import Event, Verdict
from harness.utils.forge import fill
from harness.utils.ledger import layout, store
from harness.utils.orchestra import cleanup, crew, land, review, synced
from harness.utils.plan import tickets
from harness.tests import tree
from harness.tests.utils.test_review import UNITS, FakeGitHub, Scenario

FOLDER = "1AbCdEfGhIjKlMnOpQrStUv"


def title(seconds=None, seq=2):
    """A child copy's Drive name, as layout.short_name makes it."""
    return layout.short_name("child", "handback", int((time.time() + 5 if seconds is None else seconds) * 1000), seq)


class SyncedTest(Scenario):
    def setUp(self):
        super().setUp()
        env = mock.patch.dict("os.environ", {store.ENV: FOLDER})
        env.start()
        self.addCleanup(env.stop)
        self.child_folder = self.known_folders()

    def known_folders(self):
        """The child's folder of the project tree, as the hook kept it when its ticket was uploaded."""
        ticket = self.port.ticket("s1")
        if not layout.run_path(ticket["plan"], "hello"):
            plan = {**ticket["plan"], "repos": {"probe": {"url": "https://github.com/o/r"}}}
            self.port.write(lambda con, rec: tickets.save(con, {**tickets.latest(con, "s1"), "plan": plan}))
        parent = FOLDER
        for i, name in enumerate(layout.run_path(self.port.ticket("s1")["plan"], "hello")):
            made = f"1KeptFolder{i:06d}x"
            self.port.write(lambda con, rec, n=name, p=parent, m=made: store.note(con, store.FOLDER, n, p, m, "s1", 1))
            parent = made
        return parent

    def drive_answer(self, files, sid="s1", parent=None, given=None, cwd="/w"):
        """The hook's Act on a Drive search whose answer lists files (in the child's folder unless said); cwd is the
        session's folder (/w is none: the plan-close copy is then left to the model)."""
        where = self.child_folder if parent is None else parent
        answer = {"files": [{"id": f"1File{i:06d}xyz", "title": t, **({"parentId": where} if where else {})}
                            for i, t in enumerate(files)]}
        return Act(self.port).run(Event("PostToolUse", "mcp__caaed075-x__search_files", given or {"query": "q"}, sid,
                                        cwd, answer), {}, Verdict("allow"))

    def accepted_and_merged(self):
        github = FakeGitHub(self.repo)
        self.hand_back()
        self.check()
        review.accept(self.port, "s1", "hello", UNITS, github)
        self.port.write(lambda con, rec: __import__("harness.utils.plan.tickets", fromlist=["x"]).save(
            con, {**self.port.ticket("s1"), "phase": "deliver"}))  # the parent's own step is done
        return github

    def test_every_copy_of_a_run_carries_its_plan_marker(self):
        ticket = self.port.ticket("s1")
        self.assertEqual(crew.store_tag(ticket), f"orch.{ticket['draft']}.parent")
        self.assertEqual(crew.store_tag({"child": {"draft": "pd-x1", "name": "api"}}), "orch.pd-x1.api")
        self.assertEqual(crew.store_tag({}), "")
        record = store.begin(self.port, "s1", "handback", tag="orch.pd-x1.api")
        self.assertIn("__handback__orch.pd-x1.api__", record["title"])
        self.assertEqual(record["plan"], "orch.pd-x1.api")
        self.assertNotIn("orch", store.begin(self.port, "s1", "manual", tag="bad tag")["title"])

    def test_the_hook_keeps_a_childs_copy_from_drives_own_answer(self):
        """s3.synced: a child- copy in the child's folder is its copy; the folder tells whose, not the name."""
        notes = self.drive_answer([title(), "parent-close-2026-11-22-1030-3.db.gz", "notes.txt"])
        self.assertEqual(len(notes), 1)
        stored = self.port.ticket("s1")["crew"]["hello"]["stored"]
        self.assertEqual(stored["fileId"], "1File000000xyz")
        self.assertEqual(self.drive_answer([title(seq=9)], parent="1SomeOtherFolder01"), [])  # not a child's folder
        self.assertEqual(self.drive_answer([title(seq=9)], sid="s9"), [])  # not this session's plan

    def test_the_hook_keeps_a_childs_xz_copy_too(self):
        """p134.xzcopy.ac4: a child's .db.xz copy in the child's folder is found as a .db.gz one is (ac6)."""
        notes = self.drive_answer([title(), "parent-close-2026-11-22-1030-3.db.xz", "notes.txt"])
        self.assertEqual(len(notes), 1)
        self.assertTrue(synced.COPY.match("child-stop-2026-11-22-1030-4.db.xz"))
        self.assertTrue(synced.COPY.match("child-stop-2026-11-22-1030-4.db.gz"))
        self.assertFalse(synced.COPY.match("child-stop-2026-11-22-1030-4.db.bz2"))

    def test_the_newest_copy_wins_within_one_minute(self):
        """s1.synced.newest (plan 178): plan 177's child made its handback and stop copies in one minute and Drive
        listed the stop copy first; the handback copy was kept. The copy number breaks the tie: in one answer and
        across answers, the higher number of the same minute is kept, whatever the order."""
        at = int((time.time() + 5) * 1000)
        handback, stop = layout.short_name("child", "handback", at, 1), layout.short_name("child", "stop", at, 2)
        self.assertEqual(handback[:-len("-1.db.xz")], stop.replace("stop", "handback")[:-len("-2.db.xz")])
        kept = lambda: self.port.ticket("s1")["crew"]["hello"]["stored"]
        self.drive_answer([stop, handback])  # the stop copy listed first, as Drive did in plan 177
        self.assertEqual(kept()["title"], stop)
        self.assertEqual(kept()["n"], 2)
        self.assertEqual(self.drive_answer([handback]), [])  # an older copy of the same minute replaces nothing
        self.assertEqual(kept()["title"], stop)
        self.drive_answer([title(seconds=at / 1000 - 120, seq=7)])  # a higher number of an older minute: not newer
        self.assertEqual(kept()["title"], stop)

    def test_a_kept_handback_copy_gives_way_to_a_stop_copy_of_the_same_minute(self):
        """s1.synced.newest (plan 178): the handback copy is kept first; a later answer with the stop copy of its minute
        replaces it (a strictly later minute was needed before)."""
        at = int((time.time() + 5) * 1000)
        handback, stop = layout.short_name("child", "handback", at, 1), layout.short_name("child", "stop", at, 2)
        self.drive_answer([handback])
        notes = self.drive_answer([handback, stop])
        self.assertTrue(notes and notes[0].startswith(f"Verified in the store: hello's database {stop}"), notes)
        self.assertEqual(self.port.ticket("s1")["crew"]["hello"]["stored"]["title"], stop)

    def test_after_a_stop_order_the_close_waits_for_the_stop_copy(self):
        """s5.synced.stop-wait (plan 179): plan 172's autopilot closed on the handback copy alone and the stop copy
        never joined the memory. After a stop order (its order.sent note) the child is synced only by its stop copy
        (child-stop-...), until 10 minutes after the stop; then its handback copy is enough again."""
        import json
        self.accepted_and_merged()
        stop_at = int(time.time() * 1000)
        self.port.write(lambda con, rec: con.execute(
            "INSERT INTO pl_notes (uid, kind, target, key, text, why, sid, at) VALUES ('o1', 'order.sent', 'hello', '1', ?, "
            "'', 's1', ?)", (json.dumps({"kind": "stop", "to": "review of #5", "mac": "m"}), stop_at)))
        notes = self.drive_answer([title(seq=1)])  # its handback copy, of the stop's minute
        self.assertFalse(any(n.startswith("Autopilot: Plan ") for n in notes), notes)
        ticket = self.port.ticket("s1")
        self.assertEqual(synced.synced(self.port, ticket, "hello"), "its stop copy is not in the store yet")
        self.assertIn("its stop copy is not in the store yet", land.close(self.port, "s1", folder=FOLDER))
        self.assertIsNone(synced.synced(self.port, ticket, "hello", now_ms=stop_at + synced.STOP_WAIT_MS + 1))
        stop = layout.short_name("child", "stop", int((time.time() + 5) * 1000), 2)
        notes = self.drive_answer([stop])  # the stop copy arrives: the autopilot closes the plan on it
        self.assertTrue(notes[-1].startswith("Autopilot: Plan "), notes)
        self.assertIn(stop, notes[0])

    def test_a_search_in_the_childs_folder_tells_whose_copy_it_is(self):
        """An answer that names no parent: the folder the search names (parentId = ...) is the copy's."""
        given = {"query": f"title contains 'child-' and parentId = '{self.child_folder}'"}
        self.assertEqual(len(self.drive_answer([title()], parent="", given=given)), 1)

    def test_close_delivers_only_when_every_child_is_in_the_store(self):
        self.accepted_and_merged()
        text = land.close(self.port, "s1", folder=FOLDER)
        self.assertIn("Not synced yet: hello (no copy found)", text)
        self.assertNotIn("send_message", text)  # no message reaches a child: search again, then ask the user
        self.assertIn("search again a little later", text)
        self.assertIn(f"title contains 'child-' and '{FOLDER}' in ancestors", text)
        self.assertEqual(self.port.ticket("s1")["state"], "open")
        self.drive_answer([title(seconds=time.time() - 3600)])
        self.assertIn("older than its handback", land.close(self.port, "s1", folder=FOLDER))
        notes = self.drive_answer([title(seq=3)])  # the autopilot closes it at the copy it was waiting for
        self.assertTrue(notes[-1].startswith("Autopilot: Plan "), notes)
        self.assertIn("is delivered", notes[-1])
        self.assertIn("parent-close", notes[-1])  # the parent saves its own ledger too, in the plan's folder

    def test_one_search_under_the_store_finds_every_child_copy(self):
        """s4.synced.anywhere: one search for child- copies under the store folder; no db folder is named."""
        self.accepted_and_merged()
        text = land.close(self.port, "s1", folder=FOLDER)
        self.assertIn(f"search_files with the query: title contains 'child-' and '{FOLDER}' in ancestors", text)
        self.assertNotIn("db folder", text)
        self.assertNotIn("parentId", text)
        self.assertIn("is delivered", " ".join(self.drive_answer([title()])))

    def test_the_last_child_copy_closes_the_plan_and_makes_the_parents_copy(self):
        """s6.autoclose: a child copy seen before the child is merged closes nothing; the copy seen once every child
        is merged closes the plan with no call of the model, makes the parent's plan-close copy in the session's
        folder and gives its upload call and the archive call."""
        here = tree(self, {})
        self.assertEqual(len(self.drive_answer([title(seq=4)], cwd=str(here))), 1)  # seen; hello is not merged yet
        self.assertEqual(self.port.ticket("s1")["state"], "open")
        self.accepted_and_merged()
        notes = self.drive_answer([title(seconds=time.time() + 120, seq=5)], cwd=str(here))  # a newer minute
        self.assertTrue(notes[0].startswith("Verified in the store: hello's database"), notes)
        close = notes[-1]
        self.assertTrue(close.startswith("Autopilot: Plan "), close)
        self.assertIn("is delivered", close)
        self.assertIn("mcp__claude-code-remote__archive_session", close)
        self.assertIn("Your own ledger is saved too, as the plan-close copy.", close)
        code = re.search(r"^  title: harness-fill:([0-9a-f]{12})$", close, re.M).group(1)  # the upload's tag
        kept = fill.kept(self.port, code)["call"]
        self.assertTrue(kept["title"].startswith("parent-close-"), kept["title"])
        self.assertIn("sha256:", kept["base64Content"])
        self.assertTrue(list((here / ".harness-export").glob("*plan-close*.db.xz")))
        self.assertNotEqual(self.port.ticket("s1")["state"], "open")
        self.assertFalse(land.ready_to_close(self.port, "s1", FOLDER))  # closed: nothing to close again

    def test_a_child_that_can_never_upload_passes_only_with_the_users_allow(self):
        self.accepted_and_merged()
        draft = self.port.ticket("s1")["draft"]
        question = synced.waiver_question(draft, "hello")["question"]
        Act(self.port).run(Event("PostToolUse", "AskUserQuestion", {}, "s1", "/w"),
                           {"answers": {question: "Deny"}}, Verdict("allow"))
        self.assertIn("Not synced yet", land.close(self.port, "s1", folder=FOLDER))
        notes = Act(self.port).run(Event("PostToolUse", "AskUserQuestion", {}, "s1", "/w"),
                                   {"answers": {question: "Allow"}}, Verdict("allow"))
        self.assertIn("close without the database of hello", " ".join(notes))
        self.assertIn("is delivered", land.close(self.port, "s1", folder=FOLDER))

    def forget_folders(self):
        """A run whose child folder no Drive answer showed yet: the folders the setup kept are dropped."""
        self.port.write(lambda con, rec: con.execute("DELETE FROM pl_notes WHERE kind = ?", (store.FOLDER,)))

    def test_ac1_close_of_an_unasked_folder_gives_the_find_calls_before_the_search(self):
        """AC1: close of a run whose child folder was never asked gives the short calls that find that folder, before
        the search."""
        self.accepted_and_merged()
        self.forget_folders()
        path = layout.run_path(tickets.numbered(self.port.ticket("s1")) or {}, "hello")
        text = land.close(self.port, "s1", folder=FOLDER)
        self.assertIn(f"First find the store's folder {'/'.join(path)}", text)
        self.assertIn(f"Level 1 of {len(path)}, {path[0]}:", text)
        self.assertLess(text.index("First find the store's folder"), text.index("title contains 'child-'"))
        self.assertIn("Not synced yet: hello (no copy found)", text)
        self.assertNotIn("send_message", text)
        self.assertEqual(self.port.ticket("s1")["state"], "open")

    def test_ac2_after_drive_answers_the_folder_the_copy_search_closes_the_plan(self):
        """AC2: after Drive answers that folder, the same copy search verifies the child's copy and the plan closes,
        no waiver."""
        self.accepted_and_merged()
        self.forget_folders()
        path = layout.run_path(tickets.numbered(self.port.ticket("s1")) or {}, "hello")
        land.close(self.port, "s1", folder=FOLDER)  # the close asks the harness for the folder path
        parent, made = FOLDER, ""
        for i, name in enumerate(path):  # Drive answers each level the harness asked for, in order
            made = f"1Asked{i:06d}qq"
            notes = Act(self.port).run(Event("PostToolUse", "mcp__caaed075-x__search_files",
                                             {"query": f"title = '{name}' and parentId = '{parent}'"}, "s1", "/w",
                                             {"files": [{"id": made, "title": name, "mimeType": store.FOLDER_MIME,
                                                         "parentId": parent}]}), {}, Verdict("allow"))
            self.assertTrue(any(f"The store's {name} folder is Drive folder {made}" in n for n in notes), notes)
            parent = made
        self.assertEqual(synced.child_folders(self.port, self.port.ticket("s1")), {made: "hello"})
        notes = self.drive_answer([title()], parent=made)  # the same copy search: no waiver, no db folder
        self.assertTrue(notes[-1].startswith("Autopilot: Plan "), notes)
        self.assertIn("is delivered", notes[-1])
        self.assertNotIn("AskUserQuestion", " ".join(notes))

    def test_ac3_close_of_a_run_with_known_child_folders_answers_as_before(self):
        """AC3: close of a run whose child folders are known answers as before: no folder calls, the copy search."""
        self.accepted_and_merged()
        text = land.close(self.port, "s1", folder=FOLDER)
        self.assertNotIn("First find the store's folder", text)
        self.assertIn("Not synced yet: hello (no copy found)", text)
        self.assertIn(f"title contains 'child-' and '{FOLDER}' in ancestors", text)

    def test_remove_archives_a_ticked_child_only_once_it_is_in_the_store(self):
        self.hand_back()
        self.check()
        review.forget(self.port, "s1", "hello", "done")
        form = cleanup.checklist(self.port.ticket("s1"))[0]
        Act(self.port).run(Event("PostToolUse", "AskUserQuestion", {}, "s1", "/w"),
                           {"answers": {form["question"]: "hello"}}, Verdict("allow"))
        self.assertIn("not archived yet", cleanup.remove(self.port, "s1", FOLDER))
        self.drive_answer([title()])
        self.assertIn("archive_session", cleanup.remove(self.port, "s1", FOLDER))  # the tick waited


class LaneSyncedTest(unittest.TestCase):
    def test_s5_lanes_close_an_ended_lane_owes_no_copy_to_the_store(self):
        """s5.lanes.close (plan 195): a lane's rows are in the parent's ledger, so an ended lane is never missing from
        the store; an ended child session still is (its copy is read with the port, which a lane never reaches)."""
        ticket = {"plan": {"children": [{"name": "hello"}]}, "crew": {"hello": {"state": "accepted", "sid": "s1~hello"}}}
        self.assertEqual(synced.missing(None, ticket), [])


if __name__ == "__main__":
    unittest.main()
