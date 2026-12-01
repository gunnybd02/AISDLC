"""Replies (plan 212, utils/ledger/replies.py): the final reply of each turn is read from the transcript at the turn's
end and kept in pl_replies, before the turn-end copy is made, so the copy holds it."""
import json
import lzma
import os
import re
import sqlite3
import unittest
from pathlib import Path
from unittest import mock

from harness.assemble.engine.build import build_runner
from harness.assemble.engine.ports import LedgerPort
from harness.hooks.io import HookIO
from harness.utils.forge import fill
from harness.utils.ledger import activity, copies, replies, store
from harness.tests import tree
from harness.tests.e2e import copy_tree, git_repo


def prompt(text, mark=None, **more):
    """A prompt line; mark is its turn's prompt id (Claude Code 2.1.333 marks a turn's start line with it)."""
    line = {"type": "user", "message": {"role": "user", "content": text}, **more}
    return {**line, "turnPromptId": mark, "promptId": mark} if mark else line


def said(mid, kind, text="", stop="end_turn", side=False):
    """One block of a reply: Claude Code writes one line per content block, each with the message's id."""
    block = {"type": kind, **({"text": text} if kind == "text" else {}), **({"thinking": "..."} if kind == "thinking" else {}),
             **({"name": "Bash", "input": {}} if kind == "tool_use" else {})}
    return {"type": "assistant", "isSidechain": side, "message": {"id": mid, "stop_reason": stop, "content": [block]}}


def result():
    return {"type": "user", "message": {"role": "user", "content": [{"type": "tool_result", "content": "ok"}]}}


def turn(marked=True):
    """An older turn, then the newest: a working note before a tool call, a side thread, the answer that ended the
    turn (a thinking line and a text line), the hold of its end, an upload, and the line that ended it again."""
    return [prompt("old ask", "p1" if marked else None), said("m0", "text", "old answer"),
            prompt("new ask", "p2" if marked else None),
            said("m1", "text", "Let me look.", "tool_use"), said("m1", "tool_use", stop="tool_use"), result(),
            said("s1", "text", "side answer", side=True),
            said("m2", "thinking"), said("m2", "text", "The answer: 42."),
            {"type": "attachment", "attachment": {"type": "hook_blocking_error", "hookName": "Stop"}},
            said("m3", "tool_use", stop="tool_use"), result(),
            said("m4", "text", "Uploaded.")]


def write(path, lines):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(line) + "\n" for line in lines), encoding="utf-8")


class FinalTextTest(unittest.TestCase):
    def test_s1_the_final_reply_is_the_texts_that_ended_the_turn(self):
        """s1.replies.final-text: the final reply of a turn is the end_turn texts after the turn's start line; tool-use
        texts, side-thread lines and older turns are left out."""
        self.assertEqual(replies.final_text(turn()), "The answer: 42.\n\nUploaded.")

    def test_s1_a_transcript_with_no_turn_marks_starts_the_turn_at_its_newest_prompt(self):
        """s1.replies.final-text: with no turnPromptId, a user line that is no tool result and not meta starts it."""
        lines = turn(marked=False) + [prompt("a note", isMeta=True)]
        self.assertEqual(replies.final_text(lines), "The answer: 42.\n\nUploaded.")
        self.assertEqual(replies.final_text([said("m9", "text", "no prompt yet")]), "")

    def test_s1_a_compaction_inside_the_turn_keeps_the_texts_before_it(self):
        """s1.replies.final-text: the summary of a compaction carries the turn's mark; the turn starts at its first."""
        lines = turn() + [prompt("summary", "p2", isCompactSummary=True), said("m5", "text", "Done.")]
        self.assertEqual(replies.final_text(lines), "The answer: 42.\n\nUploaded.\n\nDone.")

    def test_s1_only_the_end_of_a_long_transcript_is_read_unless_the_turn_starts_before_it(self):
        """s1.replies.final-text: the end of the file first; the whole file when the turn's start is not in it."""
        path = tree(self, {}) / "t.jsonl"
        write(path, turn())
        lines, whole = replies.lines_of(path, 200)
        self.assertFalse(whole)
        self.assertNotIn("new ask", json.dumps(lines))
        con = sqlite3.connect(":memory:")
        con.execute("CREATE TABLE pl_turns (sid TEXT, n INTEGER)")
        con.execute("CREATE TABLE pl_replies (uid TEXT PRIMARY KEY, sid, n, text, chars, cut, at)")
        con.execute("INSERT INTO pl_turns VALUES ('s1', 7)")
        with mock.patch.object(replies, "TAIL", 200):
            self.assertEqual(replies.read(con, "s1", path), 1)
        self.assertEqual(con.execute("SELECT n, text FROM pl_replies").fetchall(), [(7, "The answer: 42.\n\nUploaded.")])


