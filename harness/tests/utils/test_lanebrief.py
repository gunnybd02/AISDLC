"""The lane brief (plan 195, utils/orchestra/lanebrief.py): the prompt of the Agent call that starts a lane."""
import unittest

from harness.utils.orchestra import lanebrief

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


if __name__ == "__main__":
    unittest.main()
