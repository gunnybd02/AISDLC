"""The way skills write a call: the code form (group.function(...), code(skill=...), code(block=...)) is checked, and the
skills hold no call of the old form (run, guide, find)."""
import re
import unittest

from harness.mcp.skills.library import Skills
from harness.tests import CODE_DIR, tree

SKILL = "---\nname: {name}\ndescription: {about}\n---\n# {name}\nThe body of {name}.\n"
OLD = re.compile(r"""\b(?:run|guide|find)\(\s*["']|mcp__harness__run""")
DOCS = CODE_DIR / "harness" / "mcp" / "skill_docs"


class CodeFormTest(unittest.TestCase):
    def test_s1_code_form_a_skill_in_the_code_form_is_checked(self):
        """s1.code-form: a function, a group or a skill that is not there is named in the code form too."""
        body = ('from hx import plan_write; plan_write.step_done(message="x"); plan_write.gone(); code(skill="a"); '
                'code(skill="lost-one"); code(block="plan"); code(block="git"); <block>_read.<action>( is a frame')
        lib = Skills(tree(self, {"a/SKILL.md": SKILL.format(name="a", about="x") + body}))
        self.assertEqual(lib.stale(["plan.step_done", "plan.plan_show"]), [
            "skill a: names the action plan.gone, which is not there",
            "skill a: names the skill lost-one, which is not there",
            "skill a: names the block git, which is not there"])

    def test_s1_effect_a_function_called_through_the_group_of_the_other_effect_is_named(self):
        """s1.effect: a write function in a read group, and a read function in a write group, are named; None skips."""
        body = "plan_read.step_done(); plan_write.plan_show(); plan_write.step_done(); plan_read.plan_show()"
        lib = Skills(tree(self, {"a/SKILL.md": SKILL.format(name="a", about="x") + body}))
        actions, writes = ["plan.step_done", "plan.plan_show"], ["plan.step_done"]
        self.assertEqual(lib.stale(actions, writes), [
            "skill a: calls plan.step_done through plan_read, but it writes",
            "skill a: calls plan.plan_show through plan_write, but it reads"])
        self.assertEqual(lib.stale(actions), [])


class NoOldFormTest(unittest.TestCase):
    def skills(self, names: tuple) -> None:
        """Assert that each named skill of the real library holds no call of the old form."""
        lib = Skills(DOCS)
        for name in names:
            with self.subTest(skill=name):
                self.assertEqual(OLD.findall(lib.get(name).text), [])

    def test_s2_core_code_form_the_core_skills_hold_no_call_of_the_old_form(self):
        """s2.core-code-form: work, store, refused and harness-dev write no run, guide or find call."""
        self.skills(("work", "store", "refused", "harness-dev"))

    def test_s3_job_code_form_the_job_skills_hold_no_call_of_the_old_form(self):
        """s3.job-code-form: context, fullreport, lookback, report and secret write no run, guide or find call."""
        self.skills(("context", "fullreport", "lookback", "report", "secret"))

    def test_s4_orchestra_code_form_lanes_and_orchestrate_hold_no_call_of_the_old_form(self):
        """s4.orchestra-code-form: lanes and orchestrate write no run, guide or find call and no mcp__harness__run."""
        self.skills(("lanes", "orchestrate"))


if __name__ == "__main__":
    unittest.main()
