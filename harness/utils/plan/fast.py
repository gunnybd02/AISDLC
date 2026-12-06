"""Fast: run only the test modules a change touches, on all cores.

A first run runs every test module and keeps a map (JSON) of what each module read and whether it started a process.
With --changed FILE..., the next run picks the modules that read a changed file, every module that starts a process,
and every module the map does not know; --full runs all. One summary is printed, and the exit code is 1 when any
test fails or errs.

Run it from the repository root: python3 harness/utils/plan/fast.py [--changed F...] [--full] [-j N]."""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import subprocess
import sys
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Optional

TOP = Path(__file__).resolve().parents[3]  # the repository root
PROCESS_EVENTS = {"subprocess.Popen", "os.system", "os.exec", "os.posix_spawn", "os.spawn", "os.fork", "os.forkpty"}
LEAKS = ("PYTHONPATH", "PYTHONSAFEPATH")  # settings of the runner that a test's own processes must not inherit


def may_read_tree(event: str, args: tuple, root: Path) -> bool:
    """Whether a process a test starts may read the tree: it runs Python, works inside the tree, or is given a path in it.

    Args:
        event: the audit event.
        args: the event's arguments.
        root: the top folder, resolved.

    Returns:
        False only for a process known to stay outside the tree (git in a temp folder); True when unsure.
    """
    if event != "subprocess.Popen":
        return True
    try:
        executable, words, cwd = args[0], args[1], args[2] if len(args) > 2 else None
        words = [words] if isinstance(words, (str, bytes, os.PathLike)) else list(words)
        program = Path(os.fsdecode(words[0] if words else executable))
        if program.name.lower().startswith("python") or program == Path(sys.executable):
            return True
        here = Path(os.fsdecode(cwd)).resolve() if cwd is not None else Path.cwd()
        if cwd is not None and here.is_relative_to(root):
            return True
        for word in words[1:]:
            w = os.fsdecode(word)
            if w.startswith("-") or " " in w:
                continue
            path = Path(w) if os.path.isabs(w) else here / w
            if (os.path.isabs(w) or path.exists()) and path.resolve().is_relative_to(root):
                return True
    except (TypeError, ValueError, OSError):
        return True
    return False


def modules(start: Path, top: Path) -> list[str]:
    """The dotted names of the test modules under start (test_*.py), the largest files first.

    Args:
        start: the folder the tests are found in.
        top: the folder the dotted names start from.

    Returns:
        The module names.
    """
    files = sorted(start.rglob("test_*.py"), key=lambda p: (-p.stat().st_size, str(p)))
    return [".".join(p.relative_to(top).with_suffix("").parts) for p in files]


def source_of(path: str) -> str:
    """The source file a cached .pyc stands for (else the path itself).

    Args:
        path: a path a module opened.

    Returns:
        The path of the source.
    """
    p = Path(path)
    if p.suffix == ".pyc" and p.parent.name == "__pycache__":
        return str(p.parent.parent / (p.name.split(".")[0] + ".py"))
    return path


class Recorder:
    """What a test module reads and whether it starts a process, seen by one audit hook that a process installs once
    (hooks cannot be removed, so a worker that runs many modules resets this one, never adds another)."""

    def __init__(self) -> None:
        """An empty record, with no hook installed yet."""
        self.root, self.reads, self.process, self.installed = Path("."), set(), [], False

    def hook(self, event: str, args: tuple) -> None:
        """The audit hook: note a file opened under the root and a process that may read the tree.

        Args:
            event: the audit event.
            args: the event's arguments.
        """
        if event == "open" and isinstance(args[0], (str, bytes, os.PathLike)):
            try:
                path = Path(os.fsdecode(args[0]))
                path = path if path.is_absolute() else Path.cwd() / path
                self.reads.add(Path(source_of(str(path))).resolve().relative_to(self.root).as_posix())
            except (ValueError, OSError):
                pass
        elif event in PROCESS_EVENTS and may_read_tree(event, args, self.root):
            self.process.append(event)

    def reset(self, top: str) -> None:
        """Start a fresh record for one module (the hook is installed on the first call only).

        Args:
            top: the top folder.
        """
        self.root, self.reads, self.process = Path(top).resolve(), set(), []
        if not self.installed:
            self.installed = True
            sys.addaudithook(self.hook)


