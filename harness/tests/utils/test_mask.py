"""Mask (utils/ledger/mask.py): a line of a secret's shape is stored as [redacted]; the check is linear, so a long line
costs no time (the URL shape once took 30 s on 70,000 characters with no ://)."""
import time
import unittest

from harness.utils.ledger.mask import REDACTED, SECRETS, mask, stored

SHAPES = {  # each built from two pieces, so no line of this file is of a secret's shape (the commit scan reads it)
    "a private key": "-----BEGIN OPENSSH " + "PRIVATE KEY-----",
    "an AWS access key": "key AKIA" + "ABCDEFGHIJKLMNOP here",
    "a GitHub token": "token ghp_" + "a" * 36,
    "a GitLab token": "glpat-" + "b" * 20,
    "a Slack token": "xoxb" + "-1234567890-abc",
    "an API key": "sk-ant-" + "c" * 32,
    "a Google API key": "AIza" + "d" * 35,
    "a password in a URL": "postgres://admin:" + "s3cretpw@db.example.com/app",
}


class MaskTest(unittest.TestCase):
    def test_each_secret_shape_is_redacted_and_other_lines_stay(self):
        self.assertEqual(set(SHAPES), set(SECRETS))
        for kind, line in SHAPES.items():
            with self.subTest(kind=kind):
                self.assertEqual(mask(f"before\n{line}\nafter"), f"before\n{REDACTED}\nafter")
        self.assertEqual(mask("https://example.com/path and http://host:8080/x"),
                         "https://example.com/path and http://host:8080/x")  # no password: kept
        self.assertEqual(mask(None), "")

    def test_a_long_line_is_checked_in_linear_time(self):
        """s1.mask.linear: 70,000 characters with no :// (the old shape was quadratic) and with a URL at the end."""
        for line in ("x" * 70000, "x" * 70000 + " ftp://user:" + "secret@host"):
            with self.subTest(end=line[-10:]):
                started = time.monotonic()
                out = mask(line)
                self.assertLess(time.monotonic() - started, 1.0)
                self.assertEqual(out, line if "://" not in line else REDACTED)
        text, length, cut = stored("y" * 70000, 65536)
        self.assertEqual((len(text), length, cut), (65536, 70000, 1))


if __name__ == "__main__":
    unittest.main()
