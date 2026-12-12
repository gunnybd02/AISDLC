"""Parallel: the whole suite on several workers, so a full verify takes about a minute, not six. Every test module of
harness/tests is run (the same tests as `python3 -m unittest discover -s harness/tests -t .`), each in one
worker of a pool, the longest files first; one summary is printed, and the exit code is 1 when any test fails or errs.
Tests already run in their own temporary folders, so modules run side by side; CI keeps the plain serial run.

Run it from the repository root: python3 harness/tests/parallel.py [-j N] [--tier T] (N: the workers, the cores by
default; T: tiers, comma list of unit, seam, flow, guard; a module says TIER = "..." or takes its folder's tier;
no --tier runs all)."""
from __future__ import annotations

import argparse
import io
import multiprocessing
import os
import re
import sys
import time
import unittest
from collections.abc import Collection
from pathlib import Path
from typing import Any, Optional

TOP = Path(__file__).resolve().parents[2]  # the repository root: the folder the harness package sits in
START = Path(__file__).resolve().parent  # harness/tests


TIERS = ("unit", "seam", "flow", "guard")  # unit: one part alone; seam: where two parts meet; flow: a whole path; guard: the tree's rules
FOLDER_TIER = {"nets": "guard", "e2e": "seam", "features": "seam"}  # the tier of a module with no TIER line; any other folder is unit
TIER_LINE = re.compile(r'^TIER = "(\w+)"[ \t]*$', re.M)


def tier_of(path: Path, start: Path) -> str:
    """The tier of a test module: its own line TIER = "<name>", else the tier of its folder under start.

    Args:
        path: the test file.
        start: the folder the tests are found in.

    Returns:
        The tier's name (a TIER line is returned as written, so a wrong one is found by the tests of the tiers).
    """
    marked = TIER_LINE.search(path.read_text(encoding="utf-8", errors="replace"))
    if marked:
        return marked.group(1)
    parts = path.relative_to(start).parts
    return FOLDER_TIER.get(parts[0], "unit") if len(parts) > 1 else "unit"


def modules(start: Path, top: Path, tiers: Optional[Collection[str]] = None) -> list[str]:
    """The dotted names of the test modules under start (test_*.py in packages), the largest files first.

    Args:
        start: the folder the tests are found in.
        top: the folder the dotted names start from.
        tiers: only the modules of these tiers (None: every module).

    Returns:
        The module names.
    """
    files = sorted(start.rglob("test_*.py"), key=lambda p: (-p.stat().st_size, str(p)))
    if tiers is not None:
        files = [p for p in files if tier_of(p, start) in tiers]
    return [".".join(p.relative_to(top).with_suffix("").parts) for p in files]


TOP_DIR = TOP  # the top folder this worker reads relative to (set by prepare)


def prepare(top: str) -> None:
    """A worker's start: the top folder first on the import path, as unittest's -t gives it.

    Args:
        top: the top folder.
    """
    global TOP_DIR
    TOP_DIR = Path(top)
    if top not in sys.path:
        sys.path.insert(0, top)


def fast():
    """The fast module (it holds the reads recorder and the map), imported from this repository even when the tests run
    on another top folder.

    Returns:
        The module harness.utils.plan.fast.
    """
    if str(TOP) not in sys.path:
        sys.path.append(str(TOP))
    import harness.utils.plan.fast as module
    return module


def default_map(top: Path) -> Optional[str]:
    """The map verify keeps for top: in the clone's own folder; None when top is in no repository (the map would land
    in the work tree).

    Args:
        top: the top folder.

    Returns:
        The map path, or None.
    """
    fast()  # puts this repository on the import path
    from harness.utils.plan.verify import map_path
    path = Path(map_path(top))
    return None if path.parent.resolve() == top.resolve() else str(path)


def run_one(name: str) -> dict[str, Any]:
    """Run one test module and say how it went.

    Args:
        name: the module's dotted name.

    Returns:
        {name, run, failures, errors, skipped, ok, seconds, output}; a module that does not import is one error.
    """
    RECORDER = fast().RECORDER
    state = fast().top_state(TOP_DIR)
    RECORDER.reset(str(TOP_DIR))
    stream, started = io.StringIO(), time.monotonic()
    suite = unittest.defaultTestLoader.loadTestsFromName(name)
    result = unittest.TextTestRunner(stream=stream, verbosity=1).run(suite)
    reads, process = sorted(RECORDER.reads), bool(RECORDER.process)
    row = {"name": name, "run": result.testsRun, "failures": len(result.failures), "errors": len(result.errors),
           "skipped": len(result.skipped), "ok": result.wasSuccessful(),
           "seconds": round(time.monotonic() - started, 1), "output": stream.getvalue(),
           "reads": reads, "process": process, "moved": False}
    moved = fast().guard(TOP_DIR, state)  # after the record is read, so git's own process is not counted
    if moved:
        row.update(errors=row["errors"] + 1, ok=False, output=row["output"] + "\n" + moved + "\n", moved=True)
    return row


