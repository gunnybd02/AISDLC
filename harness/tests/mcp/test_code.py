"""code (mcp/tools/code.py): the tool where the model sends a short script. Its calls go through the action table, are judged
as run calls, and come back as one envelope."""
import unittest

from harness.mcp.actions.table import ActionTable
from harness.mcp.tools.code import Code
from harness.mcp.tools.run import TOOL, Run
from harness.utils.contracts import ALLOW, ASK, READ, REFUSE, WRITE, ActionError, Finding, McpAction, Verdict


class Quiet(McpAction):
    args_schema = {"type": "object", "properties": {"what": {"type": "string"}}, "required": []}


class Look(Quiet):
    block, name, summary = "t", "look", "Read the look of a thing"

    def run(self, ctx, args):
        return f"look {args.get('what', '')}"


class Change(Quiet):
    block, name, summary, effect = "t", "change", "Change a thing", WRITE
    ran = []

    def run(self, ctx, args):
        Change.ran.append(args)
        return "changed"


class Broken(Quiet):
    block, name, summary = "t", "broken", "Always fails"

    def run(self, ctx, args):
        raise ActionError("not this")


def make(judge):
    table = ActionTable()
    for action in (Look, Change, Broken):
        table.add(action)
    ports = {"judge": judge, "session": lambda: "s1"}
    return Code(table, ports, Run(table, ports))


def fine(event):
    return Verdict(ALLOW, "", (Finding("action.t.change"),)) if event.input.get("effect") == WRITE else Verdict(ALLOW)


def run(tool, code, groups):
    return tool.call({"code": code, "groups": groups})


class CodeTest(unittest.TestCase):
    def setUp(self):
        Change.ran.clear()

    def test_s5_a_script_of_several_calls_returns_only_what_it_prints_in_one_envelope(self):
        """s5.code.compose: two reads and a filter in one call; one envelope with status, output and calls."""
        script = ("from hx import t_read\na = t_read.look(what='a')\nb = t_read.look(what='b')\n"
                  "print([x for x in (a, b) if 'b' in x])")
        result = run(make(fine), script, ["t_read"])
        self.assertFalse(result.is_error)
        self.assertEqual(result.text, "status: ok\noutput:\n  ['look b']\ncalls: t_read 2")

    def test_s5_a_write_no_rule_allows_is_refused_with_why_and_fix_and_the_script_stops(self):
        """s5.code.judged: the judge sees each call as a run call (reads too); a refused write stops the script and runs
        nothing; an action's own error is an exception the script may catch."""
        events = []

        def judge(event):
            events.append(event)
            return Verdict(REFUSE, "rules say no", (Finding("x"),)) if event.input.get("action") == "change" else Verdict(ALLOW)
        script = ("from hx import t_read, t_write\nprint(t_read.look(what='a'))\nt_write.change()\nprint('after')")
        result = run(make(judge), script, ["t_read", "t_write"])
        self.assertTrue(result.is_error)
        self.assertIn("status: refused", result.text)
        self.assertIn("t_write.change", result.text)
        self.assertIn("rules say no", result.text)
        self.assertIn("fix:", result.text)
        self.assertNotIn("after", result.text)
        self.assertEqual(Change.ran, [])
        self.assertEqual([(e.tool, e.input["block"], e.input["action"], e.input["effect"]) for e in events],
                         [(TOOL, "t", "look", READ), (TOOL, "t", "change", WRITE)])
        self.assertEqual(events[0].input["args"], {"what": "a"})
        asked = run(make(lambda e: Verdict(ASK, "the user must say", (Finding("x"),))), "from hx import t_read\nt_read.look()", ["t_read"])
        self.assertIn("status: refused", asked.text)  # a read the rules ask about: no one to ask inside a script
        allowed = run(make(fine), "from hx import t_write\nprint(t_write.change())", ["t_write"])
        self.assertIn("changed", allowed.text)
        self.assertEqual(len(Change.ran), 1)
        caught = run(make(fine), "from hx import t_read\ntry:\n    t_read.broken()\nexcept Exception as e:\n    print('caught', e)", ["t_read"])
        self.assertIn("caught not this", caught.text)

    def test_s5_a_script_that_does_not_match_its_declaration_is_refused_before_it_runs(self):
        """s5.code.refuses: no groups, an unknown group and a call outside the declaration are refused with why and fix; a
        syntax error and a slow script are errors; a caller no lane runs for is an error."""
        tool = make(fine)
        for code, groups, cause in (("print(1)", [], "declares no group"), ("print(1)", ["nope"], "no group nope"),
                                    ("from hx import t_write\nt_write.change()", ["t_read"], "did not declare")):
            result = run(tool, code, groups)
            self.assertTrue(result.is_error, code)
            self.assertIn("status: refused", result.text)
            self.assertIn(cause, result.text)
        self.assertEqual(Change.ran, [])
        self.assertIn("status: error", run(tool, "print(1", ["t_read"]).text)
        ghost = tool.call({"code": "print(1)", "groups": ["t_read"], "caller": {"lane": "ghost"}})
        self.assertTrue(ghost.is_error)
        self.assertIn("ghost", ghost.text)

    def test_s5_search_finds_a_function_without_running_anything(self):
        """s5.code.search: code(search=words) lists the functions that fit, with how to call them."""
        found = make(fine).call({"search": "thing"})
        self.assertFalse(found.is_error)
        self.assertIn("t_read.look(what?: string)  [read]", found.text)
        self.assertIn("t_write.change", found.text)


if __name__ == "__main__":
    unittest.main()
