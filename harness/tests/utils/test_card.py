"""The gate flag of a card (plan 133, issue #291): gate is true or false, false when not named. A card that names
acTests, the old locked-test way, is refused (plan 140)."""
import unittest

from harness.utils.orchestra import card

GOOD = {"name": "echo", "unit": "home", "goal": "Add echo(text, times)",
        "ac": ["echo('ab', 3) returns 'ababab'"], "change": ["play/echo.py"]}


class GateTest(unittest.TestCase):
    def test_ac1_gate_is_true_or_false_and_nothing_else(self):
        """p133.gatecard.ac1: AC1: a card may hold gate: true or false (false when not named), any other value is
        refused when the plan is presented."""
        for ok in ({}, {"gate": True}, {"gate": False}):
            with self.subTest(ok=ok):
                self.assertEqual(card.card_problems([{**GOOD, **ok}]), [])
        self.assertFalse(card.gate_of(GOOD))
        self.assertFalse(card.gate_of({**GOOD, "gate": False}))
        self.assertTrue(card.gate_of({**GOOD, "gate": True}))
        for bad in ("true", 1, None, []):
            with self.subTest(bad=bad):
                self.assertEqual(card.card_problems([{**GOOD, "gate": bad}]),
                                 ["echo: gate is true or false (false when not named)"])


class NoAcTestsTest(unittest.TestCase):
    def test_a_card_that_names_actests_is_refused_with_the_way_now(self):
        """s1.card.no-actests (plan 140): a card that names acTests (the old locked-test way) is refused, and the reason
        says the way now; a card with no acTests, or an empty list, passes."""
        for none in ({}, {"acTests": []}):
            with self.subTest(none=none):
                self.assertEqual(card.card_problems([{**GOOD, **none}]), [])
        for named in (["play/test_echo_ac.py"], ["play/test_echo.py", "play/test_more_ac.py"]):
            with self.subTest(named=named):
                (why,) = card.card_problems([{**GOOD, "acTests": named}])
                self.assertTrue(why.startswith("echo: acTests (tests the parent writes and locks) is the old way"))
                for part in ("is refused", "the child writes its tests and names one for each AC", "drop acTests"):
                    self.assertIn(part, why)


if __name__ == "__main__":
    unittest.main()
