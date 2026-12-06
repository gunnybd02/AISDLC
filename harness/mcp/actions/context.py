"""context: repository maps kept in a context folder outside every repository (utils/context/semantic.py). The folder
is given by path (else the HARNESS_CONTEXT setting) on the machine the agent works on; the block fetches nothing and
is tied to no repository: the repository is the one named (a clone's folder or a URL), else the plan's root, else the
server's folder. Two layers: the semantic one (does, why, ac) from the map, the code one (importers, the tests a
change reaches) computed from the clone (utils/context/codemap.py); feature and impact give both, in the lines
utils/context/layers.py owns."""
from __future__ import annotations

import os
from typing import Any

from harness.utils.context import backfill, semantic, situation, sketch, sync
from harness.utils.context.layers import code_lines, full_name, meaning, some
from harness.utils.contracts import ActionContext, ActionError, McpAction, READ, WRITE
from harness.utils.plan import grants, home
from harness.utils.plan.verify import MAIN, changed_files

ACTIONS = [("context.now", "Now"), ("context.where", "Where"), ("context.map", "Map"), ("context.feature", "Feature"),
           ("context.impact", "Impact"), ("context.sync", "Sync"), ("context.note", "Note")]
PATH ={"type": "string", "description": "the context folder on this machine; else the HARNESS_CONTEXT setting"}
REPO = {"type": "string", "description": "a clone's folder or a repository URL; else the plan's root"}


def target(ctx: ActionContext, args: dict[str, Any]) -> tuple[str, str]:
    """(URL, clone folder) of the repository asked: repo (a clone's folder or a URL), else the session's plan root,
    else the server's folder; the clone is "" when none is on this machine."""
    repo = str(args.get("repo") or "").strip()
    if repo and os.path.isdir(repo):
        return home.origin_of(repo), repo
    if repo:
        return repo, home.clone_of(repo) or ""
    sid = ctx.ports["session"]()
    ticket = ctx.ports["plans"].ticket(sid) if sid else None
    root = ((ticket or {}).get("plan") or {}).get("root") or os.getcwd()
    return home.origin_of(root), root


def ledger_behaviours(ctx: ActionContext) -> dict[str, Any]:
    """{id: behaviour} replayed from the ledger's pl_behaviors rows in the order written (the latest entry per id);
    {} when the plans port reads no rows."""
    rows = getattr(ctx.ports["plans"], "rows", None)
    if rows is None:
        return {}
    got = rows("SELECT op, id, entry FROM pl_behaviors ORDER BY rowid", [])
    return grants.replay([(r["op"], r["id"], r["entry"]) for r in got])


def mapped(ctx: ActionContext, args: dict[str, Any]) -> tuple[dict[str, Any], str, str]:
    """(the repository's map, its URL, its clone); ActionError says what to make when there is none."""
    url, clone = target(ctx, args)
    try:
        return semantic.repo_map(str(args.get("path") or ""), url), url, clone
    except semantic.ContextError as e:
        raise ActionError(str(e)) from None


class Feature(McpAction):
    """context.feature: both layers of one feature."""
    block, name, effect = "context", "feature", READ
    summary = ("Both layers of one feature: from the map its does, why, ac (the rules it keeps) and call; from the "
               "clone its code, tests, importers, the tests a change of it reaches and the verify line for them")
    args_schema = {"type": "object", "properties": {"name": {"type": "string"}, "path": PATH, "repo": REPO},
                   "required": ["name"]}
    needs = ("plans", "session")

    def run(self, ctx: ActionContext, args: dict[str, Any]) -> str:
        """Answer the meaning of the feature, then its code layer."""
        rmap, _, clone = mapped(ctx, args)
        entry = semantic.feature(rmap, str(args["name"]))
        if entry is None:
            raise ActionError(f"the map of {rmap['name']} has no one feature {args['name']} (module.feature, or a "
                              "short name only one module holds): run context where first")
        name = full_name(rmap, entry)
        code = semantic.listed(entry.get("code"))
        out = meaning(name, entry) + [f"  code: {semantic.paths(code, clone)}",
                                      f"  tests: {semantic.paths(semantic.listed(entry.get('tests')), clone)}"]
        if not clone:
            return "\n".join(out + ["Code layer: no clone of this repository here (give repo as its folder)"])
        return "\n".join(out + code_lines(clone, code))


