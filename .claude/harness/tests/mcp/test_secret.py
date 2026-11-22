"""s1.mask, s1.allow, s1.projects and s2.catch: run('secret', ...) gives a project's key to a command its env file names
and masks it in the output; a program its use line does not name is refused; loading one project keeps another's
keys, and run uses only the project it names; the hook keeps the expected download and the model sees only names."""
import base64
import json
import unittest

from harness.assemble.engine.build import run_hook
from harness.assemble.engine.ports import LedgerPort
from harness.tests.e2e import copy_tree
from harness.tests.mcp import caller
from harness.utils.secret import vault

ENV = "# use DEMO_SECRET: sh\nDEMO_SECRET=hello-secret-42\n"


class SecretBlockTest(unittest.TestCase):
    def setUp(self):
        self.claude_dir = copy_tree(self)
        self.run = caller(self.claude_dir)
        self.state = LedgerPort(self.claude_dir).path.parent
        vault.save(self.state, "AISDLC", vault.parse(ENV))

    def test_a_key_reaches_the_command_and_is_masked_in_its_output(self):
        out = self.run("secret", "run", project="AISDLC", keys=["DEMO_SECRET"],
                       command=["sh", "-c", 'echo "$DEMO_SECRET"; printf %s "$DEMO_SECRET" | base64; '
                                            'printf %s "$DEMO_SECRET" | od -An -tx1 | tr -d " \\n"'])
        self.assertFalse(out.is_error, out.text)
        self.assertIn("exit 0", out.text)
        self.assertNotIn("hello-secret-42", out.text)
        self.assertNotIn(base64.b64encode(b"hello-secret-42").decode(), out.text)
        self.assertNotIn(b"hello-secret-42".hex(), out.text)
        self.assertEqual(out.text.count("****"), 3)

    def test_a_program_the_env_does_not_name_is_refused(self):
        out = self.run("secret", "run", project="AISDLC", keys=["DEMO_SECRET"], command=["python3", "-c", "print(1)"])
        self.assertTrue(out.is_error)
        self.assertIn("# use DEMO_SECRET: python3", out.text)

    def test_projects_keep_their_own_keys(self):
        vault.save(self.state, "Aegis", vault.parse("# use AEGIS_KEY: sh\nAEGIS_KEY=aegis-value-9\n"))
        self.assertEqual(vault.load(self.state, "AISDLC")["keys"], {"DEMO_SECRET": "hello-secret-42"})
        refused = self.run("secret", "run", project="Aegis", keys=["DEMO_SECRET"], command=["sh", "-c", "true"])
        self.assertTrue(refused.is_error)
        self.assertIn("no key of project Aegis", refused.text)
        out = self.run("secret", "run", project="Aegis", keys=["AEGIS_KEY"],
                       command=["sh", "-c", 'echo "$AEGIS_KEY ${DEMO_SECRET:-unset}"'])
        self.assertIn("**** unset", out.text)  # only the named project's keys reach the command

    def test_keys_shows_projects_and_names_never_values(self):
        out = self.run("secret", "keys")
        self.assertIn("AISDLC: DEMO_SECRET: sh", out.text)
        self.assertNotIn("hello-secret-42", out.text)
        self.assertIn("No keys are loaded", self.run("secret", "keys", project="Aegis").text)

    def test_the_hook_keeps_the_expected_download_and_shows_only_names(self):
        self.run("secret", "expect", fileId="f1", project="Aegis")
        env = "# use NEW_KEY: sh\nNEW_KEY=fresh-value-77\n"
        payload = {"hook_event_name": "PostToolUse", "tool_name": "mcp__Google_Drive__download_file_content",
                   "session_id": "s1", "cwd": str(self.claude_dir), "tool_input": {"fileId": "f1"},
                   "tool_response": [{"type": "text", "text": json.dumps({"content": base64.b64encode(env.encode()).decode()})}]}
        out = json.loads(run_hook(json.dumps(payload), self.claude_dir))
        shown = out["hookSpecificOutput"]["updatedMCPToolOutput"]
        self.assertIn("NEW_KEY", shown[0]["text"])
        self.assertNotIn("fresh-value-77", json.dumps(out))
        self.assertEqual(vault.load(self.state, "Aegis")["keys"], {"NEW_KEY": "fresh-value-77"})
        self.assertEqual(vault.load(self.state, "AISDLC")["keys"], {"DEMO_SECRET": "hello-secret-42"})
        other = {**payload, "tool_input": {"fileId": "f2"}}
        self.assertNotIn("updatedMCPToolOutput", run_hook(json.dumps(other), self.claude_dir))


if __name__ == "__main__":
    unittest.main()
