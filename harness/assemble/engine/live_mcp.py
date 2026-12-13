"""The MCP server that follows the release in force without a restart (docs: blue/green release). Before each line it
reads state/live/current; a release it does not run yet is checked first by that release's own doctor (in a process of
its own: loader, names, argument types, ports, effects, rules, nets) and only a clean one is swapped in: the harness
modules are dropped and imported again from the new release. A release that fails the check is never taken (the one in
force goes on answering) and is not checked again. Run without boot (no HARNESS_CODE), it serves the work tree as is."""
from __future__ import annotations

import importlib
import json
import os
import subprocess
import sys
from collections.abc import Iterable
from pathlib import Path
from typing import TYPE_CHECKING, Any, TextIO

from harness.assemble.engine.build import CODE_ENV
from harness.utils.gateway.release import current, entry_of, read_live, release_dir

if TYPE_CHECKING:
    from harness.assemble.engine.wire_mcp import McpServer

CHECK_TIMEOUT = 120
OWED = "owed"  # in state/live: a tool list change the client was not told (its cache was warm): the sha it holds
ANNOUNCE = "announce"  # in state/live: a notice to send: read the tool list again (a value that changes each time)


def healthy(home: str | Path, code: str | Path) -> bool:
    """Whether the release's own doctor finds no problem, for the home.

    Args:
        home: the home, the .claude folder (HARNESS_HOME of the doctor).
        code: the release folder whose doctor runs (HARNESS_CODE).

    Returns:
        True when its doctor exits 0 within CHECK_TIMEOUT seconds.
    """
    env = {**os.environ, "HARNESS_HOME": str(home), CODE_ENV: str(code)}
    try:
        p = subprocess.run([sys.executable, str(entry_of(code, "doctor"))], env=env, capture_output=True,
                           timeout=CHECK_TIMEOUT, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return p.returncode == 0


def listing_of(server: McpServer) -> list[dict[str, Any]] | None:
    """The tools a server lists, or None for a server of an older release that cannot say.

    Args:
        server: the MCP server in force.

    Returns:
        Its tool listing, name by name; None when the server has no listing.
    """
    listing = getattr(server, "listing", None)
    return listing() if callable(listing) else None


def release_listing(home: str | Path, code: str | Path) -> list[dict[str, Any]] | None:
    """The tool listing a release's own MCP server gives (tools/list), asked in a process of its own.

    Args:
        home: the home, the .claude folder (HARNESS_HOME of the server).
        code: the release folder whose server is asked.

    Returns:
        The tools as tools/list shows them; None when the release is gone, does not answer or answers wrongly.
    """
    env = {k: v for k, v in os.environ.items() if k != CODE_ENV}
    env["HARNESS_HOME"] = str(home)
    request = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}) + "\n"
    try:
        done = subprocess.run([sys.executable, str(entry_of(code, "mcp_server"))], input=request.encode("utf-8"), env=env,
                              capture_output=True, timeout=CHECK_TIMEOUT)
        tools = json.loads(done.stdout.decode("utf-8").splitlines()[0])["result"]["tools"]
    except (OSError, subprocess.TimeoutExpired, ValueError, KeyError, IndexError, TypeError):
        return None
    return tools if isinstance(tools, list) else None


def load(home: str | Path, code: str | Path) -> McpServer:
    """The MCP server of the code folder, imported afresh: every harness module is dropped and read again from it.

    Args:
        home: the home, the .claude folder the server serves.
        code: the release folder whose code is imported (it becomes HARNESS_CODE).

    Returns:
        The new release's server (wire_mcp.build_server).
    """
    old = os.environ.get(CODE_ENV)
    for name in [m for m in sys.modules if m == "harness" or m.startswith("harness.")]:
        del sys.modules[name]
    sys.path[:] = [p for p in sys.path if p != old]
    sys.path.insert(0, str(code))
    os.environ[CODE_ENV] = str(code)
    return importlib.import_module("harness.assemble.engine.wire_mcp").build_server(home)


def serve_live(instream: Iterable[str], outstream: TextIO, home: str | Path) -> None:
    """Serve each line with the release in force, swapping in a newer release once its doctor is clean.

    Args:
        instream: the JSON-RPC lines in.
        outstream: where the answers go.
        home: the home, the .claude folder.
    """
    home = Path(home)
    live = bool(os.environ.get(CODE_ENV))  # started by the anchor: it follows the releases
    from harness.assemble.engine.wire_mcp import build_server
    server, running, refused = build_server(home), current(home) if live else None, set()
    told = read_live(home, ANNOUNCE)  # the notice this process has seen already: a new process starts with it
    for line in instream:
        sha = current(home) if live else None
        if sha and sha != running and sha not in refused:
            code = release_dir(home, sha)
            if healthy(home, code):
                before = listing_of(server)
                server, running = load(home, code), sha
                # a client asks for the list once: tell it, unless the turn kept the change back (owed) while its cache is warm
                if before is not None and before != listing_of(server) and not read_live(home, OWED):
                    outstream.write(server.list_changed_line())
                    outstream.flush()
            else:
                refused.add(sha)
        notice = read_live(home, ANNOUNCE) if live else ""
        if notice and notice != told:  # a turn with a cold cache says the owed change is to be read now
            told = notice
            outstream.write(server.list_changed_line())
            outstream.flush()
        server.serve_line(line, outstream)
