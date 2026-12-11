"""The lane brief (plan 195, utils/orchestra/lanebrief.py): the prompt of the Agent call that starts a lane."""
import unittest

from harness.tests import tree
from harness.utils.context import layers
from harness.utils.orchestra import lanebrief

URL = "https://github.com/acme/shop"
MAP = """\
repo: https://github.com/acme/shop
modules:
  src:
    features:
      greet:
        does: says hello
        why: people like it
        ac: [a name is greeted]
        code: [src/hello.py]
        tests: [tests/test_hello.py]
"""
CODE = {"src/hello.py": "X = 1\n", "tests/test_hello.py": "from src import hello\n"}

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
                     "orch-probe/test_hello.py", "mcp__harness__code", 'orchestra_write.take(lane="hello")',
                     'is this script for mcp__harness__code', 'run("plan", "test_add"',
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

    def test_p256_lanefeat_ac1_brief_holds_each_features_layers_and_the_impact_line(self):
        """p256.lanefeat.ac1: a card with features gets their lines (does, why, ac, code, tests, impact line)."""
        context = tree(self, {"repos.yaml": f"shop:\n  url: {URL}\n", "shop/semantic.yaml": MAP})
        clone = tree(self, CODE)
        lines = layers.brief_lines(str(context), URL, str(clone), ["greet"])
        text = lanebrief.brief(7, CARD, "/w/lanes/p7-hello", "orch/p7/hello", ["a", "b"], "", lines)
        for part in ("greet: says hello", "why: people like it", "ac: a name is greeted", "code: src/hello.py",
                     "tests: tests/test_hello.py", layers.BEFORE_HANDBACK):
            self.assertIn(part, text)
        self.assertLess(text.index("greet: says hello"), text.index("Steps:"))

    def test_p256_lanefeat_ac2_no_features_no_part(self):
        """p256.lanefeat.ac2: a card with no features gets no features part."""
        for none in (None, []):
            text = lanebrief.brief(7, CARD, "/f", "orch/p7/hello", ["a", "b"], "", none)
            self.assertNotIn("Your features", text)
        self.assertEqual(text, lanebrief.brief(7, CARD, "/f", "orch/p7/hello", ["a", "b"]))

    def test_p256_lanefeat_ac3_unknown_feature_or_no_map_is_named(self):
        """p256.lanefeat.ac3: a feature the map lacks, or no map, is said and the lane works from its paths."""
        context = tree(self, {"repos.yaml": f"shop:\n  url: {URL}\n", "shop/semantic.yaml": MAP})
        clone = tree(self, CODE)
        text = lanebrief.brief(7, CARD, "/f", "b", ["a", "b"], "", layers.brief_lines(str(context), URL, str(clone),
                                                                                   ["nope"]))
        self.assertIn("nope: not in the map of shop; work from your card's paths.", text)
        bare = lanebrief.brief(7, CARD, "/f", "b", ["a", "b"], "",
                               layers.brief_lines(str(tree(self, {})), URL, str(clone), ["greet"]))
        self.assertIn("no map at the orchestrator", bare)
        self.assertIn("work from your card's paths", bare)


if __name__ == "__main__":
    unittest.main()
