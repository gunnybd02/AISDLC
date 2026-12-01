"""Names (plan 214, utils/sessions/names.py): a session's platform id from the environment, its app title from a
get_session answer about itself only, and the name its sessions-index row takes."""
import json
import os
import unittest
from unittest import mock

from harness.assemble.engine.ports import LedgerPort
from harness.tests.e2e import copy_tree
from harness.utils.contracts import Event
from harness.utils.sessions import names, registry

ME, OTHER = "session_01EXL6xW2pvoe3ouq71pxrEU", "session_01OTHEROTHEROTHER"


def got(sid, title, asked=None):
    """A get_session answer as the platform gives it, wrapped in ccr."""
    return Event("PostToolUse", "mcp__claude-code-remote__get_session", {"session_id": asked} if asked else {}, "s1",
                 "/w", json.dumps({"ccr": {"id": sid, "title": title, "session_status": "SESSION_STATUS_IDLE"}}))


class NamesTest(unittest.TestCase):
    def setUp(self):
        self.port = LedgerPort(copy_tree(self))
        env = mock.patch.dict(os.environ, {names.ENV: "cse_01EXL6xW2pvoe3ouq71pxrEU"})
        env.start()
        self.addCleanup(env.stop)

    def test_s2_the_platform_id_comes_from_the_environment_else_the_session_id(self):
        """s2.names.own-id-title: cse_<id> is read as session_<id>; with no variable, the Claude Code session id."""
        self.assertEqual(names.own_id("s1"), ME)
        self.assertEqual(names.folder("s1"), ME)
        with mock.patch.dict(os.environ, {names.ENV: ""}):
            self.assertEqual(names.own_id("330e9430-888c"), "330e9430-888c")
            self.assertEqual(names.folder("a/b c"), "a-b-c")
            self.assertEqual(names.folder(""), "nosession")

    def test_s2_the_title_is_kept_from_a_get_session_about_this_session_only(self):
        """s2.names.own-id-title: the title from a get_session answer about this session only; the name falls back to
        the id; a changed title is kept again, the same one once."""
        self.assertEqual(names.name(self.port, "s1"), ME)  # no title yet: the id
        registry.keep(self.port, got(OTHER, "Someone else's work", OTHER))
        self.assertEqual(names.name(self.port, "s1"), ME)  # another session's words are never kept
        registry.keep(self.port, got(ME, "AHN"))
        registry.keep(self.port, got(ME, "AHN"))
        self.assertEqual(names.name(self.port, "s1"), "AHN")
        registry.keep(self.port, got(ME, 'AHN, "resume", day 2'))
        self.assertEqual(names.name(self.port, "s1"), "AHN resume day 2")  # one CSV cell: no comma or quote
        rows = self.port.rows("SELECT text FROM pl_notes WHERE kind = ? ORDER BY at", (names.TITLE,))
        self.assertEqual([r["text"] for r in rows], ["AHN", "AHN resume day 2"])
        self.assertFalse(names.keep_title(self.port, Event("PostToolUse", "Bash", {}, "s1", "/w", "AHN")))


if __name__ == "__main__":
    unittest.main()
