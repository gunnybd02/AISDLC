"""turn_release: a prepared release goes in force only at a turn's start, by the age of the session's prompt cache and how
its tool list changed: same: in; grew while warm: in, one note, not announced; breaking while warm: waits; cold, a new
session or a compaction: everything in and the owed change announced."""
import unittest
from pathlib import Path
from unittest import mock

from harness.assemble.engine import turn_release
from harness.assemble.engine.live_mcp import ANNOUNCE, OWED
from harness.tests import tree
from harness.utils.gateway.release import build, current, publish, read_live, wait_for, waiting

CODE = {"harness/__init__.py": "", "harness/a.py": "A = 1\n", ".claude/project.json": "{}\n"}


def tool(name, props=("code",), description="does it"):
    return {"name": name, "description": description,
            "inputSchema": {"type": "object", "properties": {p: {"type": "string"} for p in props}, "required": []}}


BASE = [tool("code"), tool("find")]
GREW = [tool("code", ("code", "groups")), tool("find"), tool("guide")]
BROKE = [tool("code")]


class SettleTest(unittest.TestCase):
    def setUp(self):
        self.home = tree(self, CODE) / ".claude"
        self.first = build(self.home)
        publish(self.home, self.first)
        (self.home.parent / "harness" / "a.py").write_text("A = 2\n", encoding="utf-8")
        self.second = build(self.home)
        wait_for(self.home, self.second)
        self.listings = {self.first: BASE, self.second: BASE}
        patches = (mock.patch.object(turn_release, "release_listing",
                                     side_effect=lambda home, code: self.listings.get(Path(code).name)),
                   mock.patch.object(turn_release.watch, "ensure"))
        self.ensure = patches[1].start()
        patches[0].start()
        for p in patches:
            self.addCleanup(p.stop)

    def settle(self, warm, port=object()):
        with mock.patch.object(turn_release, "is_warm", return_value=warm):
            return turn_release.settle(self.home, port, "s1", 10 ** 9)

    def test_turn_release_the_same_tool_list_goes_in_warm_or_cold_with_no_announce(self):
        """s3.same: only behaviour changed: in force at this turn, nothing owed, nothing announced."""
        notes = self.settle(warm=True)
        self.assertEqual(current(self.home), self.second)
        self.assertEqual(len(notes), 1)
        self.assertIn("took the newest main", notes[0])
        self.assertEqual((read_live(self.home, OWED), read_live(self.home, ANNOUNCE)), ("", ""))
        self.assertIsNone(waiting(self.home))

    def test_turn_release_a_grown_list_goes_in_warm_with_one_note_and_no_announce(self):
        """s3.added: warm: in force, the owed change names the release the client holds, the note tells what is new."""
        self.listings[self.second] = GREW
        notes = self.settle(warm=True)
        self.assertEqual(current(self.home), self.second)
        self.assertEqual(read_live(self.home, OWED), self.first)
        self.assertEqual(read_live(self.home, ANNOUNCE), "")
        self.assertEqual(len(notes), 2, notes)
        self.assertIn("- guide is new", notes[1])
        self.assertIn("- code changed", notes[1])

    def test_turn_release_a_grown_list_goes_in_cold_and_is_announced(self):
        """s3.added: cold: in force and announced at once, nothing owed, no note (the cache is gone anyway)."""
        self.listings[self.second] = GREW
        notes = self.settle(warm=False)
        self.assertEqual(current(self.home), self.second)
        self.assertNotEqual(read_live(self.home, ANNOUNCE), "")
        self.assertEqual((read_live(self.home, OWED), len(notes)), ("", 1))

    def test_turn_release_a_breaking_list_waits_while_warm_and_goes_in_cold(self):
        """s3.breaking: warm: not in force and still next; cold: in force and announced."""
        self.listings[self.second] = BROKE
        self.assertEqual(self.settle(warm=True), [])
        self.assertEqual((current(self.home), waiting(self.home)), (self.first, self.second))
        self.settle(warm=False)
        self.assertEqual(current(self.home), self.second)
        self.assertNotEqual(read_live(self.home, ANNOUNCE), "")
        self.assertIsNone(waiting(self.home))

    def test_turn_release_a_list_that_cannot_be_read_is_treated_as_breaking(self):
        """s3.breaking: no answer from a release's server: it waits for a cold turn."""
        self.listings[self.second] = None
        self.assertEqual(self.settle(warm=True), [])
        self.assertEqual(current(self.home), self.first)

    def test_turn_release_with_no_ledger_port_the_cache_counts_as_cold(self):
        """s3.breaking: a caller that cannot say the cache age (no port) gets the cold rule."""
        self.listings[self.second] = BROKE
        self.settle(warm=True, port=None)
        self.assertEqual(current(self.home), self.second)

    def test_turn_release_an_owed_change_is_announced_at_the_first_cold_turn(self):
        """s3.added: after a warm turn took a grown list, the next cold turn announces it and clears the debt; the next
        warm turn does not."""
        self.listings[self.second] = GREW
        self.settle(warm=True)
        self.assertEqual(self.settle(warm=True), [])
        self.assertEqual(read_live(self.home, ANNOUNCE), "")
        self.assertEqual(self.settle(warm=False), [])
        self.assertNotEqual(read_live(self.home, ANNOUNCE), "")
        self.assertEqual(read_live(self.home, OWED), "")

    def test_turn_release_the_list_is_judged_against_what_the_client_holds(self):
        """s3.breaking: with a change owed, the next release is compared with the release the client still holds."""
        self.listings[self.second] = GREW
        self.settle(warm=True)  # first -> second, owed first
        (self.home.parent / "harness" / "a.py").write_text("A = 3\n", encoding="utf-8")
        third = build(self.home)
        self.listings[third] = BROKE  # compared with BASE (what the client holds), it lost a tool
        wait_for(self.home, third)
        self.assertEqual(self.settle(warm=True), [])
        self.assertEqual((current(self.home), waiting(self.home)), (self.second, third))

    def test_turn_release_a_new_session_or_a_compaction_settles_the_owed_change(self):
        """s3.announce: a compaction or a clear announces what is owed; a start or a resume drops it."""
        for source, announced in (("compact", True), ("clear", True), ("startup", False), ("resume", False)):
            with self.subTest(source=source):
                from harness.utils.gateway.release import drop_live, write_live
                drop_live(self.home, ANNOUNCE)
                write_live(self.home, OWED, self.first)
                turn_release.began(self.home, source)
                self.assertEqual(read_live(self.home, OWED), "")
                self.assertEqual(read_live(self.home, ANNOUNCE) != "", announced)

    def test_turn_release_the_watcher_is_kept_running_only_for_a_real_turn(self):
        """s3.same: with a ledger port the watcher is started (once per call); with none, never."""
        self.settle(warm=True, port=None)
        self.ensure.assert_not_called()
        self.settle(warm=True)
        self.ensure.assert_called_once()


if __name__ == "__main__":
    unittest.main()
