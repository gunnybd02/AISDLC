"""The gate flag of a card (plan 133, issue #291): gate is true or false, false when not named."""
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


if __name__ == "__main__":
    unittest.main()