def again_alone(results: list[dict[str, Any]]) -> list[str]:
    """Run each module the guard flagged in the pool again, alone and after the pool; its alone result replaces its pool
    result. A module that moves nothing alone is cleared (it passes if its tests pass); one that moves the repository
    again fails, and its output names the move.

    Args:
        results: one result per module (run_one); flagged rows are replaced in place.

    Returns:
        The names of the modules cleared.
    """
    cleared = []
    for i, row in enumerate(results):
        if not row.get("moved"):
            continue
        alone = run_one(row["name"])
        alone["alone"] = True
        if not alone["moved"]:
            cleared.append(row["name"])
        results[i] = alone
    return cleared


def summary(results: list[dict[str, Any]], seconds: float, jobs: int) -> tuple[str, bool]:
    """The run's last lines, as unittest prints them, and whether it is green.

    Args:
        results: one result per module (run_one).
        seconds: the run's wall time.
        jobs: the workers.

    Returns:
        (the text, True when every module passed).
    """
    total = {k: sum(r[k] for r in results) for k in ("run", "failures", "errors", "skipped")}
    ok = all(r["ok"] for r in results)
    slow = sorted(results, key=lambda r: -r["seconds"])[:3]
    lines = [f"Slowest modules: " + ", ".join(f"{r['name']} {r['seconds']}s" for r in slow),
             "-" * 70, f"Ran {total['run']} tests in {seconds:.3f}s on {jobs} workers ({len(results)} modules)", ""]
    skipped = f"skipped={total['skipped']}" if total["skipped"] else ""
    if ok:
        lines.append(f"OK ({skipped})" if skipped else "OK")
    else:
        parts = [f"failures={total['failures']}" if total["failures"] else "",
                 f"errors={total['errors']}" if total["errors"] else "", skipped]
        lines.append(f"FAILED ({', '.join(p for p in parts if p)})")
    return "\n".join(lines), ok


def main(argv: Optional[list[str]] = None) -> int:
    """Run every test module on a pool of workers and print one summary.

    Args:
        argv: the command's words after the program (None: sys.argv[1:]).

    Returns:
        0 when every test passed, else 1.
    """
    parser = argparse.ArgumentParser(description="Run the harness tests on several workers.")
    parser.add_argument("-j", "--jobs", type=int, default=os.cpu_count() or 1)
    parser.add_argument("--top", default=str(TOP))
    parser.add_argument("--start", default=str(START))
    parser.add_argument("--map", default=None, help="the fast map to keep (default: verify.map_path(top), in the clone's own folder)")
    parser.add_argument("--tier", default=",".join(TIERS),
                        help="the tiers to run, joined by commas (default: all of " + ", ".join(TIERS) + ")")
    args = parser.parse_args(argv)
    tiers = [t for t in args.tier.split(",") if t]
    unknown = [t for t in tiers if t not in TIERS]
    if unknown or not tiers:
        parser.error(f"--tier names {', '.join(unknown) or 'no tier'}: the tiers are {', '.join(TIERS)}")
    top, start = Path(args.top).resolve(), Path(args.start).resolve()
    sys.path[:] = [p for p in sys.path if Path(p or ".").resolve() != START]  # the tests folder is no top package
    prepare(str(top))
    names, began = modules(start, top, tiers), time.monotonic()
    jobs = max(1, min(args.jobs, len(names) or 1))
    method = "fork" if "fork" in multiprocessing.get_all_start_methods() else "spawn"
    results = []
    with multiprocessing.get_context(method).Pool(jobs, initializer=prepare, initargs=(str(top),)) as pool:
        for result in pool.imap_unordered(run_one, names):
            results.append(result)
            if not result["ok"]:  # a failing module is shown whole, as unittest shows it
                print(f"=== {result['name']} ===\n{result['output']}", flush=True)
    for name in again_alone(results):
        print(f"cleared: {name} moved the repository in the pool and moved nothing run alone", flush=True)
    for result in results:
        if result.get("alone") and not result["ok"]:
            print(f"=== {result['name']} (alone) ===\n{result['output']}", flush=True)
    map_path = args.map or default_map(top)
    if map_path and set(tiers) == set(TIERS):  # a run of some tiers knows only those modules: it never rewrites the map
        fast().keep(Path(map_path), names, results)
    text, ok = summary(results, time.monotonic() - began, jobs)
    print(text, flush=True)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
