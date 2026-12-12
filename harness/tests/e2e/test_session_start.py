"""p105.keyenv: the SessionStart entry links env.sh into CLAUDE_ENV_FILE once and tells a project with no keys how to
load them; the state folder, env.sh included, stays unread by every tool."""
import json
import os
import subprocess
import sys
import unittest
from unittest import mock
from pathlib import Path

from harness.gear.translate.place import Places
from harness.tests import plan_paths, tree
from harness.utils.contracts import Event
from harness.utils.secret import vault

CODE = Path(__file__).resolve().parents[3]


TIER = "flow"


class SessionStartKeysTest(unittest.TestCase):
    def setUp(self):
        self.home = tree(self, {})
        self.state = self.home / "state"
        self.env_file = self.home / "claude-env"
        self.cwd = self.home / "Aegis"
        self.cwd.mkdir()

    def keys_note(self):
        code = ("import sys, json; sys.path.insert(0, %r); from harness.entry import session_start as s; "
                "s.CLAUDE_DIR = __import__('pathlib').Path(%r); print(s.keys_note(json.dumps({'cwd': %r})))"
                % (str(CODE), str(self.home), str(self.cwd)))
        env = {**os.environ, "CLAUDE_ENV_FILE": str(self.env_file)}
        return subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True).stdout

    def test_ac4_two_starts_add_one_line(self):
        """AC4: SessionStart appends one line that sources env.sh; a second start adds no second."""
        self.keys_note()
        self.keys_note()
        self.assertEqual(len(self.env_file.read_text(encoding="utf-8").splitlines()), 1)
        self.assertIn("env.sh", self.env_file.read_text(encoding="utf-8"))

    def test_ac5_the_note_names_the_calls_that_load_the_projects_env(self):
        """AC5: a session whose project has no keys loaded gets the calls that load <project>/.env."""
        note = self.keys_note()
        self.assertIn("Aegis/.env", note)
        self.assertIn("expect", note)
        vault.save(self.state, "Aegis", {"keys": {"K": "v"}, "uses": {}})
        self.assertNotIn("Aegis/.env", self.keys_note())


class KeptEqualTest(unittest.TestCase):
    """session_start.py repeats the vault's facts (an entry may not import it); they stay equal, as test_grant keeps
    hook.SECRET_SHAPES equal to mask.SECRETS."""

    def test_the_path_the_names_and_the_listing_are_the_vaults(self):
        from harness.entry import session_start as entry
        self.assertEqual((entry.SECRETS, entry.ENV_SH, entry.EXPECT, entry.LEGACY),
                         (vault.FOLDER, vault.ENV_SH, vault.EXPECT, vault.LEGACY))
        self.assertEqual(entry.PROJECT.pattern, vault.PROJECT.pattern)
        state = tree(self, {})
        vault.save(state, "Aegis", {"keys": {"K": "v"}, "uses": {}})
        vault.save(state, "Other_2", {"keys": {"K": "v"}, "uses": {}})
        vault.expect(state, "f1", "Aegis")  # expect.json is no project
        (state / vault.FOLDER / "bad name.json").write_text("{}", encoding="utf-8")
        self.assertEqual(entry.loaded_projects(state), vault.projects(state))
        self.assertEqual(entry.loaded_projects(state), ["Aegis", "Other_2"])
        self.assertEqual(entry.loaded_projects(state / "none"), vault.projects(state / "none"))

    def test_the_line_and_the_words_are_the_vaults(self):
        from harness.entry import session_start as entry
        state = tree(self, {})
        old = entry.CLAUDE_DIR
        entry.CLAUDE_DIR = state.parent / state.name  # the home holds state/
        self.addCleanup(setattr, entry, "CLAUDE_DIR", old)
        env_file, other = state / "a", state / "b"
        with mock.patch.dict(os.environ, {"CLAUDE_ENV_FILE": str(env_file)}):
            note = entry.keys_note(json.dumps({"cwd": "/x/Aegis"}))
        vault.link(state / "state", other)
        self.assertEqual(env_file.read_text(encoding="utf-8"), other.read_text(encoding="utf-8"))
        self.assertEqual(note, vault.hint(state / "state", "Aegis"))


class EnvShUnreadTest(unittest.TestCase):
    def test_ac6_no_tool_reads_env_sh(self):
        """AC6: Read, Grep, Glob and shell reads of state/secrets/env.sh stay refused, as for the vault's other files."""
        home = tree(self, {"repo/a.py": "", ".claude/state/secrets/env.sh": "export K='v'\n",
                           ".claude/state/secrets/Aegis.json": "{}"})
        repo, state = str(home / "repo"), str(home / ".claude" / "state")
        for name in ("env.sh", "Aegis.json"):
            path = f"{state}/secrets/{name}"
            for tool, tool_input in (("Bash", {"command": f"cat {path}"}), ("Read", {"file_path": path}),
                                     ("Grep", {"pattern": "K", "path": path}),
                                     ("Glob", {"pattern": "*", "path": f"{state}/secrets"})):
                with self.subTest(tool=tool, name=name):
                    event = Event("PreToolUse", tool, tool_input, "s1", repo)
                    facts = {**Places().translate(event), "plan": None, "state_dir": state}
                    kinds = [f.kind for f in plan_paths(event, facts) if f.kind.endswith(".state")]
                    self.assertEqual(kinds, ["read.state"])


if __name__ == "__main__":
    unittest.main()
