"""Acceptance tests of the fillcore child (locked): at fill time the hook puts in the call the tool gets the recorded
Drive id of the store folder a kept call names by path ({"storePath": [...]}) and keeps the file it names by reference
(sha256:<hex>:<path>) as that reference, never its bytes (p110.refkeep.ac1); a folder not recorded yet, or a file
missing or changed, is refused with why; a kept call with neither fills exactly as before (#135)."""
import base64
import hashlib
import json
import unittest
from unittest import mock

from harness.assemble.engine.build import run_hook
from harness.assemble.engine.ports import LedgerPort
from harness.utils.contracts import Event
from harness.utils.forge import fill, sessions
from harness.utils.ledger import layout, store
from harness.tests import tree
from harness.tests.e2e import copy_tree, git_repo

TOOL = "mcp__Google_Drive__create_file"
ROOT = "RootFolder0001"
DATA = b"\x1f\x8b a ledger copy"


class DriveFillAcceptanceTest(unittest.TestCase):
    def setUp(self):
        env = mock.patch.dict("os.environ", {store.ENV: ROOT})
        env.start()
        self.addCleanup(env.stop)
        self.claude_dir = copy_tree(self)
        self.repo = git_repo(self, {"a.py": "X = 1\n"})
        self.port = LedgerPort(self.claude_dir)
        self.port.touch_session("s1")
        self.file = tree(self, {}) / "c.db.gz"
        self.file.write_bytes(DATA)
        self.ref = f"sha256:{hashlib.sha256(DATA).hexdigest()}:{self.file.as_posix()}"
        layout.path_words(self.port, "s1", ["proj"])  # the harness asks for the folder proj; Drive answers it
        layout.placed(self.port, Event("PostToolUse", TOOL, {"title": "proj", "contentMimeType": store.FOLDER_MIME,
                                                             "parentId": ROOT}, "s1", str(self.repo),
                                       {"id": "ProjFolder0001", "title": "proj", "mimeType": store.FOLDER_MIME,
                                        "parentId": ROOT}))

    def call(self, path, content):
        """A kept create_file call into the store folder of path, with content."""
        return {"title": "c.db.gz", "parentId": {"storePath": path}, "contentMimeType": "application/gzip",
                "disableConversionToGoogleType": True, "base64Content": content}

    def hook(self, given, tool=TOOL):
        """The PreToolUse answer of the hook to a call."""
        payload = {"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": given, "session_id": "s1",
                   "cwd": str(self.repo)}
        out = run_hook(json.dumps(payload), self.claude_dir)
        return json.loads(out)["hookSpecificOutput"] if out else {}

    def test_ac1_the_folder_id_and_the_file_content_are_filled(self):
        tag = fill.keep(self.port, "s1", "create_file", self.call(["proj"], self.ref))
        answer = self.hook({"title": tag})
        self.assertEqual(answer.get("permissionDecision"), "allow", answer)
        self.assertEqual(answer["updatedInput"], {**self.call(["proj"], self.ref), "parentId": "ProjFolder0001"})
        self.assertNotIn(base64.b64encode(DATA).decode("ascii"), json.dumps(answer["updatedInput"]))

    def test_ac2_a_folder_not_recorded_yet_is_refused_naming_it(self):
        tag = fill.keep(self.port, "s1", "create_file", self.call(["proj", "P9-t"], self.ref))
        answer = self.hook({"title": tag})
        self.assertEqual(answer.get("permissionDecision"), "deny", answer)
        self.assertIn("P9-t", answer["permissionDecisionReason"])
        self.assertNotIn("updatedInput", answer)

    def test_ac3_a_missing_or_changed_file_is_refused_naming_it(self):
        changed = fill.keep(self.port, "s1", "create_file", self.call(["proj"], self.ref))
        self.file.write_bytes(DATA + b" changed")
        answer = self.hook({"title": changed})
        self.assertEqual(answer.get("permissionDecision"), "deny", answer)
        self.assertIn(self.file.name, answer["permissionDecisionReason"])
        self.assertNotIn("updatedInput", answer)
        gone = fill.keep(self.port, "s1", "create_file", self.call(["proj"], self.ref.replace("c.db.gz", "none.db.gz")))
        answer = self.hook({"title": gone})
        self.assertEqual(answer.get("permissionDecision"), "deny", answer)
        self.assertIn("none.db.gz", answer["permissionDecisionReason"])

    def test_ac4_a_kept_call_with_neither_fills_as_before(self):
        call = {"title": "Orchestra p7: api", "prompt": "the whole brief", "model": sessions.DEFAULT_MODEL,
                "tags": ["orchestra"], "source_url": "https://github.com/o/r"}
        tag = fill.keep(self.port, "s1", "create_session", call)
        answer = self.hook({"title": call["title"], "prompt": tag}, "mcp__claude-code-remote__create_session")
        self.assertEqual((answer.get("permissionDecision"), answer.get("updatedInput")), ("allow", call))


if __name__ == "__main__":
    unittest.main()
