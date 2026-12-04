"""The lane brief (plan 195, utils/orchestra/lanebrief.py): the prompt of the Agent call that starts a lane."""
import unittest

from harness.tests import tree
from harness.utils.context import layers
from harness.utils.orchestra import lanebrief

URL = "https://github.com/acme/shop"
MAP = """\
repo: https://github.com/acme/shop
modules:
  plan:
    features:
      step_done:
        does: ends a step
        why: every step is proven before it is kept
        ac: [a step with no test is refused]
        code: [src/plan/steps.py]
        tests: [tests/test_steps.py]
"""
CODE = {"src/plan/__init__.py": "", "src/plan/steps.py": "X = 1\n", "src/plan/ship.py": "from plan import steps\n",
        "tests/test_steps.py": "from plan import ship\n"}

CARD = {"name": "hello", "unit": "probe", "goal": "Add a hello module", "ac": ["hello('Ann') is 'Hello, Ann'",
                                                                              "an empty name raises ValueError"],
        "change": ["orch-probe/hello.py"], "tests": ["orch-probe/test_hello.py"]}


class LaneBriefTest(unittest.TestCase):
    def test_s4_lane_brief_names_the_lane_its_folder_branch_card_and_loop(self):
        """s4.lane.brief: the first words name the lane and the plan; the brief holds its folder, branch, goal, change
        and tests, each AC with its id, the loop through run with the lane, and what it never does."""
        text = lanebrief.brief(7, CARD, "/w/lanes/p7-hello", "orch/p7/hello", ["p7.hello.ac1", "p7.hello.ac2"],
                               "https://github.com/o/r")
        self.assertTrue(text.startswith('You are lane "hello" of plan 7'))
        for part in ("/w/lanes/p7-hello (a clone of https://github.com/o/r)", "branch orch/p7/hello",
                     "Goal: Add a hello module", "- AC1 (p7.hello.ac1): hello('Ann') is 'Hello, Ann'",
                     "- AC2 (p7.hello.ac2): an empty name raises ValueError", "orch-probe/hello.py",
                     "orch-probe/test_hello.py", 'args {"lane": "hello"}', 'run("plan", "test_add"',
                     'run("verify", "run"', 'run("plan", "step_done"', 'run("orchestra", "push", {})',
                     'run("orchestra", "handback"', "handed back", "Never: AskUserQuestion",
                     "the harness's CLI in the shell"):
            self.assertIn(part, text)
        self.assertEqual(lanebrief.parse(text), {"name": "hello", "plan": 7})
        self.assertIsNone(lanebrief.parse("You are child session \"hello\" of the delegated plan 7"))
        self.assertIsNone(lanebrief.parse(None))

    def test_s4_lanebrief_no_hand_tests_verify_only_and_undo_for_a_stray_file(self):
        """s4.lanebrief.no-hand-tests (plan 199): the brief says verify is the only way to run tests, forbids running
        them by hand, and names plan.undo for a file made outside the card."""
        text = lanebrief.brief(7, CARD, "/w/lanes/p7-hello", "orch/p7/hello", ["p7.hello.ac1", "p7.hello.ac2"])
        never = text[text.index("Never:"):]
        self.assertIn("running tests by hand (python3 -m unittest, pytest", never)
        self.assertIn("it is the only way you run tests, and it leaves no bytecode behind", text)
        self.assertIn('run("plan", "undo", {"files": ["<its path>"]})', text)

    def test_p249_lanefeat_brief_holds_the_features_both_layers_or_names_the_gap(self):
        """p249.lanefeat.ac1 and ac3: the lines of a card's features sit in the brief (does, why, ac, code, tests, the
        impact line); an unknown feature or no map is named; a card with none gets no such part."""
        context = tree(self, {"repos.yaml": f"shop:\n  url: {URL}\n", "shop/semantic.yaml": MAP})
        clone = tree(self, CODE)
        lines = layers.brief_lines(str(context), URL, str(clone), ["step_done", "billing"])
        text = lanebrief.brief(7, CARD, "/w", "orch/p7/hello", ["a", "b"], "", lines)  # ac1, ac3: unknown named
        for part in ("plan.step_done: ends a step", "why: every step is proven", "ac: a step with no test is refused",
                     "code: src/plan/steps.py", "tests: tests/test_steps.py", "Tests a change reaches (1 of 1",
                     "billing: not in the map of shop; work from your card's paths.", layers.BEFORE_HANDBACK):
            self.assertIn(part, text)
        self.assertLess(text.index("Your features"), text.index("Files you change"))
        bare = layers.brief_lines(str(tree(self, {})), URL, str(clone), ["step_done"])
        self.assertIn("no map at the orchestrator", lanebrief.brief(7, CARD, "/w", "b", ["a", "b"], "", bare))
        self.assertNotIn("Your features", lanebrief.brief(7, CARD, "/w", "b", ["a", "b"], "", []))  # ac2: none, no part
        self.assertNotIn("Your features", lanebrief.brief(7, CARD, "/w", "b", ["a", "b"]))


if __name__ == "__main__":
    unittest.main()