class Impact(McpAction):
    """context.impact: what changed files reach, in both layers."""
    block, name, effect = "context", "impact", READ
    summary = ("What a change reaches: for the files given (else those changed on the branch against main) their "
               "importers, the tests a change reaches with the verify line that runs only those, and the features "
               "of the map they belong to with their ac (the rules the change may break)")
    args_schema = {"type": "object", "properties": {"files": {"type": "array", "items": {"type": "string"}},
                                                    "path": PATH, "repo": REPO}, "required": []}
    needs = ("plans", "session")

    def run(self, ctx: ActionContext, args: dict[str, Any]) -> str:
        """Answer the changed files, the code layer, then the features touched and their rules."""
        url, clone = target(ctx, args)
        if not clone or not os.path.isdir(clone):
            raise ActionError("impact needs the repository's clone on this machine: give repo as its folder")
        files = [str(f) for f in args.get("files") or []] or changed_files(clone, MAIN) or []
        if not files:
            raise ActionError(f"no file changed in {clone} against {MAIN}: name the files")
        out = [f"Impact of {len(files)} file(s) in {clone}: {some(files)}"] + code_lines(clone, files)
        try:
            rmap = semantic.repo_map(str(args.get("path") or ""), url)
        except semantic.ContextError as e:
            return "\n".join(out + [f"Features touched: no map ({e})"])
        touched = semantic.features_of(rmap, files)
        out.append(f"Features touched ({len(touched)}):" if touched else "Features touched: none in the map")
        for name, entry in touched:
            out += meaning(name, entry)
        return "\n".join(out)


class Now(McpAction):
    """context.now: where the agent stands and what next."""
    block, name, effect = "context", "now", READ
    summary = ("Where you stand and what next, in a few lines: the repository and branch, its map's modules, the "
               "session's plan and open step (the files it may change, the behaviours it owes, the last verify) and "
               "the next calls; with no context folder or map it still answers, and says how to get one")
    args_schema = {"type": "object", "properties": {"path": PATH, "repo": REPO}, "required": []}
    needs = ("plans", "session")

    def run(self, ctx: ActionContext, args: dict[str, Any]) -> str:
        """Answer the lines of now (utils/context/situation.py)."""
        url, clone = target(ctx, args)
        try:
            rmap, problem = semantic.repo_map(str(args.get("path") or ""), url), ""
        except semantic.ContextError as e:
            rmap, problem = None, str(e)
        port, sid = ctx.ports["plans"], ctx.ports["session"]()
        ticket = port.ticket(sid) if sid else None
        return "\n".join(situation.lines(situation.facts(port, ticket, url, clone, rmap, problem)))


class Map(McpAction):
    """context.map: a first draft of a repository's map in the context folder."""
    block, name, effect = "context", "map", WRITE
    summary = ("Draft a repository's map from its code into the context folder: <name>/semantic.yaml (each code "
               "folder a module, each code file a feature, its docstring's first line, its tests) and its repos.yaml "
               "row, only when it has no map; an existing map is never written over")
    args_schema = {"type": "object", "properties": {"path": PATH, "repo": REPO, "name": {"type": "string"}},
                   "required": []}
    needs = ("plans", "session")

    def run(self, ctx: ActionContext, args: dict[str, Any]) -> str:
        """Write the draft (utils/context/sketch.py) and say what it holds and what to do next."""
        url, clone = target(ctx, args)
        if not clone or not os.path.isdir(clone):
            raise ActionError("map needs the repository's clone on this machine: give repo as its folder")
        if not url:
            raise ActionError(f"{clone} has no origin URL: map names a repository by its URL")
        try:
            done = sketch.write(str(args.get("path") or ""), url, clone, args.get("name") or None)
        except semantic.ContextError as e:
            raise ActionError(str(e)) from None
        row = f" and its row in {semantic.REPOS}" if done["row"] else ""
        return (f"Drafted {done['file']}{row}: {done['modules']} modules, {done['features']} features. Correct its "
                "does lines (they come from docstrings only); then context where and context now answer from it.")


