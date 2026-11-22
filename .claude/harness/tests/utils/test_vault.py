"""s1.vault: the vault reads KEY=value and "# use KEY: programs" lines and keeps each project's keys in its own space in
the state folder, mode 600; it masks a value in its plain, base64 and hex forms; the hook's catch keeps only the
expected download, in the expected project (s2.catch); a project name is a plain word (s1.project-name)."""
import base64
import json
import os
import stat
import unittest

from harness.tests import tree
from harness.utils.secret import vault

ENV = "# the project's keys\n# use DB_PASS: psql sh\nDB_PASS=\"s3cr3t-value\"\nexport TOKEN=tok-12345\n"


class VaultTest(unittest.TestCase):
    def setUp(self):
        self.state = tree(self, {})

    def test_it_reads_keys_and_use_lines(self):
        parsed = vault.parse(ENV)
        self.assertEqual(parsed["keys"], {"DB_PASS": "s3cr3t-value", "TOKEN": "tok-12345"})
        self.assertEqual(parsed["uses"], {"DB_PASS": ["psql", "sh"]})

    def test_it_keeps_a_project_in_its_own_space_with_mode_600(self):
        self.assertEqual(vault.save(self.state, "Aegis", vault.parse(ENV)), ["DB_PASS", "TOKEN"])
        path = vault.space(self.state, "Aegis")
        self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o600)
        self.assertEqual(vault.names(self.state), ["Aegis: DB_PASS: psql, sh", "Aegis: TOKEN: no program named yet"])

    def test_a_project_name_is_a_plain_word(self):
        for bad in ("../x", "a/b", ".hidden", "", "a b"):
            with self.assertRaises(vault.VaultError):
                vault.save(self.state, bad, vault.parse(ENV))
            with self.assertRaises(vault.VaultError):
                vault.expect(self.state, "f1", bad)
        self.assertEqual(vault.projects(self.state), [])

    def test_the_old_flat_vault_is_removed_and_its_name_reserved(self):
        """s1.legacy: the flat vault.json of PR 124 is deleted on the next call and never listed as a project."""
        vault.save(self.state, "Aegis", vault.parse(ENV))
        old = self.state / vault.FOLDER / "vault.json"
        old.write_text(json.dumps(vault.parse(ENV)), encoding="utf-8")
        self.assertEqual(vault.projects(self.state), ["Aegis"])
        self.assertFalse(old.exists())
        with self.assertRaises(vault.VaultError):
            vault.save(self.state, "vault", vault.parse(ENV))

    def test_a_key_is_used_only_by_a_program_its_use_line_names(self):
        vault.save(self.state, "Aegis", vault.parse(ENV))
        self.assertEqual(vault.use(self.state, "Aegis", ["DB_PASS"], ["/usr/bin/psql", "-c", "x"]),
                         {"DB_PASS": "s3cr3t-value"})
        for project, keys, command in (("Aegis", ["DB_PASS"], ["curl"]), ("Aegis", ["TOKEN"], ["sh"]),
                                       ("Aegis", ["NOPE"], ["sh"]), ("AISDLC", ["DB_PASS"], ["sh"])):
            with self.assertRaises(vault.VaultError):
                vault.use(self.state, project, keys, command)

    def test_a_value_is_masked_plain_in_base64_and_in_hex(self):
        value = "s3cr3t-value"
        text = f"a {value} b {base64.b64encode(value.encode()).decode()} c {value.encode().hex()} d"
        self.assertEqual(vault.mask(text, [value, "ab"]), "a **** b **** c **** d")

    def download(self, file_id, response):
        return {"hook_event_name": "PostToolUse", "tool_name": "mcp__Google_Drive__download_file_content",
                "tool_input": {"fileId": file_id}, "tool_response": response}

    def test_the_expected_download_is_kept_in_its_project_and_hidden_once(self):
        content = base64.b64encode(ENV.encode()).decode()
        response = [{"type": "text", "text": json.dumps({"content": content, "mimeType": "text/plain"})}]
        self.assertIsNone(vault.caught(self.state, self.download("f1", response)))  # nothing expected yet
        vault.expect(self.state, "f1", "Aegis")
        self.assertIsNone(vault.caught(self.state, self.download("f2", response)))  # another file
        seen = vault.caught(self.state, self.download("f1", response))
        self.assertEqual(len(seen), 1)
        self.assertIn("project Aegis", seen[0]["text"])
        self.assertIn("DB_PASS, TOKEN", seen[0]["text"])
        self.assertNotIn("s3cr3t", json.dumps(seen))
        self.assertEqual(vault.load(self.state, "Aegis")["keys"]["TOKEN"], "tok-12345")
        self.assertIsNone(vault.caught(self.state, self.download("f1", response)))  # caught once

    def test_a_download_saved_to_disk_is_read_and_its_copy_deleted(self):
        """The live shape (PR 124): Claude Code saves the file and answers with its path."""
        copy = self.state / "tool-results" / "mcp-Google_Drive-blob-1795339955389-xtknsn.txt"
        copy.parent.mkdir()
        copy.write_text(ENV, encoding="utf-8")
        answer = (f"[Resource from Google_Drive at googledrive://file/f1] Binary content (text/plain, 80 bytes) saved "
                  f"to {copy}" + '{"id":"f1","title":"Aegis.env","mimeType":"text/plain","content":"(file sent separately)"}')
        vault.expect(self.state, "f1", "Aegis")
        seen = vault.caught(self.state, self.download("f1", answer))
        self.assertIn("DB_PASS, TOKEN", seen)
        self.assertNotIn("s3cr3t", seen)
        self.assertFalse(copy.exists())
        self.assertEqual(vault.load(self.state, "Aegis")["keys"]["DB_PASS"], "s3cr3t-value")

    def test_an_expected_file_with_no_key_still_stays_hidden(self):
        vault.expect(self.state, "f1", "Aegis")
        seen = vault.caught(self.state, self.download("f1", "just some words"))
        self.assertIn("no KEY=value line", seen)


if __name__ == "__main__":
    unittest.main()
