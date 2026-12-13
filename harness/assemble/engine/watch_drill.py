"""A drill that runs the watcher as real processes on a copy of the repository and says PASS or FAIL for each check.

It never touches the home it is started from: the origin, the clone and the watcher's home are made in a work folder.
Run it: python3 -m harness.assemble.engine.watch_drill [<repository folder>]"""
from __future__ import annotations

import os
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Callable

from harness.assemble.engine import watch
from harness.assemble.engine.ports import LedgerPort
from harness.utils.gateway.release import waiting

START = ("import sys; from harness.assemble.engine.watch import ensure; "
         "sys.exit(0 if ensure(sys.argv[1]) else 1)")


def git(repo: Path, *args: str) -> str:
    """Run a command of the version control in a folder and give its output.

    Args:
        repo: the folder.
        args: the words after the program's name.

    Returns:
        The output, trimmed.
    """
    done = subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True)
    return done.stdout.strip()


def copies(work: Path, source: Path) -> tuple[Path, Path]:
    """Make an origin (a copy of the repository, its current files on a branch main) and a clone of it.

    Args:
        work: an empty folder.
        source: the repository to copy.

    Returns:
        The origin's folder and the clone's folder.
    """
    origin, clone = work / "origin", work / "clone"
    subprocess.run(["git", "clone", "-q", str(source), str(origin)], check=True, capture_output=True)
    git(origin, "checkout", "-q", "-B", "main")
    subprocess.run(["git", "clone", "-q", str(origin), str(clone)], check=True, capture_output=True)
    return origin, clone


def until(test: Callable[[], bool], seconds: float) -> bool:
    """Wait, looking each half second, until a test holds.

    Args:
        test: what to look at.
        seconds: how long to wait at most.

    Returns:
        True when it held in time.
    """
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if test():
            return True
        time.sleep(0.5)
    return test()


def gone(pid: int) -> bool:
    """Whether a process has ended (a zombie of ours counts as ended).

    Args:
        pid: the process id.

    Returns:
        True when no live process has it.
    """
    try:
        os.waitpid(pid, os.WNOHANG)
    except ChildProcessError:
        pass
    try:
        os.kill(pid, 0)
    except OSError:
        return True
    return False


def snapshot(home: Path) -> dict[str, str]:
    """What a home's live folder holds, by file name, for a before and after.

    Args:
        home: the harness home.

    Returns:
        Each file's name and its text (a folder is named with an empty text).
    """
    live = home / "state" / "live"
    found: dict[str, str] = {}
    for path in sorted(live.glob("*")) if live.is_dir() else []:
        found[path.name] = path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""
    return found


def start(clone: Path, home: Path) -> int:
    """Start the watcher the way a hook does: from a short-lived process that exits at once.

    Args:
        clone: the clone whose code the parent runs.
        home: the watcher's home.

    Returns:
        The exit code of the parent.
    """
    env = {**os.environ, "PYTHONPATH": str(clone), "HARNESS_HOME": str(home), watch.POLL_ENV: "1"}
    env.pop("HARNESS_WATCH", None)
    return subprocess.run([sys.executable, "-c", START, str(home)], cwd=str(clone), env=env,
                          capture_output=True, timeout=60).returncode


def drill(work: Path, source: Path, seconds: float = 240) -> list[str]:
    """Run every check in a work folder.

    Args:
        work: an empty folder to build the copies in.
        source: a repository of the harness to copy.
        seconds: how long to wait for the watcher to prepare each release.

    Returns:
        One line per check: PASS or FAIL, then what was seen.
    """
    out: list[str] = []
    origin, clone = copies(work, source)
    home = clone / ".claude"
    LedgerPort(home).prompt("drill", "a session is active")  # a request just now: the session counts as active
    before = snapshot(Path(source) / ".claude")
    code = start(clone, home)
    pid_file = home / "state" / watch.PID
    pid = int(pid_file.read_text()) if pid_file.is_file() else 0
    time.sleep(2)
    alive = bool(pid) and not gone(pid)
    out.append(f"{'PASS' if code == 0 and alive else 'FAIL'}: the watcher (pid {pid}) is alive after its parent exited")
    try:
        first = until(lambda: waiting(home) is not None, seconds)
        taken = waiting(home)
        out.append(f"{'PASS' if first else 'FAIL'}: the first look prepared a release ({taken}); note: "
                   f"{watch.read_live(home, watch.NOTE)}")
        with (origin / "harness" / "__init__.py").open("a", encoding="ascii") as changed:
            changed.write("# drill\n")
        git(origin, "-c", "user.name=drill", "-c", "user.email=drill@example.org", "commit", "-q", "-a", "-m", "drill")
        second = until(lambda: waiting(home) not in (None, taken), seconds)
        out.append(f"{'PASS' if second else 'FAIL'}: a change on the origin became the next release ({waiting(home)}); "
                   f"note: {watch.read_live(home, watch.NOTE)}")
    finally:
        if pid:
            try:
                os.kill(pid, signal.SIGTERM)
            except OSError:
                pass
    ended = bool(pid) and until(lambda: gone(pid), 10)
    left = pid_file.is_file() and watch.alive(pid_file)
    out.append(f"{'PASS' if ended and not left else 'FAIL'}: killed by its pid, the watcher ended "
               f"(pid file {'kept' if pid_file.is_file() else 'removed'}, not read as alive)")
    out.append(idle(work, clone, origin, seconds))
    same = snapshot(Path(source) / ".claude") == before
    out.append(f"{'PASS' if same else 'FAIL'}: the live folder of the home the drill started from is as it was")
    return out


def idle(work: Path, clone: Path, origin: Path, seconds: float) -> str:
    """A second home with no request in its ledger: the watcher takes nothing and ends.

    Args:
        work: the work folder.
        clone: the first clone (its code runs the watcher).
        origin: the origin to clone again.
        seconds: how long to wait for the watcher to end.

    Returns:
        The check's line.
    """
    quiet = work / "quiet"
    subprocess.run(["git", "clone", "-q", str(origin), str(quiet)], check=True, capture_output=True)
    home = quiet / ".claude"
    start(clone, home)
    time.sleep(3)
    pid_file = home / "state" / watch.PID
    ended = until(lambda: not watch.alive(pid_file), seconds)
    nothing = waiting(home) is None
    return f"{'PASS' if ended and nothing else 'FAIL'}: with no request in the ledger the watcher took nothing and ended"


def look(work: Path, source: Path) -> int:
    """Make the copies, then make one look at main in this process and print how it went.

    Args:
        work: an empty folder.
        source: the repository to copy.

    Returns:
        0.
    """
    clone = copies(work, source)[1]
    home = clone / ".claude"
    LedgerPort(home).prompt("drill", "a session is active")
    began = time.monotonic()
    print("idle ms:", watch.idle_ms(home, int(time.time() * 1000)))
    print("look:", watch.prepare(home), f"({time.monotonic() - began:.0f} s)")
    return 0


def main() -> int:
    """Run the drill in a temp folder and print each line.

    Returns:
        0 when every check passed, else 1.
    """
    args = [a for a in sys.argv[1:] if a != "--look"]
    top = args[0] if args else git(Path.cwd(), "rev-parse", "--show-toplevel")
    with tempfile.TemporaryDirectory() as work:
        if "--look" in sys.argv:  # one look in this process, to read what a silent watcher would hide
            return look(Path(work), Path(top))
        lines = drill(Path(work), Path(top))
    print("\n".join(lines))
    return 0 if all(line.startswith("PASS") for line in lines) else 1


if __name__ == "__main__":
    sys.exit(main())