class Sync(McpAction):
    """context.sync: the map follows the code since its last checkpoint."""
    block, name, effect = "context", "sync", WRITE
    summary = ("Bring a repository's map up to the clone's HEAD from its last checkpoints.csv row: renamed files move "
               "their paths, new code files get a draft feature, a does equal to the old docstring follows the new, "
               "behaviours the call gives, whose test imports a touched file, add their rule to the feature's ac; names the touched "
               "features that still keep no ac, with the note call; adds a checkpoint row")
    args_schema = {"type": "object", "properties": {
        "path": PATH, "repo": REPO, "by": {"type": "string"},
        "registry": {"type": "boolean", "description": "true: fill empty ac from .claude/project/behaviors.json "
                                                       "at the commit"},
        "commit": {"type": "string", "description": "the commit the code is read at; else HEAD"},
        "behaviours": {"type": "array", "description": "behaviours {id, what, why, tests} to draft into ac and why",
                       "items": {"type": "object"}}}, "required": []}
    needs = ("plans", "session")

    def run(self, ctx: ActionContext, args: dict[str, Any]) -> str:
        """Sync the map (utils/context/sync.py) and say what moved, what was added and what still needs a note."""
        rmap, url, clone = mapped(ctx, args)
        if not clone or not os.path.isdir(clone):
            raise ActionError("sync needs the repository's clone on this machine: give repo as its folder")
        by = str(args.get("by") or ctx.ports["session"]() or "agent")
        try:
            done = sync.sync(rmap, clone, url, by, [b for b in args.get("behaviours") or [] if isinstance(b, dict)],
                             str(args.get("commit") or "HEAD"))
            drafted, said, counts = (backfill.fill(rmap, clone, url, done["commit"], by, ledger_behaviours(ctx))
                                     if args.get("registry") else ([], "", None))
        except semantic.ContextError as e:
            raise ActionError(str(e)) from None
        out = [f"Synced {done['file']} from {(done['since'] or 'the start')[:12]} to {done['commit'][:12]}: "
               f"{done['files']} file(s) read, {len(done['renamed'])} renamed, {len(done['added'])} feature(s) drafted."]
        got = {line.split(" <- ")[0] for line in drafted}
        out += backfill.capped([f"  moved: {old} -> {new}" for old, new in done["renamed"]])
        out += backfill.capped([f"  drafted: {name}" for name in done["added"]])
        out += backfill.capped([f"  ac added: {line}" for line in done["ac"] + drafted])
        out += backfill.capped([f'  no ac yet: {n}: run("context", "note", {{"name": "{n}", "why": "...", "ac": ["..."]}})'
                                for n in done["uncovered"] if n not in got])
        out += [f"  registry: {said}"] if said else []
        out += [f"  behaviours: {counts['file']} from the registry file, {counts['ledger']} from the ledger"] if counts else []
        return "\n".join(out)


class Note(McpAction):
    """context.note: write a feature's why and ac."""
    block, name, effect = "context", "note", WRITE
    summary = ("Set a feature's why (what it is for) and ac (the rules it keeps) in the repository's map; answers the "
               "old ones; clear [why, ac] empties those first; a name the map does not hold is refused")
    args_schema = {"type": "object", "properties": {"name": {"type": "string"}, "why": {"type": "string"},
                                                    "ac": {"type": "array", "items": {"type": "string"}},
                                                    "clear": {"type": "array", "items": {"type": "string"}},
                                                    "path": PATH, "repo": REPO}, "required": ["name"]}
    needs = ("plans", "session")

    def run(self, ctx: ActionContext, args: dict[str, Any]) -> str:
        """Write why and ac into the map and answer the old ones."""
        rmap, _, _ = mapped(ctx, args)
        ac = [str(a) for a in args.get("ac") or []]
        try:
            was_why, was_ac = semantic.note(rmap, str(args["name"]), str(args.get("why") or ""), ac,
                                            [str(c) for c in args.get("clear") or []])
        except semantic.ContextError as e:
            raise ActionError(str(e)) from None
        return "\n".join([f"Noted {args['name']} in {rmap['file']}.", f"  old why: {was_why or '(none)'}",
                          f"  old ac: {'; '.join(was_ac) or '(none)'}"])


class Where(McpAction):
    """context.where: where a module or feature of a repository lives, from its map."""
    block, name, effect = "context", "where", READ
    summary = ("Where a module or feature lives, from the repository's map in the context folder: its does line, "
               "path, code, tests and call, best match first; a file the clone no longer holds is marked gone")
    args_schema = {"type": "object", "properties": {"words": {"type": "string"}, "path": PATH, "repo": REPO},
                   "required": ["words"]}
    needs = ("plans", "session")

    def run(self, ctx: ActionContext, args: dict[str, Any]) -> str:
        """Answer the matching modules and features of the repository's map."""
        rmap, url, clone = mapped(ctx, args)
        head = f"{rmap['name']} ({url}), map {rmap['file']}:"
        return "\n".join([head] + semantic.where(rmap, args["words"], clone))
