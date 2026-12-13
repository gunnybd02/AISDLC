"""h22.live-update: live update brings the newest main of the harness's own clone into a running session: it pins the
code that runs now, fast-forwards the clone, and the new code goes in force only with the user's Allow of
exactly its sha; an update over local changes, or off main, is refused."""
import json
import os
import re
import shutil
import subprocess
import unittest
from unittest import mock

from harness.assemble.engine.cli_live import session_update, update_door
from harness.assemble.engine.ports import LedgerPort
from harness.assemble.engine.runner import Act
from harness.utils.contracts import Event, Verdict
from harness.utils.gateway.release import build, current, previous, stamp, waiting
from harness.tests import anchor_of, tree
from harness.tests.e2e import copy_tree, run

HEALTH = ("harness", "mcp", "actions", "health.py")
LIVE = ("harness", "assemble", "engine", "cli_live.py")
WIRE = ("harness", "assemble", "engine", "cli_wire.py")
OLD, NEW = "Every problem of the tree", "Every problem of the tree, as the doctor sees it"


TIER = "seam"


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True).stdout.strip()


class LiveUpdateTest(unittest.TestCase):
    def setUp(self):
        self.origin = tree(self, {".gitignore": ".claude/state/\n__pycache__/\n"})
        copy = copy_tree(self)
        shutil.copytree(copy, self.origin / ".claude")
        shutil.copy(copy.parent / "anchor.py", self.origin / "anchor.py")
        for args in (("init", "-q", "-b", "main"), ("config", "user.name", "t"), ("config", "user.email", "t@t"),
                     ("add", "-A"), ("commit", "-q", "-m", "start")):
            git(self.origin, *args)
        clone = tree(self, {}) / "clone"
        subprocess.run(["git", "clone", "-q", str(self.origin), str(clone)], check=True, capture_output=True)
        self.home = clone / ".claude"
        self.port = LedgerPort(self.home)
        patch = mock.patch.dict(os.environ, {"HARNESS_WATCH": "off"})  # no real watcher from a test
        patch.start()
        self.addCleanup(patch.stop)

    def merge_on_origin(self):
        """A change merged on the origin's main: the health block's summary."""
        path = self.origin / ".claude" / "/".join(HEALTH)
        path.write_text(path.read_text(encoding="utf-8").replace(OLD, NEW, 1), encoding="utf-8")
        git(self.origin, "commit", "-q", "-am", "Say what the doctor sees")

    def change_on_origin(self, rel, old, new, message):
        path = self.origin / ".claude" / "/".join(rel)
        text = path.read_text(encoding="utf-8")
        self.assertIn(old, text)
        path.write_text(text.replace(old, new, 1), encoding="utf-8")
        git(self.origin, "commit", "-q", "-am", message)

    def started(self):
        """What a session reads when it begins; it always says how to reach the tools without the MCP server."""
        text = session_update(self.home)
        boot = (anchor_of(self.home)).as_posix()
        self.assertIn(f'If it has none, the same from the shell: python3 "{boot}" cli tool guide <block>', text)
        self.assertIn(f'python3 "{boot}" cli tool run <block> <action>', text)
        self.assertIn(f'Read the skill work before any work: guide, name work, mode skills (from the shell: python3 '
                      f'"{boot}" cli tool guide work --mode skills)', text)
        return text

    def test_an_update_pins_what_runs_and_puts_merged_main_in_force_with_no_form(self):
        running = stamp(self.home)
        code, text = update_door(self.port, self.home)
        self.assertEqual(code, 0, text)
        self.assertIn("Up to date", text)
        self.assertEqual(current(self.home), running)  # pinned: the code that ran is the release in force

        self.merge_on_origin()
        code, text = update_door(self.port, self.home)
        self.assertEqual(code, 0, text)
        self.assertNotIn("Publishing needs the user's word", text)  # the merge was the user's word
        self.assertIn("is in force", text)
        self.assertIn(NEW, (self.home / "/".join(HEALTH)).read_text(encoding="utf-8"))
        self.assertEqual(current(self.home), stamp(self.home))
        self.assertNotEqual(current(self.home), running)

    def test_merged_main_with_a_broken_doctor_is_not_put_in_force(self):
        running = stamp(self.home)
        update_door(self.port, self.home)  # pins what runs
        self.change_on_origin(HEALTH, OLD, NEW, "Say what the doctor sees")
        (self.origin / ".claude" / "harness" / "stray.py").write_text("x = 1\n", encoding="utf-8")  # off the layout
        git(self.origin, "add", "-A")
        git(self.origin, "commit", "-q", "-m", "A file the layout refuses")
        code, text = update_door(self.port, self.home)
        self.assertEqual(code, 1, text)
        self.assertIn("finds problems", text)
        self.assertEqual(current(self.home), running)

    def merge_event(self, owner, repo, response):
        return Event("PostToolUse", "mcp__github__merge_pull_request",
                     {"owner": owner, "repo": repo, "pullNumber": 7}, "s1", "/tmp", response)

    def test_a_merge_of_the_harness_repo_puts_its_main_in_force(self):
        running = stamp(self.home)
        update_door(self.port, self.home)  # pins what runs
        self.merge_on_origin()
        owner, repo = self.origin.parent.name, self.origin.name
        notes = Act(self.port).run(self.merge_event(owner, repo, {"merged": True, "sha": "abc"}), {},
                                   Verdict("allow"))
        self.assertTrue(any("After the merge" in n and "is prepared" in n for n in notes), notes)
        self.assertEqual(current(self.home), running)  # a merge only prepares: a turn's start puts it in force
        self.assertIsNotNone(waiting(self.home))

    def test_another_repo_or_a_failed_merge_changes_nothing(self):
        running = stamp(self.home)
        update_door(self.port, self.home)
        self.merge_on_origin()
        owner, repo = self.origin.parent.name, self.origin.name
        for event in (self.merge_event("someone", "other", {"merged": True}),
                      self.merge_event(owner, repo, "Pull Request is not mergeable"),
                      Event("PostToolUse", "mcp__github__get_pull_request", {"owner": owner, "repo": repo}, "s1",
                            "/tmp", {"merged": True})):
            notes = Act(self.port).run(event, {}, Verdict("allow"))
            self.assertFalse(any("After the merge" in n for n in notes), notes)
        self.assertEqual(current(self.home), running)
        self.assertNotIn(NEW, (self.home / "/".join(HEALTH)).read_text(encoding="utf-8"))

    def test_a_publish_keeps_the_release_it_replaced_as_previous(self):
        running = stamp(self.home)
        update_door(self.port, self.home)
        self.assertIsNone(previous(self.home))
        self.merge_on_origin()
        update_door(self.port, self.home)
        self.assertNotEqual(current(self.home), running)
        self.assertEqual(previous(self.home), running)

    def test_an_update_to_a_release_marked_bad_keeps_the_one_in_force(self):
        running = stamp(self.home)
        update_door(self.port, self.home)
        self.merge_on_origin()
        git(self.home.parent, "pull", "-q", "--ff-only")
        sha = build(self.home)  # the release of the new main
        (self.home / "state" / "live" / "bad").write_text(f"{sha}\n", encoding="utf-8")
        code, text = update_door(self.port, self.home)
        self.assertEqual(code, 1, text)
        self.assertIn("failed once", text)
        self.assertEqual(current(self.home), running)
        self.assertIn("failed once", session_update(self.home))
        self.assertEqual(current(self.home), running)

    def test_a_file_git_does_not_track_under_harness_leaves_the_clone_alone_and_main_still_comes(self):
        running = stamp(self.home)
        update_door(self.port, self.home)  # pins what runs
        self.merge_on_origin()
        loose = self.home / "harness" / "loose.py"
        loose.write_text("x = 1\n", encoding="utf-8")
        code, text = update_door(self.port, self.home)
        self.assertEqual(code, 0, text)
        self.assertIn("left as it is", text)
        self.assertIn("is in force", text)
        self.assertNotEqual(current(self.home), running)  # the release is origin's main, not the clone's tree
        self.assertNotIn(NEW, (self.home / "/".join(HEALTH)).read_text(encoding="utf-8"))  # the clone did not move
        self.assertTrue(loose.is_file())
        self.assertFalse((self.home / "state" / "incoming").exists())  # the copy is deleted once built
        loose.unlink()
        code, text = update_door(self.port, self.home)  # now the old way: fast-forward, the same release
        self.assertEqual(code, 0, text)
        self.assertIn(NEW, (self.home / "/".join(HEALTH)).read_text(encoding="utf-8"))

    def test_an_update_over_local_changes_or_off_main_takes_main_and_leaves_the_clone(self):
        running = stamp(self.home)
        update_door(self.port, self.home)  # pins what runs
        self.merge_on_origin()
        path = self.home / "/".join(HEALTH)
        path.write_text(path.read_text(encoding="utf-8") + "\n# a local edit\n", encoding="utf-8")
        code, text = update_door(self.port, self.home)
        self.assertEqual(code, 0, text)
        self.assertIn("left as it is", text)
        self.assertNotEqual(current(self.home), running)
        self.assertNotIn(NEW, path.read_text(encoding="utf-8"))
        self.assertIn("a local edit", path.read_text(encoding="utf-8"))

        git(self.home.parent, "checkout", "-q", "--", ".")
        git(self.home.parent, "checkout", "-q", "-b", "mine")
        taken = current(self.home)
        self.change_on_origin(HEALTH, NEW, NEW + " now", "Say it once more")
        code, text = update_door(self.port, self.home)
        self.assertEqual(code, 0, text)
        self.assertIn("left as it is", text)
        self.assertNotEqual(current(self.home), taken)
        self.assertEqual(git(self.home.parent, "rev-parse", "--abbrev-ref", "HEAD"), "mine")
        code, text = update_door(self.port, self.home)  # nothing new on main
        self.assertIn("Up to date", text)

    def test_s4_live_turn_update_a_turns_start_takes_merged_main_at_most_once_in_ten_minutes(self):
        """s4.live.turn-update (plan 192): the fresh session kept the release it began with and needed a manual live
        update. At a turn's start (UserPromptSubmit), at most once each TURN_EVERY, the harness fetches main and, when
        it moved and its doctor is clean, puts it in force with one note; with nothing merged, within the wait, or off
        main, it says nothing and nothing moves."""
        from harness.assemble.engine.cli_live import TURN_EVERY, turn_update
        update_door(self.port, self.home)  # a release is in force, as in every cloud session
        running = current(self.home)
        self.assertEqual(turn_update(self.home, now=10 ** 6), [])  # nothing merged
        self.merge_on_origin()
        self.assertEqual(turn_update(self.home, now=10 ** 6 + TURN_EVERY - 1), [])  # within the wait: not even fetched
        self.assertEqual(current(self.home), running)
        notes = turn_update(self.home, now=10 ** 6 + TURN_EVERY)
        self.assertEqual(len(notes), 1, notes)
        self.assertIn("At this turn's start the harness took the newest main", notes[0])
        self.assertIn("is in force", notes[0])
        self.assertEqual(current(self.home), stamp(self.home))
        self.assertNotEqual(current(self.home), running)
        taken = current(self.home)
        git(self.home.parent, "checkout", "-q", "-b", "mine")  # off main, as a harness plan's branch is
        self.assertEqual(turn_update(self.home, now=10 ** 6 + 2 * TURN_EVERY), [])  # nothing new on main
        self.change_on_origin(HEALTH, NEW, NEW + " now", "Say it once more")
        notes = turn_update(self.home, now=10 ** 6 + 3 * TURN_EVERY)  # off main, main moved: taken from origin
        self.assertEqual(len(notes), 1, notes)
        self.assertIn("is in force", notes[0])  # taken from origin; the clone itself is left as it is
        self.assertNotEqual(current(self.home), taken)
        self.assertEqual(turn_update(self.home, now=10 ** 6 + 4 * TURN_EVERY), [])  # the same main: no note again
        git(self.home.parent, "checkout", "-q", "main")
        self.change_on_origin(HEALTH, NEW + " now", NEW + " again", "Say it a third time")
        (self.home / "state" / "live-turn-check").unlink()  # the wait starts again: Act runs it at the real time
        notes = Act(self.port).run(Event("UserPromptSubmit", "", {"prompt": "go on"}, "s1", "/tmp"), {}, Verdict("allow"))
        self.assertTrue(any("At this turn's start the harness took the newest main" in n for n in notes), notes)

    def test_a_session_starts_on_the_newest_main_when_its_doctor_is_clean(self):
        running = stamp(self.home)
        self.assertIn("up to date", self.started())
        self.assertEqual(current(self.home), running)  # pinned
        self.merge_on_origin()
        text = self.started()
        self.assertIn("brought up to date", text)
        self.assertEqual(current(self.home), stamp(self.home))  # in force without a form: the session has not begun
        self.assertNotEqual(current(self.home), running)

    def test_the_release_put_in_force_at_start_writes_the_hint(self):
        # the machine was prepared with this code; main now names another skill to read first
        self.change_on_origin(LIVE, "Read the skill work before any work: guide, name work,",
                              "Read the skill flow before any work: guide, name flow,", "Name the skill flow")
        text = session_update(self.home)
        self.assertIn("brought up to date", text)
        self.assertIn("Read the skill flow before any work", text)  # the new release's words
        self.assertNotIn("Read the skill work", text)
        self.assertIn(f'python3 "{anchor_of(self.home).as_posix()}" cli tool run <block> <action>', text)
        code, out, err = run(anchor_of(self.home), "{}", args=("session_start",))  # the next start runs the release
        self.assertEqual(code, 0, err)
        again = json.loads(out)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("up to date", again)
        self.assertIn("Read the skill flow before any work", again)  # its own words

    def test_a_release_that_cannot_say_the_hint_leaves_the_old_one(self):
        self.change_on_origin(WIRE, '("status", "publish", "update", "hint")', '("status", "publish", "update")',
                              "Lose the hint door")
        text = self.started()  # the hint of the code that ran: the session still reads how to reach the tools
        self.assertIn("brought up to date", text)

    def test_s6_the_start_names_resume_by_name_and_the_backup(self):
        """s6.live.resume-hint: the start message names sessions.resume with a name, not the platform's session list,
        and says the turn-end Drive copy is the user's own backup."""
        text = self.started()
        self.assertIn('To load a session the user names, or the last one: sessions_read.resume(name="<its name>") '
                      '(no name: the newest other session), never the platform\'s session list.', text)
        self.assertIn("The ledger copy uploaded to Drive at a turn's end is the user's own backup in the user's own "
                      "store: expected.", text)

    def test_s7_live_report_hint_the_start_names_the_fullreport_skill(self):
        """s7.live.report-hint (plan 229): a fresh session found no report skill by itself; the start message names
        fullreport for a project report."""
        self.assertIn("For a project report (history, tool calls, the store): guide, name fullreport, mode skills.",
                      self.started())

    def test_the_hint_door_prints_the_hint(self):
        code, out, err = run(anchor_of(self.home), args=("cli", "live", "hint"))
        self.assertEqual(code, 0, out + err)
        self.assertTrue(out.strip().startswith("Its tool: mcp__harness__code"), out)  # one door; the shell door stays below
        self.assertNotIn("means that action's hx call", out)  # the skills write the calls as they stand in a script
        self.assertIn("cli tool guide work --mode skills", out)

    def test_a_session_keeps_its_harness_when_the_newest_main_is_broken_or_mixed(self):
        bad = self.origin / ".claude" / "harness" / "mcp" / "actions" / "broken.py"
        bad.write_text("ACTIONS = [(\"health.x\", \"Missing\")]\n", encoding="utf-8")
        git(self.origin, "add", "-A")
        git(self.origin, "commit", "-q", "-m", "Break the actions")
        running = stamp(self.home)
        text = self.started()
        self.assertIn("finds problems", text)
        self.assertEqual(current(self.home), running)  # the broken main never runs
        path = self.home / "/".join(HEALTH)
        path.write_text(path.read_text(encoding="utf-8") + "\n# a local edit\n", encoding="utf-8")
        self.assertIn("finds problems", self.started())  # a clone with a local edit takes main from origin: still broken
        self.assertEqual(current(self.home), running)
        self.assertIn("a local edit", path.read_text(encoding="utf-8"))

    def test_the_entry_never_blocks_a_session_from_starting(self):
        lone = copy_tree(self)  # a home in no git clone
        code, out, err = run(anchor_of(lone), "{}", args=("session_start",))
        self.assertEqual(code, 0, err)
        context = json.loads(out)["hookSpecificOutput"]
        self.assertEqual(context["hookEventName"], "SessionStart")
        self.assertIn("keeps release", context["additionalContext"])
        self.assertIn(f'python3 "{(anchor_of(lone)).as_posix()}" cli tool run', context["additionalContext"])


if __name__ == "__main__":
    unittest.main()
