"""utils/sessions/cloud.py: the platform's session calls, in one place (plan 154, sesscalls)."""
import json
import unittest

from harness.assemble.engine.ports import LedgerPort
from harness.tests import CODE_DIR
from harness.tests.e2e import copy_tree
from harness.utils.forge import fill
from harness.utils.sessions import cloud

KID, OTHER = "session_01KIDKIDKID", "session_01OTHEROTHER"


class CloudTest(unittest.TestCase):
    def setUp(self):
        self.port = LedgerPort(copy_tree(self))

    def test_p154_ac1_cloud_owns_the_five_platform_calls(self):
        """p154.sesscalls.ac1: AC1: utils/sessions/cloud.py owns the platform's session calls: create, send message,
        archive, list and get session."""
        self.assertEqual([cloud.CREATE, cloud.MESSAGE, cloud.ARCHIVE, cloud.LIST, cloud.GET],
                         [f"mcp__claude-code-remote__{n}" for n in
                          ("create_session", "send_message", "archive_session", "list_sessions", "get_session")])
        call = cloud.create_call("do it", "A title", plan=154)
        self.assertEqual((call["prompt"], call["tags"]), ("do it", ["sessions", "plan:154"]))
        self.assertIn("send_message", cloud.message.__doc__)
        self.assertIn(cloud.ARCHIVE, cloud.close({}, KID))
        self.assertIn("list_sessions", cloud.refresh())
        self.assertIn(KID, cloud.refresh(KID))
        self.assertIn("get_session", cloud.refresh(KID))

    def test_p154_ac2_start_keeps_the_whole_call_and_defaults_to_sonnet(self):
        """p154.sesscalls.ac2: AC2: the short create_session call is answered, Sonnet by default; another model is named."""
        text = cloud.start(self.port, "s1", "the long brief", "T")
        short = json.loads(text[text.index("{"):])
        code = fill.codes_in(short)[0]
        kept = fill.kept(self.port, code)
        self.assertEqual((kept["tool"], kept["call"]["prompt"], kept["call"]["model"]),
                         ("create_session", "the long brief", "claude-sonnet-5-5"))
        self.assertNotIn("the long brief", text)
        self.assertNotIn("Allow", text)
        self.assertIn("claude-opus-5-5", cloud.start(self.port, "s1", "b", "T", "opus"))
        self.assertIn("Allow", cloud.start(self.port, "s1", "b", "T", "opus"))
        with self.assertRaises(cloud.CloudError):
            cloud.start(self.port, "s1", " ", "T")

    def test_p154_ac5_close_refuses_a_running_child_of_the_plan(self):
        """p154.sesscalls.ac5: AC5: a child still running is refused; a finished one and a stranger are closed."""
        ticket = {KID: "kid"}
        with self.assertRaises(cloud.CloudError) as e:
            cloud.close(ticket, KID)
        self.assertIn("kid", str(e.exception))
        self.assertIn("archive_session", cloud.close(ticket, OTHER))
        with self.assertRaises(cloud.CloudError):
            cloud.close(ticket, "nonsense")

    def test_p154_ac6_no_module_of_the_sessions_layer_imports_orchestra(self):
        """p154.sesscalls.ac6: AC6: the sessions layer is free of orchestra (no import circle with brief)."""
        for path in (CODE_DIR / "harness" / "utils" / "sessions").glob("*.py"):
            self.assertNotIn("harness.utils.orchestra", path.read_text(encoding="utf-8"), path.name)
        self.assertEqual(cloud.cloud_id({"CLAUDE_CODE_REMOTE_SESSION_ID": "cse_ABC"}), "session_ABC")
        self.assertEqual(cloud.cloud_id({}), "")

    def test_p154_ac6_the_file_stays_short(self):
        """p154.sesscalls.ac6: AC6: each changed file stays at most 400 lines."""
        for rel in ("harness/utils/sessions/cloud.py", "harness/utils/sessions/registry.py",
                    "harness/mcp/actions/sessions.py", "harness/gear/rules/actions.json"):
            self.assertLessEqual(len((CODE_DIR / rel).read_text(encoding="utf-8").splitlines()), 400, rel)


if __name__ == "__main__":
    unittest.main()
