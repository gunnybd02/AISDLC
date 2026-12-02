"""Claude Code SessionStart hook (installed by harness/entry/install.py): when a session begins, bring the harness to
the newest main of its clone and put it in force when its doctor is clean (assemble/engine/cli_live.py session_update). A cloud
machine is prepared ahead of time, so the setup script's harness can be hours old by then. It never blocks: whatever
fails, the session starts on the harness it has and reads why. The start is recorded in the ledger: the session's row,
and a higher epoch after a compact or clear (docs/12-ledger.md). A session cannot run it itself (agent.session_start)."""
from __future__ import annotations

import json
import os
import re
import shlex
import sys
from collections.abc import Callable
from pathlib import Path

CODE_DIR = Path(__file__).resolve().parent.parent.parent  # the code this entry belongs to (a release, or the work tree)
BESIDE = CODE_DIR / ".claude"  # harness/ at the repository root: the home is the .claude folder in it
CLAUDE_DIR = Path(os.environ.get("HARNESS_HOME") or (BESIDE if BESIDE.is_dir() else CODE_DIR))  # the home (anchor.py)


# The vault's facts, kept here because an entry may not import utils/secret/vault.py; test_session_start.py keeps them
# equal to vault.FOLDER, vault.ENV_SH, vault.PROJECT, vault.LEGACY, vault.EXPECT and vault.projects.
SECRETS, ENV_SH, EXPECT, LEGACY = "secrets", "env.sh", "expect.json", "vault"
PROJECT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")


def loaded_projects(state: Path) -> list[str]:
    """The projects whose keys are loaded (state/secrets/<project>.json), sorted: vault.projects's list."""
    root = state / SECRETS
    if not root.is_dir():
        return []
    return sorted(p.stem for p in root.glob("*.json") if p.name != EXPECT and PROJECT.match(p.stem) and p.stem != LEGACY)


def keys_note(payload: str) -> str:
    """Wire the session to its project's keys: one line in CLAUDE_ENV_FILE that sources state/secrets/env.sh (once),
    and, when the project has no keys loaded, the calls that load <project>/.env (vault.hint's words). "" when it
    fails: a start is never blocked."""
    try:
        data = json.loads(payload or "{}")
        data = data if isinstance(data, dict) else {}
        state = CLAUDE_DIR / "state"
        env_file = os.environ.get("CLAUDE_ENV_FILE")
        if env_file:
            target = shlex.quote(str(state / SECRETS / ENV_SH))
            line = f"[ ! -f {target} ] || . {target}"
            path = Path(env_file)
            have = path.read_text(encoding="utf-8").splitlines() if path.is_file() else []
            if line not in have:
                with path.open("a", encoding="utf-8") as f:
                    f.write(line + "\n")
        project = Path(str(data.get("cwd") or os.getcwd())).name
        if not PROJECT.match(project) or project == LEGACY or project in loaded_projects(state):
            return ""
        return (f"No keys are loaded for project {project}. When the user asks to load them: find {project}/.env in "
                f"the Drive store (search_files), run('secret', 'expect', {{fileId, project: '{project}'}}), then "
                f"download_file_content with that fileId; its keys become variables of every later Bash command.")
    except Exception:
        return ""


def skills_note(core_skills: Callable[..., list[str]]) -> str:
    """Copy the core skills of the release in force to ~/.claude/skills (cli_install.core_skills) and name them; "" when
    HARNESS_SKILLS_DIR is off (the tests); a failed copy is said: a start is never blocked."""
    if os.environ.get("HARNESS_SKILLS_DIR", "").strip().lower() == "off":
        return ""
    try:
        user_dir = Path.home() / ".claude"
        core_skills(CLAUDE_DIR, user_dir, True)
        names = sorted(p.parent.name for p in (user_dir / "skills").glob("*/SKILL.md")
                       if "\ncore: true\n" in p.read_text(encoding="utf-8").replace("\r\n", "\n"))
        return (f"The harness's core skills are Claude Code skills ({', '.join(names)}): load one with the Skill tool "
                "or /<name>; guide serves every skill." if names else "")
    except Exception as e:
        return f"The core skills were not copied: {type(e).__name__}: {e}"


def main() -> int:
    """Bring the harness up to date as a session starts and tell the session what runs (on stdout, as hook JSON).

    Returns:
        0, always: a session start is never blocked.
    """
    try:
        payload = sys.stdin.read()  # the hook payload: the session and why it starts (startup, resume, clear, compact)
        sys.path.insert(0, str(CODE_DIR))
        from harness.assemble.engine.cli_install import core_skills
        from harness.assemble.engine.cli_live import session_began, session_update
        session_began(CLAUDE_DIR, payload)  # recorded by the code that runs now, before a newer one is put in force
        text = f"{session_update(CLAUDE_DIR)} {keys_note(payload)} {skills_note(core_skills)}".strip()
    except BaseException as e:
        text = f"The harness was not brought up to date at session start: {type(e).__name__}: {e}"
    out = {"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": text}}
    sys.stdout.buffer.write(json.dumps(out, ensure_ascii=False).encode("utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
