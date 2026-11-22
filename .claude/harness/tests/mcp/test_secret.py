"""s1.mask and s1.allow: run('secret', ...) gives a key to a command the .env allows and masks it in the output;
a program it does not allow is refused."""
import base64
import json
import unittest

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
        vault.save(self.state, vault.parse(ENV))

    def test_a_key_reaches_the_command_and_is_masked_in_its_output(self):
        out = self.run("secret", "run", keys=["DEMO_SECRET"],
                       command=["sh", "-c", 'echo "$DEMO_SECRET"; printf %s "$DEMO_SECRET" | base64; '
                                            'printf %s "$DEMO_SECRET" | od -An -tx1 | tr -d " \\n"'])
        self.assertFalse(out.is_error, out.text)
        self.assertIn("exit 0", out.text)
        self.assertNotIn("hello-secret-42", out.text)
        self.assertNotIn(base64.b64encode(b"hello-secret-42").decode(), out.text)
        self.assertNotIn(b"hello-secret-42".hex(), out.text)
        self.assertEqual(out.text.count("****"), 3)

    def test_a_program_the_env_does_not_allow_is_refused(self):
        out = self.run("secret", "run", keys=["DEMO_SECRET"], command=["python3", "-c", "print(1)"])
        self.assertTrue(out.is_error)
        self.assertIn("# use DEMO_SECRET: python3", out.text)

    def test_keys_shows_names_never_values(self):
        out = self.run("secret", "keys")
        self.assertIn("DEMO_SECRET: sh", out.text)
        self.assertNotIn("hello-secret-42", out.text)


if __name__ == "__main__":
    unittest.main()