RECORDER = Recorder()


def git_out(top: Path, *words: str) -> tuple[int, str]:
    """Run git in top and return (exit code, its output, trimmed).

    Args:
        top: the folder git runs in.
        words: git's arguments.

    Returns:
        (exit code, stdout, or the error text on failure).
    """
    p = subprocess.run(["git", "-C", str(top), *words], capture_output=True, text=True)
    return p.returncode, (p.stdout if p.returncode == 0 else p.stderr or p.stdout).strip()


class State(tuple):
    """(branch, head) as a plain pair, which also carries the local branches ({name: tip}) seen at the same time."""

    branches: Optional[dict[str, str]] = None


def local_branches(top: Path) -> Optional[dict[str, str]]:
    """The local branches of the repository at top.

    Args:
        top: the top folder.

    Returns:
        {branch name: tip commit}, or None when git cannot say.
    """
    code, out = git_out(top, "for-each-ref", "--format=%(refname:short) %(objectname)", "refs/heads")
    if code:
        return None
    return {line.rsplit(" ", 1)[0]: line.rsplit(" ", 1)[1] for line in out.splitlines() if " " in line}


def top_state(top: Path) -> Optional[tuple[Optional[str], str]]:
    """Where the repository at top stands: its branch (None when detached) and HEAD (and its local branches).

    Args:
        top: the top folder.

    Returns:
        (branch, head), or None when top is not the root of a git repository.
    """
    try:
        code, root = git_out(top, "rev-parse", "--show-toplevel")
        if code or Path(root).resolve() != Path(top).resolve():
            return None
        code, head = git_out(top, "rev-parse", "HEAD")
        _, branch = git_out(top, "symbolic-ref", "--short", "-q", "HEAD")
        if code:
            return None
        state = State((branch or None, head))
        state.branches = local_branches(top)
        return state
    except OSError:
        return None


def guard(top: Path, before: Optional[tuple[Optional[str], str]]) -> str:
    """Compare the top's branch and HEAD with before; put a switched branch back with a plain switch.

    Args:
        top: the top folder.
        before: top_state taken before the module (None: nothing to compare).

    Returns:
        "" when nothing moved, else a line naming the move (before -> after), and a failed switch back.
    """
    if before is None:
        return ""
    after = top_state(top)
    if after is None:
        return ""
    if after == before:
        return new_branches(top, before, after)

    def name(s: tuple[Optional[str], str]) -> str:
        return f"{s[0] or 'detached'} @ {s[1][:12]}"

    note = f"the test run moved the repository: {name(before)} -> {name(after)}"
    if after[0] != before[0]:  # a plain switch only, never a reset or a forced checkout
        words = ("switch", before[0]) if before[0] else ("switch", "--detach", before[1])
        code, out = git_out(top, *words)
        note += "; put back with git switch" if not code else f"; git switch back failed: {out}"
    return note + new_branches(top, before, top_state(top) or after)


def new_branches(top: Path, before: Any, after: Any) -> str:
    """Fail a module that left a new local branch: delete one whose tip an older branch holds, keep and name the rest.

    Args:
        top: the top folder.
        before: the state before the module (its branches are the older ones).
        after: the state after the module.

    Returns:
        "" when no branch is new, else the lines naming each new branch and what became of it.
    """
    old, now = getattr(before, "branches", None), getattr(after, "branches", None)
    if old is None or now is None:
        return ""
    lines = []
    for name in sorted(set(now) - set(old)):
        holder = next((o for o in old if o in now and not git_out(top, "merge-base", "--is-ancestor", now[name], now[o])[0]),
                      None)
        if holder is None:
            lines.append(f"a new branch {name} holds a commit no older branch holds: kept")
        elif name == after[0]:
            lines.append(f"a new branch {name} is checked out, so it was not deleted")
        else:
            code, out = git_out(top, "branch", "-D", name)
            lines.append(f"a new branch {name} (tip held by {holder}) was deleted" if not code
                         else f"a new branch {name} could not be deleted: {out}")
    return "".join(f"\n{line}" for line in lines)


