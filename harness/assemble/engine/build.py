"""The hook door harness/entry/hook.py calls: run_hook. It builds what it needs from the tree: the loader gives the items of
the blocks by name, select.py picks the pipeline by the session's plan, the pipeline names the translators and
detectors."""
from __future__ import annotations

import json
import os
import re
from dataclasses import replace
from pathlib import Path
from typing import Any, Optional

from harness.assemble.engine.loader import Item, Loader
from harness.assemble.engine.ports import LedgerPort, PlanState
from harness.assemble.engine.pipeline import PipelineBook
from harness.assemble.engine.runner import Act, Runner
from harness.assemble.engine.select import select
from harness.utils.contracts import Detector, Translator
from harness.utils.forge import fill
from harness.utils.gateway.release import anchor, home_of, work_code
from harness.utils.ledger.fetch import caught as copy_caught
from harness.utils.orchestra import lanes
from harness.utils.secret.vault import DOWNLOAD, caught
from harness.utils.sessions import follow
from harness.utils.shapes import ApprovedPlan

CLAUDE_DIR = home_of(Path(__file__).resolve().parents[3])
CODE_ENV = "HARNESS_CODE"  # the release a session runs (anchor.py); unset: the home's own code


def code_of(claude_dir: str | Path) -> Path:
    """The folder whose code runs for the home claude_dir: the release boot chose, or the home's work tree.

    Args:
        claude_dir: the home, the .claude folder (state, config).

    Returns:
        HARNESS_CODE when set (a release folder), else the work tree's code folder (release.work_code: the home, or
        the repository root when harness/ sits there).
    """
    return Path(os.environ[CODE_ENV]) if os.environ.get(CODE_ENV) else work_code(claude_dir)


def skill_docs(claude_dir: str | Path) -> Path:
    """The folder of the skill texts (<name>/SKILL.md) of the code that runs: part of a release, as its rules are.

    Args:
        claude_dir: the home, the .claude folder.

    Returns:
        harness/mcp/skill_docs of the code that runs (code_of).
    """
    return code_of(claude_dir) / "harness" / "mcp" / "skill_docs"


BASES = {"translator": Translator, "detector": Detector}
SHELL_HINT = (" (No mcp__harness__ tools in this session? The same from the shell: python3 \"{boot}\" cli tool run "
              "<block> <action> '<args as JSON>'; python3 \"{boot}\" cli tool guide <block> lists a block's actions.)")
NAMES_A_CALL = re.compile(r"run\('|\b[a-z]+_(?:read|write)\.[a-z_]+\(|\bcode\((?:skill|block|search)=")


class BuildError(ValueError):
    """The pipeline names something that is no translator or detector of any block."""


def pick(items: dict[str, Item], names: tuple[str, ...], kind: str) -> list[Any]:
    """An object of each named item, checked to be of the kind the pipeline needs and built on its base class.

    Args:
        items: the items of the blocks by name (items_of).
        names: the names the pipeline lists, in order.
        kind: translator or detector.

    Returns:
        A new object of each named class, in order: Translators or Detectors, as kind says.

    Raises:
        BuildError: a name is no item of that kind, or its class is not built on the kind's base class.
    """
    out = []
    for name in names:
        item = items.get(name)
        cls = Loader.resolve(item) if item is not None and item.kind == kind else None
        if not (isinstance(cls, type) and issubclass(cls, BASES[kind])):
            raise BuildError(f"the pipeline names {name}, which is no {kind} of any block")
        out.append(cls())
    return out


def items_of(claude_dir: str | Path) -> dict[str, Item]:
    """The items of the hooks, mcp and gear blocks of the code that runs, by name.

    Args:
        claude_dir: the home, the .claude folder.

    Returns:
        {item name: Item}.

    Raises:
        LoaderError: an index of a block is not a plain declaration.
    """
    return {i.name: i for i in Loader(code_of(claude_dir)).items()}


def build_runner(claude_dir: str | Path = CLAUDE_DIR, items: Optional[dict[str, Item]] = None,
                 plan: Optional[ApprovedPlan] = None) -> Runner:
    """The runner of the pipeline select.py picks for a session working under plan (None: no plan, the floor).

    Args:
        claude_dir: the home, the .claude folder (its ledger).
        items: the items by name, when the caller has them already; None reads them.
        plan: the plan in force in the session, or None.

    Returns:
        A Runner with the pipeline's translators and detectors, the decide of gear, PlanState and Act on the ledger.

    Raises:
        PipelineError: the floor or a pipeline of the plan's repos cannot be read.
        BuildError: the pipeline names something that is no translator or detector.
    """
    claude_dir = Path(claude_dir)
    items = items or items_of(claude_dir)
    code = code_of(claude_dir)
    own = plan.get("repos") if plan and isinstance(plan.get("repos"), dict) else {}
    mapped = {name: spec["pipeline"] for name, spec in own.items() if isinstance(spec, dict) and spec.get("pipeline")}
    pipeline = select(PipelineBook(code / "harness" / "assemble" / "pipelines"), plan, mapped)
    translators = pick(items, pipeline.translators, "translator")
    declared = pick(items, [n for n, i in items.items() if i.kind == "translator"], "translator")
    vocabulary = {fact for t in declared for fact in getattr(t, "VOCABULARY", ())}  # rules apply to every pipeline
    decide = Loader.resolve(items["decide"]).load(code, vocabulary=vocabulary)
    port = LedgerPort(claude_dir)
    banned = tuple((plan or {}).get("banned") or ())  # the floor bans no word yet; a plan adds its own
    return Runner(translators, pick(items, pipeline.detectors, "detector"), decide,
                  ports=[PlanState(port, banned=banned)], act=Act(port))


