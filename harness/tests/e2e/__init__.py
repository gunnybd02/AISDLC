"""End to end: the entry scripts run as Claude Code runs them, in a process of their own."""
import os
import shutil
import subprocess
import sys

from harness.tests import CODE_DIR, HOME_DIR, tree


def copy_tree(test, extra=None):
    """A copy of the real tree (code and tests, which the rules name) as the .claude folder of a temp folder (the old
    layout, which the harness still runs from), with the anchor beside it and {relative path: text} written over it.
    The real state is never copied, and no project.json: nothing reads one."""
    base = tree(test, {})
    root = base / ".claude"
    root.mkdir()
    for source, name in ((CODE_DIR, "harness"), (HOME_DIR, "project")):
        if (source / name).is_dir():
            shutil.copytree(source / name, root / name, ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy(HOME_DIR.parent / "anchor.py", base / "anchor.py")
    for rel, text in (extra or {}).items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return root


def git_repo(test, files):
    """A new git repository in a temp folder with {relative path: text} committed on branch work; return its path."""
    root = tree(test, files)
    for args in (("init", "-q", "-b", "work"), ("config", "user.name", "t"), ("config", "user.email", "t@t"),
                 ("config", "core.autocrlf", "false"), ("add", "-A"), ("commit", "-q", "-m", "start")):
        subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)
    return root


def run(script, stdin="", args=(), env=None, cwd=None):
    """Run an entry script with the given stdin (environment changes, folder); return (exit code, stdout, stderr)."""
    full = {**os.environ, "HARNESS_SKILLS_DIR": "off", **(env or {})}  # never write the real ~/.claude/skills
    p = subprocess.run([sys.executable, str(script), *args], input=stdin.encode("utf-8"), capture_output=True,
                       timeout=60, env=full, cwd=cwd)
    return p.returncode, p.stdout.decode("utf-8"), p.stderr.decode("utf-8", "replace")


WINDOWS_CONSOLE = {"PYTHONIOENCODING": "cp1252", "PYTHONUTF8": "0"}  # what a plain Windows console gives a script
