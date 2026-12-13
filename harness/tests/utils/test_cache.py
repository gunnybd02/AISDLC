"""cache: the age of a session's prompt cache from the ledger, and the setting that says how long it counts as warm."""
import os
import sqlite3
import unittest
from unittest import mock

from harness.utils.ledger.cache import COLD, WARM_ENV, age_ms, is_warm, warm_limit_ms

MIN = 60_000


class Port:
    """A ledger port over a small database with the three tables the age reads."""

    def __init__(self):
        self.con = sqlite3.connect(":memory:")
        self.con.row_factory = sqlite3.Row
        self.con.executescript("CREATE TABLE act_tool_calls (sid TEXT, at INTEGER);"
                               "CREATE TABLE pl_turns (sid TEXT, n INTEGER, ended_at INTEGER);"
                               "CREATE TABLE pl_prompts (sid TEXT, n INTEGER, at INTEGER);")

    def rows(self, sql, args=()):
        return [dict(r) for r in self.con.execute(sql, tuple(args)).fetchall()]


class CacheTest(unittest.TestCase):
    def setUp(self):
        self.port = Port()

    def test_cache_age_is_now_minus_the_latest_request_of_the_session(self):
        """s1.age: the latest of a tool call, a turn end and a prompt counts; another session's rows do not."""
        con = self.port.con
        con.execute("INSERT INTO act_tool_calls VALUES ('s1', ?)", (100 * MIN,))
        con.execute("INSERT INTO pl_turns VALUES ('s1', 1, ?)", (103 * MIN,))
        con.execute("INSERT INTO pl_prompts VALUES ('s1', 1, ?)", (101 * MIN,))
        con.execute("INSERT INTO act_tool_calls VALUES ('s2', ?)", (109 * MIN,))
        self.assertEqual(age_ms(self.port, "s1", 110 * MIN), 7 * MIN)
        con.execute("INSERT INTO act_tool_calls VALUES ('s1', ?)", (108 * MIN,))
        self.assertEqual(age_ms(self.port, "s1", 110 * MIN), 2 * MIN)

    def test_cache_a_session_with_no_row_or_no_id_is_cold(self):
        """s1.age: nothing was requested, so nothing is cached; an open turn (ended_at 0) is no time."""
        self.port.con.execute("INSERT INTO pl_turns VALUES ('s1', 1, 0)")
        self.assertEqual(age_ms(self.port, "s1", 5 * MIN), COLD)
        self.assertEqual(age_ms(self.port, "", 5 * MIN), COLD)
        self.assertFalse(is_warm(self.port, "s1", 5 * MIN))

    def test_cache_the_limit_is_the_setting_and_falls_back_to_the_default(self):
        """s1.limit: HARNESS_CACHE_WARM_SECONDS in ms; unset, not a number or not above zero: 3300 s."""
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop(WARM_ENV, None)
            self.assertEqual(warm_limit_ms(), 3_300_000)
            for bad in ("", "soon", "0", "-5"):
                with self.subTest(value=bad):
                    os.environ[WARM_ENV] = bad
                    self.assertEqual(warm_limit_ms(), 3_300_000)
            os.environ[WARM_ENV] = "120"
            self.assertEqual(warm_limit_ms(), 120_000)

    def test_cache_warm_follows_the_limit(self):
        """s1.limit: a request 5 min ago is warm under a 10 min limit and cold under a 2 min limit."""
        self.port.con.execute("INSERT INTO pl_prompts VALUES ('s1', 1, ?)", (100 * MIN,))
        with mock.patch.dict(os.environ, {WARM_ENV: "600"}):
            self.assertTrue(is_warm(self.port, "s1", 105 * MIN))
        with mock.patch.dict(os.environ, {WARM_ENV: "120"}):
            self.assertFalse(is_warm(self.port, "s1", 105 * MIN))


if __name__ == "__main__":
    unittest.main()
