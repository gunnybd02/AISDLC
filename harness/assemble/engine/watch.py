"""The watcher: a light process that, while a session is active, looks at origin's main every few minutes and, when it
holds a new release worth taking, builds it and names it next (state/live/next). It never puts anything in force and
never touches the clone: a turn's start does that (turn_release.py), by the cache rule.

A main is taken when it goes on from the one taken last (no rewritten history), it is by an author the machine lists
(state/trusted-authors, one email a line; no file, no check), it is not a release that failed once, and CI is green on
it or the release's own doctor is clean. One process runs at a time (state/watch.pid); it stops after a long idle."""
from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Callable, Optional

from harness.assemble.engine.build import CODE_ENV
from harness.assemble.engine.ci_trust import ci_green
from harness.assemble.engine.live_mcp import healthy
from harness.utils.gateway.release import (bad, build, current, read_live, release_dir, wait_for, work_code,
                                           write_live)
from harness.utils.git.pull import PullError, clone_root, drop_incoming, incoming
from harness.utils.git.run import GitError, git, run_git

POLL_ENV = "HARNESS_WATCH_SECONDS"
POLL_SECONDS = 240
ACTIVE_MS = 10 * 60 * 1000  # a session counts as active for this long after its last request
IDLE_EXIT_MS = 3 * 60 * 60 * 1000  # the watcher stops after this long with no request
TRUSTED = "trusted-authors"
PID = "watch.pid"
NOTE = "watch-note"  # in state/live: why the last look took nothing
MAIN = "main"  # in state/live: the main taken last
LAST = ("SELECT MAX(t) AS t FROM (SELECT MAX(at) AS t FROM act_tool_calls UNION ALL SELECT MAX(at) FROM pl_prompts)")
CODE = "import sys; from harness.assemble.engine.watch import run; run(sys.argv[1])"
WEB = "noreply@github.com"  # the committer of a merge made on the web


def poll_seconds() -> float:
    """The seconds between two looks: the setting HARNESS_WATCH_SECONDS, else the default.

    Returns:
        The seconds; the default when the setting is unset, not a number or not above zero.
    """
    try:
        seconds = float(os.environ.get(POLL_ENV, ""))
    except ValueError:
        return float(POLL_SECONDS)
    return seconds if seconds > 0 else float(POLL_SECONDS)


def listed(home: str | Path) -> set[str]:
    """The emails the machine trusts as authors of main (state/trusted-authors).

    Args:
        home: the harness home.

    Returns:
        The emails, lower case; an empty set when there is no file or nothing in it (no check then).
    """
    try:
        text = (Path(home) / "state" / TRUSTED).read_text(encoding="utf-8")
    except OSError:
        return set()
    return {line.strip().lower() for line in text.splitlines() if line.strip() and not line.startswith("#")}


def main_sha(root: str) -> str:
    """The sha origin's main has now, asked without fetching anything.

    Args:
        root: the clone's top folder.

    Returns:
        The sha; "" when origin does not answer.
    """
    try:
        words = git(root, "ls-remote", "origin", "main").split()
    except GitError:
        return ""
    return words[0] if words else ""


def refusal(home: str | Path, root: str, sha: str) -> str:
    """Why a fetched main must not be taken: a rewritten history or an author the machine does not list.

    Args:
        home: the harness home.
        root: the clone's top folder (the commit is already fetched).
        sha: origin's main.

    Returns:
        The reason; "" when both checks pass.
    """
    last = read_live(home, MAIN)
    if last and last != sha:
        code, _ = run_git(root, ["merge-base", "--is-ancestor", last, sha], 30)
        if code != 0:
            return f"main {sha[:12]} does not go on from {last[:12]}: its history was rewritten"
    trusted = listed(home)
    if trusted:
        try:
            author, committer = git(root, "log", "-1", "--format=%ae%n%ce", sha).split("\n")[:2]
        except (GitError, ValueError):
            return f"main {sha[:12]} has no author to read"
        if author.strip().lower() not in trusted or committer.strip().lower() not in trusted | {WEB}:
            return f"main {sha[:12]} is by {author.strip()}, who is not in state/{TRUSTED}"
    return ""


