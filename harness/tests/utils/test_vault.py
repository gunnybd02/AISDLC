"""s1.vault: the vault reads KEY=value and "# use KEY: programs" lines and keeps each project's keys in its own space in
the state folder, mode 600; it masks a value in its plain, base64 and hex forms; the hook's catch keeps only the
expected download, in the expected project (s2.catch); a project name is a plain word (s1.project-name)."""
import base64
import json
import os
import stat
import subprocess
import unittest
from unittest import mock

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


class EnvShTest(unittest.TestCase):
    """p105.keyenv: env.sh, the file every Bash command of a session sources."""

    def setUp(self):
        self.state = tree(self, {})

    def sh(self):
        return self.state / vault.FOLDER / vault.ENV_SH

    def test_ac1_env_sh_holds_every_key_of_every_project_with_mode_600(self):
        """AC1: after a .env is loaded, state/secrets/env.sh holds export KEY='value' for each key, mode 600."""
        vault.save(self.state, "Aegis", vault.parse(ENV))
        vault.save(self.state, "Other", vault.parse("A_KEY=one\n"))
        self.assertEqual(self.sh().read_text(encoding="utf-8").splitlines(),
                         ["export DB_PASS='s3cr3t-value'", "export TOKEN='tok-12345'", "export A_KEY='one'"])
        self.assertEqual(stat.S_IMODE(os.stat(self.sh()).st_mode), 0o600)

    def test_ac2_no_use_line_is_needed_and_awkward_values_read_back_in_bash(self):
        """AC2: a key needs no '# use' line; a value holding ', " or $ reads back unchanged in bash."""
        value = "it's \"q\" $HOME `x` \\ end"
        vault.save(self.state, "Aegis", {"keys": {"PLAIN": "p", "ODD": value}, "uses": {}})
        out = subprocess.run(["bash", "-c", f". {self.sh()}; printf %s \"$ODD\"; printf '|%s' \"$PLAIN\""],
                             capture_output=True, text=True).stdout
        self.assertEqual(out, value + "|p")

    def test_ac3_a_github_token_goes_in_only_when_gh_accepts_it(self):
        """AC3: GH_TOKEN or GITHUB_TOKEN goes into env.sh only if `gh api user` succeeds, else the answer says so."""
        parsed = {"keys": {"GH_TOKEN": "ghp_bad", "GITHUB_TOKEN": "ghp_good", "OTHER": "o"}, "uses": {}}
        notes = []
        with mock.patch.object(vault, "github_ok", side_effect=lambda v: v == "ghp_good"):
            vault.save(self.state, "Aegis", parsed, notes)
        text = self.sh().read_text(encoding="utf-8")
        self.assertNotIn("GH_TOKEN", text)
        self.assertIn("export GITHUB_TOKEN='ghp_good'", text)
        self.assertIn("export OTHER='o'", text)
        self.assertEqual(len(notes), 1)
        self.assertIn("GH_TOKEN", notes[0])
        self.assertNotIn("ghp_bad", notes[0])
        # the load's answer carries the note
        content = base64.b64encode(b"GH_TOKEN=ghp_bad\n").decode()
        vault.expect(self.state, "f1", "Aegis")
        with mock.patch.object(vault, "github_ok", return_value=False):
            seen = vault.caught(self.state, {"hook_event_name": "PostToolUse", "tool_name": "x__download_file_content",
                                             "tool_input": {"fileId": "f1"}, "tool_response": content})
        self.assertIn("`gh api user` failed", seen)
        self.assertNotIn("ghp_bad", seen)

    def test_ac4_the_env_file_line_is_added_once(self):
        """AC4: one line in CLAUDE_ENV_FILE sources env.sh if it exists; a second start adds none."""
        env_file = self.state / "claude-env"
        self.assertTrue(vault.link(self.state, env_file))
        self.assertFalse(vault.link(self.state, env_file))
        lines = env_file.read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(lines), 1)
        self.assertIn("[ ! -f", lines[0])
        self.assertIn(str(self.sh()), lines[0])
        vault.save(self.state, "Aegis", {"keys": {"K": "v"}, "uses": {}})
        out = subprocess.run(["bash", "-c", f". {env_file}; printf %s \"$K\""], capture_output=True, text=True).stdout
        self.assertEqual(out, "v")
        gone = self.state / "claude-env2"
        vault.link(self.state / "nowhere", gone)  # no env.sh: sourcing it is harmless
        self.assertEqual(subprocess.run(["bash", "-c", f". {gone}"], capture_output=True).returncode, 0)

    def test_ac5_a_project_without_keys_gets_the_loading_calls(self):
        """AC5: a project with no keys loaded gets the calls that load <project>/.env; one with keys gets none."""
        text = vault.hint(self.state, "Aegis")
        self.assertIn("Aegis/.env", text)
        self.assertIn("secret", text)
        self.assertIn("expect", text)
        vault.save(self.state, "Aegis", vault.parse(ENV))
        self.assertEqual(vault.hint(self.state, "Aegis"), "")
        self.assertEqual(vault.hint(self.state, "../bad"), "")


