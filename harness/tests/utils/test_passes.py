"""The one-use pass (harness/utils/ledger/passes.py): granted, free once, taken, granted again."""
import sqlite3
import unittest

from harness.utils.ledger import passes


class PassesTest(unittest.TestCase):
    def setUp(self):
        self.con = sqlite3.connect(":memory:")
        self.con.execute("CREATE TABLE pl_asks (sid TEXT, key TEXT, at INTEGER, used INTEGER NOT NULL DEFAULT 0, "
                         "PRIMARY KEY (sid, key))")
        self.addCleanup(self.con.close)

    def test_s1_ledger_passes_a_granted_pass_is_taken_once(self):
        """s1.ledger.passes: a granted pass is free once; take uses it; a second take is False; grant again makes it
        free; a key never granted is neither free nor taken, and stays kept only when granted."""
        self.assertFalse(passes.free(self.con, "k"))
        self.assertFalse(passes.take(self.con, "k"))
        passes.grant(self.con, "k")
        self.assertTrue(passes.free(self.con, "k"))
        self.assertTrue(passes.take(self.con, "k"))
        self.assertFalse(passes.free(self.con, "k"))
        self.assertFalse(passes.take(self.con, "k"))
        self.assertTrue(self.con.execute(passes.KEPT, ("k",)).fetchone())
        passes.grant(self.con, "k")
        self.assertTrue(passes.free(self.con, "k"))
        passes.use(self.con, "k")
        self.assertFalse(passes.free(self.con, "k"))
        self.assertFalse(self.con.execute(passes.KEPT, ("other",)).fetchone())
        self.assertGreater(self.con.execute("SELECT at FROM pl_asks WHERE key = 'k'").fetchone()[0], 0)


if __name__ == "__main__":
    unittest.main()