def with_hint(reason: str, claude_dir: str | Path) -> str:
    """A reason that names a call also says how to make it from the shell (engine/cli_tool.py).

    Args:
        reason: the reason of a verdict.
        claude_dir: the home, whose anchor the hint names.

    Returns:
        The reason, with the shell hint added when it names a call: <block>_read|write.<function>(, code(skill=...) or
        the older run('.
    """
    if not NAMES_A_CALL.search(reason):
        return reason
    return reason + SHELL_HINT.format(boot=anchor(claude_dir).as_posix())


def run_hook(text: str, claude_dir: str | Path = CLAUDE_DIR, waive: bool = False) -> str:
    """A hook payload in, Claude Code's answer out ("" when the call is allowed and there is nothing to say).

    Args:
        text: the hook's JSON payload as Claude Code sent it on stdin.
        claude_dir: the home, the .claude folder.
        waive: the guards are off: the call is recorded and passes (Runner.run).

    Returns:
        The JSON text for stdout, or "". The Drive download of the .env file secret.expect named is kept in the vault
        and is recorded and shown as its key names only (utils/secret/vault.caught, updatedMCPToolOutput). A call
        whose fill tag the harness may fill is judged as the kept call and answered with it as updatedInput; after
        it ran, the tag is used (utils/forge/fill.py). A call of a subagent bound to a lane is judged and recorded as
        the lane's session (utils/orchestra/lanes.routed), and its call of the run tool gets its caller as
        updatedInput (lanes.stamp); a caller the model wrote into another call is taken off. The caught download of a
        load (the sessions index, a copy sessions.resume named) also carries the load's next step, or its brief
        (utils/sessions/follow.after).
    """
    items = items_of(claude_dir)
    hook_io = Loader.resolve(items["hook_io"])
    port = LedgerPort(claude_dir)
    data = json.loads(text) if DOWNLOAD in text else None
    secret = caught(port.path.parent, data) if data is not None else None
    load = data is not None and not secret and follow.asked(port.path.parent, data)  # read before the catch drops it
    shown = (secret or copy_caught(port.path.parent, port.path, data)) if data is not None else None
    if shown is not None:
        text = json.dumps({**json.loads(text), "tool_response": shown}, ensure_ascii=False)
    found = filled(port, text)
    if found is not None:  # the kept call stands in for the short one: the gate judges it, the tool gets it
        text = json.dumps({**json.loads(text), "tool_input": found[1]}, ensure_ascii=False)
    event = lanes.routed(port, hook_io.read(text))  # a lane's call is the lane's
    sent = fill.complete(port, found[1])[0] if found is not None else {}  # the folder id and the file content
    outcome = build_runner(claude_dir, items, port.approved(event.session)).run(event, waive)
    verdict = replace(outcome.verdict, reason=with_hint(outcome.verdict.reason, claude_dir))
    if found is None and "harness-fill:" in text:  # a tag that may not be filled: say why beside the gate's reason
        why = fill.problem(port, event.session, event.tool, event.input)
        verdict = replace(verdict, reason=f"{verdict.reason} {why}".strip()) if why else verdict
    out = hook_io.write(event, verdict, outcome.notes)
    stamped = lanes.stamp(event) if found is None else None  # a lane's caller rides in its run call
    if found is not None and event.kind == "PreToolUse":
        out = hook_io.with_input(out, verdict, sent)
    elif stamped is not None:
        out = hook_io.with_input(out, verdict, stamped)
    elif found is not None and event.kind == "PostToolUse":
        fill.used(port, found[0])  # it ran: the tag is not filled again
    if load and shown is not None:  # a load's own download: its next step, or the brief, in the answer
        shown = follow.after(port, event.session, shown)
    return out if shown is None else hook_io.with_mcp_output(out, shown)


def filled(port: LedgerPort, text: str) -> Optional[tuple[str, dict[str, Any]]]:
    """The kept call a hook payload's fill tag stands for (utils/forge/fill.py), when the harness may fill it.

    Args:
        port: the ledger port.
        text: the hook's JSON payload.

    Returns:
        (the tag's code, the kept call); None when the payload holds no tag the harness may fill (a tag that may not
        be filled stays, and the gate refuses it: fill.unknown).
    """
    if "harness-fill:" not in text:
        return None
    payload = json.loads(text)
    return fill.resolve(port, str(payload.get("session_id") or ""), payload.get("tool_name"),
                        payload.get("tool_input"))