def run_one(name: str, top: str) -> dict[str, Any]:
    """Run one test module in this process and say how it went, what it read and whether it started a process.

    Args:
        name: the module's dotted name.
        top: the top folder.

    Returns:
        {name, run, failures, errors, skipped, ok, seconds, output, reads, process}.
    """
    state = top_state(Path(top))
    RECORDER.reset(top)
    stream, started = io.StringIO(), time.monotonic()
    with contextlib.redirect_stdout(stream):
        suite = unittest.defaultTestLoader.loadTestsFromName(name)
        result = unittest.TextTestRunner(stream=stream, verbosity=1).run(suite)
    reads, process = sorted(RECORDER.reads), bool(RECORDER.process)
    row = {"name": name, "run": result.testsRun, "failures": len(result.failures), "errors": len(result.errors),
           "skipped": len(result.skipped), "ok": result.wasSuccessful(),
           "seconds": round(time.monotonic() - started, 1), "output": stream.getvalue(),
           "reads": reads, "process": process}
    moved = guard(Path(top), state)  # after the record is read, so git's own process is not counted
    if moved:
        row.update(errors=row["errors"] + 1, ok=False, output=row["output"] + "\n" + moved + "\n")
    return row


def worker(name: str, top: Path) -> dict[str, Any]:
    """Run one module in a fresh process (so what it reads is its own) and read its result.

    Args:
        name: the module's dotted name.
        top: the top folder, which is the process's folder and its only import root.

    Returns:
        The result of run_one; a module that cannot be run is one error.
    """
    env = {k: v for k, v in os.environ.items() if k not in LEAKS}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    # -c puts the folder of the process (the top) first on the import path, as the plain suite has it; running the file
    # by its path would put the folder of this file there instead.
    code = "import runpy, sys; sys.argv = sys.argv[1:]; runpy.run_path(sys.argv[0], run_name='__main__')"
    p = subprocess.run([sys.executable, "-B", "-c", code, str(Path(__file__).resolve()), "--worker", name, "--top",
                        str(top)], cwd=top, env=env, capture_output=True, text=True)
    try:
        return json.loads(p.stdout.strip().splitlines()[-1])
    except (IndexError, ValueError):
        return {"name": name, "run": 0, "failures": 0, "errors": 1, "skipped": 0, "ok": False, "seconds": 0,
                "output": p.stdout + p.stderr, "reads": [], "process": False}


def relative(path: str, top: Path) -> str:
    """A changed file as a path under top (a relative one is read from the current folder).

    Args:
        path: the path as given.
        top: the top folder.

    Returns:
        The posix path under top, or the path as given when it is outside.
    """
    p = Path(path)
    p = (p if p.is_absolute() else Path.cwd() / p).resolve()
    try:
        return p.relative_to(top).as_posix()
    except ValueError:
        return Path(path).as_posix()


def pick(names: list[str], known: dict[str, Any], changed: set[str]) -> list[str]:
    """The modules a change touches: one that read a changed file, one that starts a process, one the map lacks.

    Args:
        names: every test module.
        known: the map, {module: {reads, process}}.
        changed: the changed files, under top.

    Returns:
        The picked modules, in order.
    """
    picked = []
    for name in names:
        seen = known.get(name)
        if seen is None or seen.get("process") or changed & set(seen.get("reads", [])):
            picked.append(name)
    return picked


