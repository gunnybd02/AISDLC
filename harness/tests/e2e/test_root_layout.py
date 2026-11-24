"""s2.nets.code-only: a copy of the harness in the layout after the move, harness/ at the repository root with its
.claude home beside it: its entries find that home by themselves, its doctor is green, and the nets read no file of
the root but harness/ and the anchor (a stray file at the root is never reported)."""
import os
import runpy
import shutil
import subprocess
import sys
import unittest

from harness.tests import CODE_DIR, HOME_DIR, tree

STRAY = "def loose(a):\n    return a\n"  # no hints, no docstring, in no place layout.json allows: read, it fails


class RootLayoutTest(unittest.TestCase):
    def setUp(self):
        self.root = tree(self, {"stray.py": STRAY, "README.md": "Not harness code.\n"})
        shutil.copytree(CODE_DIR / "harness", self.root / "harness", ignore=shutil.ignore_patterns("__pycache__"))
        if (HOME_DIR / "project").is_dir():
            shutil.copytree(HOME_DIR / "project", self.root / ".claude" / "project")
        (self.root / ".claude").mkdir(exist_ok=True)
        shutil.copy(HOME_DIR.parent / "anchor.py", self.root / "anchor.py")

    def test_the_real_tree_has_its_code_at_the_root(self):
        """s1.move.root: the harness code sits in harness/ at the repository root, .claude/ beside it holds none."""
        self.assertTrue((CODE_DIR / "harness" / "__init__.py").is_file())
        self.assertEqual(HOME_DIR, CODE_DIR / ".claude")
        self.assertFalse((HOME_DIR / "harness" / "__init__.py").exists())

    def entry(self, name, *args):
        """Run an entry of the copy directly, as CI does: no harness variable, so it finds its home itself."""
        env = {k: v for k, v in os.environ.items() if not k.startswith("HARNESS_")}
        p = subprocess.run([sys.executable, str(self.root / "harness" / "entry" / f"{name}.py"), *args],
                           cwd=self.root, capture_output=True, text=True, timeout=300, env=env)
        return p.returncode, p.stdout + p.stderr

    def test_the_doctor_is_green_and_reads_only_the_harness_and_the_anchor(self):
        code, out = self.entry("doctor")
        self.assertEqual(code, 0, out)
        self.assertIn("0 errors", out)
        self.assertNotIn("stray.py", out)

    def test_the_anchor_runs_the_root_code_when_no_release_is_in_force(self):
        """s1.anchor.root: with no release, the anchor's code is the root holding harness/; the old layout's is .claude."""
        anchor = runpy.run_path(str(self.root / "anchor.py"))
        self.assertEqual(anchor["code_dir"](self.root / ".claude"), self.root)
        self.assertTrue(anchor["entry_file"](self.root, "hook").is_file())
        old = tree(self, {".claude/harness/__init__.py": "", ".claude/harness/a.py": ""})
        self.assertEqual(anchor["code_dir"](old / ".claude"), old / ".claude")
        leftover = self.root / ".claude" / "harness" / "gear" / "__pycache__" / "a.pyc"  # s2.layout.init: a pull leaves it
        leftover.parent.mkdir(parents=True)
        leftover.write_text("junk")
        self.assertEqual(anchor["code_dir"](self.root / ".claude"), self.root)

    def test_each_entry_finds_its_home_beside_harness(self):
        """Run with no harness variable, each entry takes the .claude folder beside harness/ as its home."""
        env = {k: v for k, v in os.environ.items() if not k.startswith("HARNESS_")}
        show = "import runpy, sys; print(runpy.run_path(sys.argv[1])['CLAUDE_DIR'])"  # its module level only
        for name in ("doctor", "hook", "cli", "mcp_server", "session_start", "install"):
            with self.subTest(entry=name):
                p = subprocess.run([sys.executable, "-c", show, str(self.root / "harness" / "entry" / f"{name}.py")],
                                   capture_output=True, text=True, timeout=60, env=env)
                self.assertEqual(p.stdout.strip(), str(self.root / ".claude"), p.stderr)


if __name__ == "__main__":
    unittest.main()
