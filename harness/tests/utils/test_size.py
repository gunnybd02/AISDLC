"""Step size (harness/utils/plan/size.py): a step over SIZE code files gets one note in the plan's answer; tests and
files that are not code are not counted; the plan is never refused for its size."""
import unittest

from harness.mcp.actions import plan as plan_actions
from harness.utils.plan import desk, size

BIG = [f"src/part{k}.py" for k in range(size.SIZE + 1)]  # one more code file than the size
SMALL = [f"lib/part{k}.py" for k in range(size.SIZE)]
OTHER = ["tests/test_a.py", "src/test_b.py", "README.md", "config.json"]  # tests and files that are not code


class SizeTest(unittest.TestCase):
    def test_s4_plan_step_size_a_step_over_the_size_gets_one_note(self):
        """s4.plan.step-size: a step with more than SIZE code files gets one note naming it and its count; a step at the
        size, and the tests and non-code files of a step, are not counted; the plan answer carries the note and the
        form call all the same."""
        items = desk.normalize(desk.clean({
            "title": "Split the parser", "what": ["w"], "files": BIG + SMALL + OTHER, "tests": ["tests/test_a.py"],
            "steps": [{"commit": "Move the parser", "files": BIG + OTHER, "tests": ["tests/test_a.py"]},
                      {"commit": "Use it", "files": SMALL + OTHER}]}))
        self.assertEqual(size.code_files({"files": BIG + OTHER}), BIG)
        notes = size.notes(items)
        self.assertEqual(notes, [f"Size: step 1 (Move the parser) changes {size.SIZE + 1} code files, more than "
                                 f"{size.SIZE}: a step is one concern; split it if it holds more than one (a note, "
                                 "never a refusal)."])
        self.assertEqual(size.notes({"title": "No steps", "files": BIG}), [])

        text = plan_actions.answer("head", items, "pd-x", 1)
        self.assertIn(notes[0], text)
        self.assertIn("AskUserQuestion", text)  # still the form: a note, never a refusal
        self.assertLess(text.index(notes[0]), text.index("AskUserQuestion"))


if __name__ == "__main__":
    unittest.main()
