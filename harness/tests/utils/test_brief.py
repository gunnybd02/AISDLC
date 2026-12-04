"""The brief of a child (utils/orchestra/brief.py): the card block names the parent's control pull request, and the
brief says the orders come as reviews."""
import json
import unittest

from harness.utils.orchestra import brief

CARD = {"name": "api", "unit": "home", "goal": "List the orders of a user", "ac": ["GET /orders returns the orders"],
        "change": ["app/orders.py"], "tests": ["tests/test_orders.py"]}
CONTROL = {"repo": "o/r", "number": 9, "url": "https://github.com/o/r/pull/9", "node": "PR_x", "branch": "plan/p4"}


def block_of(prompt):
    return json.loads(prompt[prompt.index(brief.CARD_OPEN) + len(brief.CARD_OPEN):prompt.index(brief.CARD_CLOSE)])


class BriefControlTest(unittest.TestCase):
    def test_ac4_the_record_names_the_control_pr_and_the_brief_says_orders_come_as_reviews(self):
        """AC4: the child's brief record names the control PR as control: {repo, number}, the brief says orders come
        as reviews"""
        prompt = brief.brief(4, "pd-1", CARD, "s1", rounds=3, control=CONTROL)
        self.assertEqual(block_of(prompt)["control"], {"repo": "o/r", "number": 9})  # only repo and number
        self.assertIn("its orders come as reviews", prompt)
        self.assertIn("#9 in o/r", prompt)

    def test_s2_orchestra_brief_features_the_features_part_sits_after_the_cards_paths(self):
        """s2.orchestra.brief-features: the features lines come right after the card's Read, Change and Tests; with
        none the brief has no such part."""
        lines = ["Your features: what each is for", "plan.steps: ends a step", "Before your handback: run impact"]
        prompt = brief.brief(4, "pd-1", CARD, "s1", rounds=3, features=lines)
        self.assertIn("Tests: tests/test_orders.py\n\nYour features: what each is for\nplan.steps: ends a step\n"
                      "Before your handback: run impact\n\n", prompt)
        self.assertNotIn("Your features", brief.brief(4, "pd-1", CARD, "s1", rounds=3))

    def test_without_a_control_pr_the_record_and_the_brief_say_nothing_of_it(self):
        prompt = brief.brief(4, "pd-1", CARD, "s1", rounds=3)
        self.assertNotIn("control", block_of(prompt))
        self.assertNotIn("come as reviews", prompt)
