"""code: the tool where the model sends a short Python script instead of one call at a time. The script imports groups of
hx (built from the action table), loops, filters and joins, and only what it prints comes back, as one envelope. Every call
it makes goes the road of a run call: the same arguments check, the same judge (reads too, with the same event the hook
sees), the same action. A refusal stops the script. Nothing here decides: the rules and the actions do."""
from __future__ import annotations

import os
from typing import TYPE_CHECKING, Any, Optional

from harness.mcp.server.tool import Result, Tool
from harness.mcp.tools.code_hx import NOTHING, Fn, describe, left_out, library, matches
from harness.mcp.tools.code_run import SECONDS, Denied, Failed, Outcome, execute
from harness.mcp.tools.code_scan import check
from harness.mcp.tools.envelope import render
from harness.mcp.tools.find import Find
from harness.mcp.tools.guide import Guide
from harness.mcp.tools.run import TOOL, Run
from harness.utils.contracts import READ, Event, asked, refused
from harness.utils.orchestra import lanes

if TYPE_CHECKING:
    from harness.mcp.actions.table import ActionTable


class Code(Tool):
    """The code tool: one script, its groups declared, one envelope back."""
    name = "code"
    description = ("Write a short Python script that calls the harness's functions and get what it prints, in one call: "
                   "code(code, groups). Import a group with `from hx import <group>` and call its functions with keyword "
                   "arguments; declare every group you use in groups. code(search=words) finds functions and skills and "
                   "shows how to use them; code(skill=name) reads a skill; code(block=name) lists a block's functions.")
    schema = {"type": "object", "properties": {
        "code": {"type": "string", "description": "the script"},
        "groups": {"type": "array", "items": {"type": "string"}, "description": "the groups it imports from hx"},
        "search": {"type": "string", "description": "words: list the functions and skills that fit, instead of running a script"},
        "skill": {"type": "string", "description": "a skill's name: its whole text"},
        "block": {"type": "string", "description": "a block's name: its functions by group, with signature and effect"},
        "caller": {"type": "object", "description": "set by the harness's hook for a lane's call; never by the model"}}}

    def __init__(self, table: ActionTable, ports: dict[str, Any], run: Run, find: Find, guide: Guide) -> None:
        """Keep the action table, the server's ports, the run tool whose road each call of a script takes, and the tools
        that rank and read the skills.

        Args:
            table: the actions the library is built from.
            ports: the server's ports by name (judge, session, plans...).
            run: the run tool; a script's call is answered by it, so a write meets the same judge.
            find: the find tool, which ranks the skills for a search.
            guide: the guide tool, which reads a skill and records the load.
        """
        self.table, self.ports, self.run, self.find, self.guide = table, ports, run, find, guide

    def call(self, args: dict[str, Any]) -> Result:
        """Run the script {code, groups} and answer its envelope; or answer {skill}, {block} or {search}. A caller the hook
        stamped (a lane's call) runs for the lane's session. A script leaves one span in the ledger."""
        try:
            ports = lanes.as_caller(self.ports, args.get("caller"))
        except lanes.LaneError as e:
            return Result(render("error", cause="exception", reason=str(e)), True)
        if args.get("skill"):
            return type(self.guide)(self.guide.skills, self.table, ports).call({"name": str(args["skill"]), "mode": "skills"})
        if args.get("block"):
            text = describe(library(self.table), left_out(self.table), str(args["block"]))
            return Result(text, text.startswith("No block "))
        if args.get("search"):
            return Result(self.search(str(args["search"])))
        result = self.script(args, ports)
        self.note(ports, "code", result.is_error, {k: v for k, v in args.items() if k != "caller"})
        return result

    def search(self, query: str) -> str:
        """The functions that fit the words, then the skills that fit, each skill with how to read it.

        Args:
            query: the words to look for.

        Returns:
            The functions (group, signature, effect, an example), then the skills ranked by find; NOTHING when none fits.
        """
        parts = [matches(library(self.table), query, left_out(self.table))]
        skills = [line.removeprefix("[skills] ") for line in self.find.call({"query": query, "mode": "skills"}).text.splitlines()
                  if line.startswith("[skills] ")]
        if skills:
            parts += ["skills (read one with code(skill=name)):", *(f"    {line}" for line in skills)]
        return "\n".join(p for p in parts if p) or NOTHING

    def script(self, args: dict[str, Any], ports: dict[str, Any]) -> Result:
        """The envelope of one script: refused by the scan before it runs, or what the sandbox made of it."""
        code, groups = args.get("code"), args.get("groups")
        if not isinstance(code, str) or not code.strip():
            return Result(render("refused", cause="exception", reason="code is a script, as text"), True)
        lib = library(self.table)
        declared = [g for g in groups if isinstance(g, str)] if isinstance(groups, list) else []
        problem = check(code, lib, declared)
        if problem:
            return Result(render("refused", cause=problem.cause, **problem.fields), True)
        out = execute(code, {g: list(lib[g]) for g in declared},
                      lambda group, name, given: self.make_call(lib[group][name], given, ports), SECONDS)
        return self.envelope(out)

    @staticmethod
    def envelope(out: Outcome) -> Result:
        """The answer for how the script ended."""
        if out.status == "refused":
            group, name, why = out.refused[0]
            return Result(render("refused", out.output, out.calls, "judged", call=f"{group}.{name}", reason=why), True)
        if out.status == "timeout":
            return Result(render("error", out.output, out.calls, "timeout", seconds=SECONDS), True)
        if out.status == "error":
            return Result(render("error", out.output, out.calls, "exception", reason=out.error), True)
        return Result(render("ok", out.output, out.calls))

    def make_call(self, fn: Fn, given: dict[str, Any], ports: dict[str, Any]) -> str:
        """One call of a script: judged as a run call, then answered by the run tool.

        Args:
            fn: the function called.
            given: its arguments.
            ports: the ports of the caller.

        Returns:
            The action's text.

        Raises:
            Denied: the rules refuse it, or ask for a word no one here can give.
            Failed: the action answered an error (the script may catch it).
        """
        reason = self.run.judge(fn.block, fn.name, given, ports) if fn.effect != READ else self.read_reason(fn, given, ports)
        if reason:
            raise Denied(reason)
        result = self.run.answer({"block": fn.block, "action": fn.name, "args": given}, ports)
        self.note(ports, f"{fn.block}.{fn.name}", result.is_error, given)
        if result.is_error:
            raise Failed(result.text)
        return result.text

    @staticmethod
    def read_reason(fn: Fn, given: dict[str, Any], ports: dict[str, Any]) -> str:
        """Why a read may not run, or "": the rules judge it as the hook judges a run call; a question is a refusal,
        since a script cannot ask the user."""
        judge, session = ports.get("judge"), ports.get("session")
        if judge is None:
            return ""
        event = Event("PreToolUse", TOOL, {"block": fn.block, "action": fn.name, "args": given, "effect": READ},
                      session() if callable(session) else "", os.getcwd())
        try:
            verdict = judge(event)
        except Exception as e:
            return f"the judge failed ({type(e).__name__}: {e}), so the call does not run"
        if refused(verdict) or asked(verdict):
            return verdict.reason or "the rules stop it; call it on its own with run, where the user can be asked"
        return ""

    @staticmethod
    def note(ports: dict[str, Any], name: str, error: bool, given: Optional[dict[str, Any]]) -> None:
        """Leave one span in the ledger for a call, with the names of its arguments and never their values."""
        ledger = ports.get("plans")
        if hasattr(ledger, "span"):
            ledger.span(ports.get("session"), "tool", "error" if error else "ok", name,
                        {"args": sorted(str(k) for k in given) if isinstance(given, dict) else []})
