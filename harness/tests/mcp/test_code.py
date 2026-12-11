"""code (mcp/tools/code.py): the tool where the model sends a short script. Its calls go through the action table, are judged
as run calls, and come back as one envelope."""
import unittest

from harness.mcp.actions.table import ActionTable
from harness.mcp.skills.library import Skills
from harness.mcp.tools.code import Code
from harness.mcp.tools.find import Find
from harness.mcp.tools.guide import Guide
from harness.mcp.tools.run import TOOL, Run
from harness.tests import tree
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


class Ledger:
    """A ledger port that keeps the skill loads and the spans it is told of."""

    def __init__(self):
        self.loads, self.spans = [], []

    def skill_load(self, session, name, how):
        self.loads.append((session(), name, how))

    def span(self, session, kind, status, name, detail):
        self.spans.append((kind, status, name))


def make(judge, skills=None, ledger=None):
    table = ActionTable()
    for action in (Look, Change, Broken):
        table.add(action)
    ports = {"judge": judge, "session": lambda: "s1", **({"plans": ledger} if ledger else {})}
    skills = skills or Skills("/no/such/folder")
    return Code(table, ports, Run(table, ports), Find(skills, table), Guide(skills, table, ports))


def skills_of(test, **named):
    """A library of skills {name: description}, each with a body that names itself."""
    return Skills(tree(test, {f"{n}/SKILL.md": f"---\nname: {n}\ndescription: {d}\n---\n# {n}\nThe body of {n}.\n"
                              for n, d in named.items()}))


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

    def test_s3_a_read_the_rules_ask_about_is_refused_in_a_script_and_does_not_send_the_model_to_run(self):
        """s3.hx.asks: no one can answer inside a script, so a question of the rules is a refusal whose words name no
        other tool."""
        asking = make(lambda event: Verdict(ASK, "", (Finding("x"),)))
        result = run(asking, "from hx import t_read\nt_read.look()", ["t_read"])
        self.assertTrue(result.is_error)
        self.assertIn("status: refused", result.text)
        self.assertIn("which a script cannot get", result.text)
        self.assertNotIn("run(", result.text)
        self.assertNotIn("with run", result.text)

    def test_s5_search_finds_a_function_without_running_anything(self):
        """s5.code.search: code(search=words) lists the functions that fit, with how to call them."""
        found = make(fine).call({"search": "thing"})
        self.assertFalse(found.is_error)
        self.assertIn("t_read.look(what?: string)  [read]", found.text)
        self.assertIn("t_write.change", found.text)

    def test_s2_search_finds_a_function_and_a_skill_in_one_search_and_says_how_to_read_the_skill(self):
        """s2.search.shared: functions first, then skills; the hint names code, not guide; no match says so."""
        tool = make(fine, skills_of(self, thing_notes="Notes on the thing", other="Nothing alike"))
        found = tool.call({"search": "thing"}).text
        self.assertLess(found.index("t_read.look"), found.index("thing_notes"))
        self.assertIn("thing_notes - Notes on the thing", found)
        self.assertIn("code(skill=name)", found)
        self.assertNotIn("guide(", found)
        self.assertNotIn("other", found)
        self.assertIn("thing_notes", make(fine, skills_of(self, thing_notes="Notes on the thing")).call({"search": "notes"}).text)
        self.assertIn("Nothing fits", tool.call({"search": "zzzz"}).text)

    def test_s2_code_with_skill_gives_the_text_and_records_one_load_for_the_session(self):
        """s2.search.skill: the skill's text; one load recorded by the guide tool; an unknown skill is an error."""
        ledger = Ledger()
        tool = make(fine, skills_of(self, thing_notes="Notes on the thing"), ledger)
        read = tool.call({"skill": "thing_notes"})
        self.assertFalse(read.is_error)
        self.assertIn("The body of thing_notes.", read.text)
        self.assertEqual(ledger.loads, [("s1", "thing_notes", "guide")])
        missing = tool.call({"skill": "nope"})
        self.assertTrue(missing.is_error)
        self.assertIn("No skill nope", missing.text)
        self.assertEqual(len(ledger.loads), 1)

    def test_s2_code_with_block_lists_its_functions_by_group_and_an_unknown_block_names_the_known_ones(self):
        """s2.search.block: the block's functions as the script calls them; an unknown block is an error."""
        listed = make(fine).call({"block": "t"})
        self.assertFalse(listed.is_error)
        self.assertIn("t_read.look(what?: string)  [read]", listed.text)
        self.assertIn("t_write.change", listed.text)
        unknown = make(fine).call({"block": "nope"})
        self.assertTrue(unknown.is_error)
        self.assertIn("No block nope", unknown.text)
        self.assertIn("t", unknown.text)


if __name__ == "__main__":
    unittest.main()