def summary(results: list[dict[str, Any]], seconds: float, jobs: int) -> tuple[str, bool]:
    """The run's last lines, as unittest prints them, and whether it is green.

    Args:
        results: one result per module.
        seconds: the run's wall time.
        jobs: the workers.

    Returns:
        (the text, True when every module passed).
    """
    total = {k: sum(r[k] for r in results) for k in ("run", "failures", "errors", "skipped")}
    ok = all(r["ok"] for r in results)
    noun = "test" if total["run"] == 1 else "tests"
    lines = ["-" * 70, f"Ran {total['run']} {noun} in {seconds:.3f}s on {jobs} workers ({len(results)} modules)", ""]
    skipped = f"skipped={total['skipped']}" if total["skipped"] else ""
    if ok:
        lines.append(f"OK ({skipped})" if skipped else "OK")
    else:
        parts = [f"failures={total['failures']}" if total["failures"] else "",
                 f"errors={total['errors']}" if total["errors"] else "", skipped]
        lines.append(f"FAILED ({', '.join(p for p in parts if p)})")
    return "\n".join(lines), ok


def load(path: Path) -> dict[str, Any]:
    """The map kept by an earlier run (empty when there is none or it cannot be read).

    Args:
        path: the map file.

    Returns:
        {module: {reads, process}}.
    """
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data.get("modules", {}) if isinstance(data, dict) else {}


def keep(map_path: Path, names: list[str], results: list[dict[str, Any]], known: Optional[dict[str, Any]] = None) -> None:
    """Merge what the run saw into the map and write it: a module not run keeps its entry, one run gets its new reads.

    Args:
        map_path: the map file.
        names: every test module (one that is gone leaves the map).
        results: one result per module run (name, reads, process).
        known: the map as it was read (None: read it now).
    """
    known = load(map_path) if known is None else known
    for r in results:
        known[r["name"]] = {"reads": r["reads"], "process": r["process"]}
    known = {n: known[n] for n in names if n in known}
    try:
        map_path.write_text(json.dumps({"modules": known}, indent=1, sort_keys=True), encoding="utf-8")
    except OSError as e:
        print(f"Could not keep the map: {e}", file=sys.stderr)


def main(argv: Optional[list[str]] = None) -> int:
    """Run the test modules a change touches (all with --full or with no map) and print one summary.

    Args:
        argv: the command's words after the program (None: sys.argv[1:]).

    Returns:
        0 when every test passed, else 1.
    """
    parser = argparse.ArgumentParser(description="Run only the test modules a change touches, on all cores.")
    parser.add_argument("-j", "--jobs", type=int, default=os.cpu_count() or 1)
    parser.add_argument("--top", default=str(TOP))
    parser.add_argument("--start", default=None, help="the folder of the tests (default: <top>/harness/tests)")
    parser.add_argument("--map", default=None, help="the map file (default: <top>/.fast-map.json)")
    parser.add_argument("--changed", nargs="*", default=None, help="the changed files")
    parser.add_argument("--worker", default=None, help="(inside) run this one module and print its result as JSON")
    parser.add_argument("--full", action="store_true", help="run every module")
    args = parser.parse_args(argv)
    top = Path(args.top).resolve()
    if args.worker:
        print(json.dumps(run_one(args.worker, str(top))))
        return 0
    start = Path(args.start).resolve() if args.start else top / "harness" / "tests"
    map_path = Path(args.map) if args.map else top / ".fast-map.json"
    names, known, began = modules(start, top), load(map_path), time.monotonic()
    run = names
    if args.changed is not None and not args.full:
        run = pick(names, known, {relative(c, top) for c in args.changed})
        print(f"Picked {len(run)} of {len(names)} modules", flush=True)
    jobs = max(1, min(args.jobs, len(run) or 1))
    results = []
    if run:
        with ThreadPoolExecutor(jobs) as pool:
            for result in pool.map(lambda n: worker(n, top), run):
                results.append(result)
                if not result["ok"]:  # a failing module is shown whole, as unittest shows it
                    print(f"=== {result['name']} ===\n{result['output']}", flush=True)
    keep(map_path, names, results, known)
    text, ok = summary(results, time.monotonic() - began, jobs)
    print(text, flush=True)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
