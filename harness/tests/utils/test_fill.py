"""Fill (utils/forge/fill.py): a call the harness keeps whole, and the one tag the model sends for it; one tool, one
session, one use."""
import unittest
from unittest import mock

from harness.assemble.engine.ports import LedgerPort
from harness.utils.forge import fill
from harness.utils.ledger import store
from harness.tests.e2e import copy_tree

CALL = {"title": "Orchestra p7: api", "prompt": "the whole brief " * 400, "model": "claude-haiku-5-5",
        "tags": ["orchestra", "orchestra:p7"], "source_url": "https://github.com/o/r"}
TOOL = "mcp__claude-code-remote__create_session"


class FillTest(unittest.TestCase):
    def setUp(self):
        self.port = LedgerPort(copy_tree(self))

    def test_a_kept_call_is_found_by_its_tag_once(self):
        """s1.fill.keep: the tag stands for the whole call, for its tool (whatever the server is named) and session;
        once used it is not filled again."""
        tag = fill.keep(self.port, "s1", "create_session", CALL)
        self.assertRegex(tag, fill.TAG)
        short = {"title": "Orchestra p7: api", "prompt": tag}
        code = fill.TAG.match(tag)["code"]
        self.assertEqual(fill.resolve(self.port, "s1", TOOL, short), (code, CALL))
        self.assertEqual(fill.resolve(self.port, "s1", "mcp__caaed075-x__create_session", short), (code, CALL))
        self.assertEqual(fill.problem(self.port, "s1", TOOL, short), "")
        fill.used(self.port, code)
        self.assertIsNone(fill.resolve(self.port, "s1", TOOL, short))
        self.assertIn("was used already", fill.problem(self.port, "s1", TOOL, short))

    def test_an_answer_names_the_kept_call_by_its_tag(self):
        """s4.fill.call-in: the reader of an answer finds the whole kept call behind its tag."""
        tag = fill.keep(self.port, "s1", "create_session", CALL)
        self.assertEqual(fill.call_in(self.port, f'send it: {{"prompt": "{tag}"}}'), CALL)
        self.assertIsNone(fill.call_in(self.port, "no tag here"))
        self.assertIsNone(fill.call_in(self.port, "harness-fill:0123456789ab"))

    def test_a_tag_that_may_not_be_filled_says_why(self):
        """s1.fill.problem: no tag is no problem; an unknown tag, two tags, another tool or another session are."""
        tag = fill.keep(self.port, "s1", "create_session", CALL)
        self.assertEqual(fill.problem(self.port, "s1", TOOL, {"prompt": "a brief"}), "")
        self.assertIsNone(fill.resolve(self.port, "s1", TOOL, {"prompt": "a brief"}))
        for given, tool, sid, why in (
                ({"prompt": "harness-fill:0123456789ab"}, TOOL, "s1", "is no call the harness kept"),
                ({"prompt": tag, "title": tag}, TOOL, "s1", "more than one fill tag"),
                ({"title": tag}, "mcp__Google_Drive__create_file", "s1", "is kept for create_session, not create_file"),
                ({"prompt": tag}, TOOL, "s2", "is kept for another session")):
            with self.subTest(why=why):
                self.assertIn(why, fill.problem(self.port, sid, tool, given))
                self.assertIsNone(fill.resolve(self.port, sid, tool, given))
        self.assertEqual(fill.tool_of("Bash"), "Bash")
        self.assertEqual(fill.codes_in({"prompt": f" {tag} ", "n": 3, "x": ["harness-fill:aaaaaaaaaaaa"]}),
                         [fill.TAG.match(tag)["code"]])  # top-level strings only

    def test_complete_leaves_a_call_with_neither_as_it_is_and_refuses_what_is_not_known(self):
        """s1.fill.complete: no storePath and no reference is no change; an unrecorded folder or a missing file says why."""
        self.assertEqual(fill.complete(self.port, CALL), (CALL, ""))
        with mock.patch.dict("os.environ", {store.ENV: "RootFolder0001"}):
            call, why = fill.complete(self.port, {"parentId": {"storePath": ["proj", "P9"]}})
            self.assertEqual(call, {"parentId": {"storePath": ["proj", "P9"]}})
            self.assertIn("proj", why)
        missing = f"sha256:{'0' * 64}:/nonexistent/none.db"
        self.assertIn("none.db", fill.complete(self.port, {"base64Content": missing})[1])


if __name__ == "__main__":
    unittest.main()