class KeptTest(unittest.TestCase):
    def setUp(self):
        self.root = tree(self, {})
        self.port = LedgerPort(self.root)
        self.port.touch_session("s1")
        self.into = self.root / "work"
        self.into.mkdir()
        self.config = self.root / "claude"
        write(self.config / "projects" / "p" / "s1.jsonl", turn())
        env = mock.patch.dict(os.environ, {store.ENV: "folder-id-123", "CLAUDE_CONFIG_DIR": str(self.config)})
        env.start()
        self.addCleanup(env.stop)
        self.port.write(lambda con, rec: activity.turn_open(con, "s1", 7))

    def rows(self):
        return [tuple(r) for r in self.port.read(lambda con: con.execute("SELECT n, text FROM pl_replies").fetchall())]

    def test_s1_the_turn_end_copy_holds_the_reply_of_its_own_turn(self):
        """s1.replies.kept-before-copy: the turn-end copy holds the reply of its own turn, and keeping it twice adds no
        row."""
        text = copies.turn_end(self.port, "s1", str(self.into))
        tag = re.search(r"^  title: harness-fill:([0-9a-f]{12})$", text, re.M).group(1)
        path = Path(fill.kept(self.port, tag)["call"]["base64Content"].split(":", 2)[2])
        plain = self.root / "plain.db"
        plain.write_bytes(lzma.decompress(path.read_bytes()))
        con = sqlite3.connect(plain)
        self.addCleanup(con.close)
        self.assertEqual(con.execute("SELECT n, text FROM pl_replies").fetchall(), [(1, "The answer: 42.\n\nUploaded.")])
        self.assertEqual(self.port.write(lambda con, rec: replies.read_session(con, "s1")), 0)
        self.assertEqual(self.rows(), [(1, "The answer: 42.\n\nUploaded.")])

    def test_s1_a_longer_reply_of_the_same_turn_is_a_new_row_and_the_newest_is_its_reply(self):
        """s1.replies.kept-before-copy: a turn held at its end ends again; its newer reply is a new row, read first."""
        self.port.write(lambda con, rec: replies.keep(con, "s1", 1, "The answer: 42."))
        self.port.write(lambda con, rec: replies.read_session(con, "s1"))
        self.assertEqual(len(self.rows()), 2)
        newest = self.port.read(lambda con: replies.newest(con, "s1", 1))
        self.assertEqual(newest["text"], "The answer: 42.\n\nUploaded.")
        self.assertIsNone(self.port.read(lambda con: replies.newest(con, "s1", 2)))
        self.assertEqual(self.port.write(lambda con, rec: replies.keep(con, "s1", 1, "  ")), 0)  # no text, no row

    def test_s2_with_two_transcripts_of_one_id_only_the_newest_gives_the_reply(self):
        """s2.replies.newest-transcript (plan 213): with two transcripts of one session id, only the newest gives the
        turn's reply."""
        old = self.config / "projects" / "-home-user-AISDLC" / "s1.jsonl"  # sorts after "p", as in the live case
        write(old, [prompt("old ask", "p0"), said("m9", "text", "Aegis is empty.")])
        os.utime(old, (1, 1))  # written long ago
        self.port.write(lambda con, rec: replies.read_session(con, "s1"))
        self.assertEqual(self.rows(), [(1, "The answer: 42.\n\nUploaded.")])
        os.utime(old, None)  # now the newest: it alone is read
        self.port.write(lambda con, rec: replies.read_session(con, "s1"))
        self.assertEqual(self.rows()[-1], (1, "Aegis is empty."))
        self.assertEqual(self.port.write(lambda con, rec: replies.read_session(con, "s404")), 0)  # none: nothing


class StopTest(unittest.TestCase):
    def test_s1_the_end_of_a_turn_keeps_its_reply(self):
        """s1.replies.kept-before-copy: the Stop hook keeps the turn's reply from the transcript it is given."""
        claude_dir, repo = copy_tree(self), git_repo(self, {"a.py": "X = 1\n"})
        port = LedgerPort(claude_dir)
        path = tree(self, {}) / "projects" / "p" / "s1.jsonl"
        write(path, turn())
        port.touch_session("s1")
        port.write(lambda con, rec: activity.turn_open(con, "s1", 7))
        event = HookIO.read(json.dumps({"hook_event_name": "Stop", "session_id": "s1", "cwd": str(repo),
                                        "transcript_path": str(path)}))
        with mock.patch.dict(os.environ, {store.ENV: ""}):
            build_runner(claude_dir).run(event)
        self.assertEqual([(r["n"], r["text"]) for r in port.rows("SELECT n, text FROM pl_replies")],
                         [(1, "The answer: 42.\n\nUploaded.")])


if __name__ == "__main__":
    unittest.main()
