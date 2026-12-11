"""envelope (mcp/tools/envelope.py): one answer shape for every outcome of the code tool, why and fix from one table, secrets
hidden, long output cut with a hint."""
import unittest

from harness.mcp.tools.envelope import FIELDS, LIMIT, MESSAGES, STATUSES, message, render

FIELDS_GIVEN = {"call": "repo.mrs", "group": "repo_read", "seconds": 5, "reason": "a rule said no", "limit": 100, "more": 7}


def labels(text):
    """The labels of the answer's own lines (those that start in column one)."""
    return [line.split(":")[0] for line in text.splitlines() if line and not line.startswith(" ")]


class EnvelopeTest(unittest.TestCase):
    def test_s2_every_status_gives_the_same_fields_in_the_same_order(self):
        """s2.env.shape: status first, then output, calls, why, fix, whatever the status; an empty field is left out."""
        for status in STATUSES:
            cause = "" if status == "ok" else "timeout"
            text = render(status, output="x\ny", calls={"repo_read": 2, "data": 1}, cause=cause, seconds=5)
            found = labels(text)
            self.assertEqual(found[0], "status")
            self.assertEqual([FIELDS.index(f) for f in found], sorted(FIELDS.index(f) for f in found), text)
            self.assertIn("calls: data 1, repo_read 2", text)
        self.assertEqual(labels(render("ok")), ["status"])
        with self.assertRaises(ValueError):
            render("maybe")

    def test_s2_a_secret_is_hidden_and_a_long_output_is_cut_with_a_hint(self):
        """s2.env.mask-cut: a given secret never appears; an output past the limit is cut, says how much, and says how
        to narrow it."""
        text = render("ok", output="token abcdef123456 here", secrets=["abcdef123456"])
        self.assertNotIn("abcdef123456", text)
        self.assertIn("****", text)
        cut = render("ok", output="y" * (LIMIT + 500))
        self.assertTrue(cut.startswith("status: cut"))
        self.assertIn("500 more", cut)
        self.assertIn("filter", cut)
        self.assertLess(len(cut), LIMIT + 700)
        failed = render("error", output="z" * (LIMIT + 5), cause="timeout", seconds=3)
        self.assertTrue(failed.startswith("status: error"))
        self.assertIn("5 more", failed)

    def test_s2_the_same_cause_always_gives_the_same_why_and_fix(self):
        """s2.env.messages: why and fix come from one table: equal for equal causes, and every cause formats."""
        for cause in MESSAGES:
            why, fix = message(cause, **FIELDS_GIVEN)
            self.assertTrue(why and fix, cause)
            self.assertEqual((why, fix), message(cause, **FIELDS_GIVEN))
        self.assertEqual(render("refused", cause="wrong-group", call="a.b"), render("refused", cause="wrong-group", call="a.b"))
        with self.assertRaises(ValueError):
            message("no-such-cause")
        with self.assertRaises(ValueError) as missing:
            message("wrong-group")
        self.assertIn("call", str(missing.exception))


if __name__ == "__main__":
    unittest.main()
