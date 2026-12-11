"""h3.three-tools: the action table, the skill library, find, guide, run and the JSON-RPC server, each on its own."""
import io
import json
import unittest

from harness.mcp.actions.table import ActionTable, args_problem, signature
from harness.mcp.server.stdio import StdioServer
from harness.mcp.skills.library import SkillError, Skills
from harness.mcp.tools.find import Find
from harness.mcp.tools.guide import Guide
from harness.mcp.tools.run import Run
from harness.utils.contracts import McpAction
from harness.tests import tree

SKILL = "---\nname: {name}\ndescription: {about}\n---\n# {name}\nThe body of {name}.\n"


def library(test, **skills):
    return Skills(tree(test, {f"{n}/SKILL.md": SKILL.format(name=n, about=a) for n, a in skills.items()}))


class Echo(McpAction):
    block, name, summary = "health", "echo", "Say a word back"
    args_schema = {"type": "object", "properties": {"word": {"type": "string"}, "loud": {"type": "boolean"}},
                   "required": ["word"]}

    def run(self, ctx, args):
        return args["word"].upper() if args.get("loud") else args["word"]


def table():
    t = ActionTable()
    t.add(Echo)
    return t


class FindGuideRunTest(unittest.TestCase):
    def setUp(self):
        self.skills = library(self, plan="Present the plan before an edit", review="Review a change before commit")

    def test_find_ranks_skills_and_blocks_by_the_words_of_the_request(self):
        out = Find(self.skills, table()).call({"query": "plan an edit"}).text
        self.assertTrue(out.startswith("[skills] plan"))
        self.assertNotIn("review", out.split("\n")[0])
        self.assertIn("[mcp] health", Find(self.skills, table()).call({"query": "health"}).text)

    def test_find_narrows_by_mode_and_says_when_nothing_fits(self):
        self.assertNotIn("[mcp]", Find(self.skills, table()).call({"query": "health plan", "mode": "skills"}).text)
        self.assertTrue(Find(self.skills, table()).call({"query": "zzz"}).text.startswith("Nothing fits"))

    def test_guide_reads_a_skill_a_block_or_one_action(self):
        guide = Guide(self.skills, table())
        self.assertIn("The body of plan.", guide.call({"name": "plan", "mode": "skills"}).text)
        self.assertIn("echo(word: string, loud?: boolean)", guide.call({"name": "health", "mode": "mcp"}).text)
        self.assertIn("Say a word back", guide.call({"name": "health", "mode": "mcp", "topic": "echo"}).text)
        self.assertTrue(guide.call({"name": "nothing", "mode": "skills"}).is_error)

    def test_run_calls_only_an_action_of_the_table_with_right_arguments(self):
        run = Run(table(), {})
        self.assertEqual(run.call({"block": "health", "action": "echo", "args": {"word": "hi", "loud": True}}).text, "HI")
        for args in ({"block": "health", "action": "rm"}, {"block": "x", "action": "echo"},
                     {"block": "health", "action": "echo", "args": {}}):
            with self.subTest(args=args):
                self.assertTrue(run.call(args).is_error)

    def test_s7_docs_fullreport_find_ranks_it_first_and_it_says_load_analyze_publish_and_tell(self):
        """s7.docs.fullreport (plan 229): a fresh session found no report skill by itself. find ranks fullreport first
        for a project report; the skill says the four steps (load until every copy is in, analyze, publish index.html
        only, tell the user); the report and work skills point to it."""
        from harness.tests import CODE_DIR
        lib = Skills(CODE_DIR / "harness" / "mcp" / "skill_docs")
        out = Find(lib, ActionTable()).call({"query": "make a project report", "mode": "skills"}).text
        self.assertTrue(out.startswith("[skills] fullreport"), out)
        text = " ".join(lib.get("fullreport").text.split())
        for part in ("## 1. Load the store", "report_write.load()", "until it says the memory holds every copy",
                     "## 2. Analyze", "report_write.analyze()", "`orch-probe/` and `.harness/`",
                     "seven core results", "## 3. Publish", "`index.html` only", "`assets/gate.js`",
                     "## 4. Tell the user", "in the user's language", "This session's own copies"):
            self.assertIn(part, text)
        for name in ("report", "work"):
            self.assertIn('code(skill="fullreport")', lib.get(name).text)

    def test_s3_job_code_form_the_job_skills_hold_no_call_of_the_old_form(self):
        """s3.job-code-form: context, fullreport, lookback, report and secret write no run, guide or find call."""
        import re

        from harness.tests import CODE_DIR
        lib = Skills(CODE_DIR / "harness" / "mcp" / "skill_docs")
        old = re.compile(r"""\b(?:run|guide|find)\(\s*["']""")
        for name in ("context", "fullreport", "lookback", "report", "secret"):
            with self.subTest(skill=name):
                self.assertEqual(old.findall(lib.get(name).text), [])


if __name__ == "__main__":
    unittest.main()