class GhCheckTest(unittest.TestCase):
    """p107.ghcheck: a GitHub key load says when its check could not be made here, because gh accepts a made-up token."""

    def setUp(self):
        self.state = tree(self, {})

    def sh(self):
        return self.state / vault.FOLDER / vault.ENV_SH

    def gh(self, keys):
        return {"keys": keys, "uses": {}}

    def test_ac1_a_made_up_token_accepted_says_the_key_could_not_be_checked(self):
        """AC1: when `gh api user` also works with a made-up token, the load's answer says the GitHub key could not be checked here."""
        content = base64.b64encode(b"GH_TOKEN=ghp_good\n").decode()
        vault.expect(self.state, "f1", "Aegis")
        with mock.patch.object(vault, "github_ok", return_value=True):
            seen = vault.caught(self.state, {"hook_event_name": "PostToolUse", "tool_name": "x__download_file_content",
                                             "tool_input": {"fileId": "f1"}, "tool_response": content})
        self.assertIn("GH_TOKEN of project Aegis could not be checked here", seen)
        self.assertNotIn("ghp_good", seen)

    def test_ac2_the_github_key_still_goes_into_env_sh_when_a_made_up_token_is_accepted(self):
        """AC2: in that case the GitHub key still goes into env.sh."""
        notes = []
        with mock.patch.object(vault, "github_ok", return_value=True):
            vault.save(self.state, "Aegis", self.gh({"GH_TOKEN": "ghp_good"}), notes)
        self.assertIn("export GH_TOKEN='ghp_good'", self.sh().read_text(encoding="utf-8"))

    def test_ac3_a_made_up_token_refused_and_the_key_works_gives_no_such_note(self):
        """AC3: when a made-up token fails and the key works, the key goes into env.sh with no such note."""
        notes = []
        with mock.patch.object(vault, "github_ok", side_effect=lambda v: v == "ghp_good"):
            vault.save(self.state, "Aegis", self.gh({"GH_TOKEN": "ghp_good"}), notes)
        self.assertIn("export GH_TOKEN='ghp_good'", self.sh().read_text(encoding="utf-8"))
        self.assertEqual(notes, [])

    def test_ac4_a_made_up_token_refused_and_the_key_fails_leaves_the_key_out_with_its_note(self):
        """AC4: when a made-up token fails and the key fails too, the key is left out with its note, as before."""
        notes = []
        with mock.patch.object(vault, "github_ok", return_value=False):
            vault.save(self.state, "Aegis", self.gh({"GH_TOKEN": "ghp_bad"}), notes)
        self.assertNotIn("GH_TOKEN", self.sh().read_text(encoding="utf-8"))
        self.assertEqual(len(notes), 1)
        self.assertIn("is not in env.sh: `gh api user` failed", notes[0])
        self.assertNotIn("could not be checked", notes[0])

    def test_ac5_the_made_up_token_is_checked_once_per_load_and_not_without_a_github_key(self):
        """AC5: the made-up-token check runs at most once per load, and not at all when no GitHub key is loaded."""
        with mock.patch.object(vault, "github_ok", return_value=True) as check:
            vault.save(self.state, "Aegis", self.gh({"GH_TOKEN": "ghp_one", "GITHUB_TOKEN": "ghp_two"}), [])
        made_up = [c for c in check.call_args_list if c.args[0] == vault.MADE_UP]
        self.assertEqual(len(made_up), 1)
        plain = tree(self, {})  # a state folder with no GitHub key loaded
        with mock.patch.object(vault, "github_ok", return_value=True) as check:
            vault.save(plain, "Other", self.gh({"PLAIN": "p"}), [])
        check.assert_not_called()


if __name__ == "__main__":
    unittest.main()