def prepare(home: str | Path, github: Optional[Callable[..., Any]] = None) -> str:
    """Look at origin's main once; when it is new and fit, build its release and name it next.

    Args:
        home: the harness home (a folder inside the clone).
        github: the CI call (tests give their own); the gh call by default.

    Returns:
        What happened, in a few words (kept in state/live/watch-note).
    """
    source = None
    try:
        root = clone_root(home)
        seen = main_sha(root)
        if not seen:
            return "origin gave no answer"
        if seen == read_live(home, MAIN):
            return "main is the one taken already"
        sha, source = incoming(home)
        why = refusal(home, root, sha)
        if why:
            note = why
        else:
            release = build(home, source)
            if release in bad(home):
                note = f"release {release} failed once"
            elif not (ci_green(home, github, sha=sha) or healthy(home, release_dir(home, release))):
                note = f"main {sha[:12]}: CI is not green and the doctor finds problems"
            else:
                if release != current(home):
                    wait_for(home, release)
                write_live(home, MAIN, sha)
                note = f"release {release} of main {sha[:12]} is next"
    except (PullError, GitError, OSError) as e:
        note = f"no look: {e}"
    finally:
        drop_incoming(source)
    try:
        write_live(home, NOTE, note)
    except OSError:
        pass
    return note


def idle_ms(home: str | Path, now: int) -> int:
    """How long no session has made a request (a tool call or a prompt).

    Args:
        home: the harness home.
        now: the time now in ms.

    Returns:
        The ms since the latest request of any session; a huge number when there is none.
    """
    from harness.assemble.engine.ports import LedgerPort  # the port reads this module's siblings
    rows = LedgerPort(home).rows(LAST)
    last = int(rows[0]["t"] or 0) if rows else 0
    return max(0, now - last) if last else 10 ** 15


def run(home: str | Path, sleep: Callable[[float], None] = time.sleep, clock: Callable[[], float] = time.time) -> None:
    """The loop: look at main each poll while a session is active; stop after a long idle.

    Args:
        home: the harness home.
        sleep: waits some seconds (tests give a fake).
        clock: the time in seconds (tests give a fake).
    """
    pid = Path(home) / "state" / PID
    pid.parent.mkdir(parents=True, exist_ok=True)
    pid.write_text(str(os.getpid()), encoding="utf-8")
    try:
        while True:
            idle = idle_ms(home, int(clock() * 1000))
            if idle > IDLE_EXIT_MS:
                break
            if idle < ACTIVE_MS:
                try:
                    prepare(home)
                except Exception as e:  # a look that fails is tried again at the next poll
                    sys.stderr.write(f"harness: the watcher's look failed ({type(e).__name__}: {e})\n")
            sleep(poll_seconds())
    finally:
        pid.unlink(missing_ok=True)


def alive(pid: Path) -> bool:
    """Whether the process a pid file names is running.

    Args:
        pid: the pid file.

    Returns:
        True when the file holds the pid of a live process.
    """
    try:
        os.kill(int(pid.read_text(encoding="utf-8").strip()), 0)
    except (OSError, ValueError):
        return False
    return True


def ensure(home: str | Path, spawn: Callable[..., Any] = subprocess.Popen) -> bool:
    """Start the watcher unless one runs: a detached process of the release in force, with its own pid file.

    Args:
        home: the harness home.
        spawn: starts a process (tests give a fake); subprocess.Popen by default.

    Returns:
        True when one was started; False when one runs already or none could be.
    """
    pid = Path(home) / "state" / PID
    if alive(pid):
        return False
    running = current(home)
    code = release_dir(home, running) if running else work_code(home)
    try:
        proc = spawn([sys.executable, "-c", CODE, str(home)], cwd=str(code), start_new_session=True,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True,
                     env={**os.environ, "HARNESS_HOME": str(home), CODE_ENV: str(code), "PYTHONPATH": str(code)})
        pid.parent.mkdir(parents=True, exist_ok=True)
        pid.write_text(str(proc.pid), encoding="utf-8")
    except OSError:
        return False
    return True
