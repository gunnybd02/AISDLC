"""places: the working folder a session's copies and ticket files are written into (utils/ledger/places.py)."""
import unittest

from harness.assemble.engine.ports import LedgerPort
from harness.tests import tree
from harness.utils.ledger import places


class OuterFolderTest(unittest.TestCase):
    def setUp(self):
        self.port = LedgerPort(tree(self, {}))
        self.work = (tree(self, {"w/harness/gear/x.py": ""}) / "w").resolve()
        self.other = (tree(self, {"o/y": ""}) / "o").resolve()

    def test_s1_a_subfolder_keeps_the_outer_folder_and_a_folder_outside_replaces_it(self):
        """s1.places.outer (plan 150): a working folder inside the one kept does not replace it, so a cd into
        harness/ does not move the copies; a folder outside the kept one still replaces it, as before."""
        places.keep_working(self.port, "s1", str(self.work))
        places.keep_working(self.port, "s1", str(self.work / "harness"))
        places.keep_working(self.port, "s1", str(self.work / "harness" / "gear"))
        self.assertEqual(places.working(self.port, "s1"), str(self.work))
        places.keep_working(self.port, "s1", str(self.other))
        self.assertEqual(places.working(self.port, "s1"), str(self.other))

    def test_a_session_that_starts_in_a_subfolder_moves_out_to_its_parent(self):
        """The first folder seen is kept until a folder outside it comes: a parent of the kept folder is outside it."""
        places.keep_working(self.port, "s1", str(self.work / "harness"))
        self.assertEqual(places.working(self.port, "s1"), str(self.work / "harness"))
        places.keep_working(self.port, "s1", str(self.work))
        self.assertEqual(places.working(self.port, "s1"), str(self.work))

    def test_each_session_keeps_its_own_folder(self):
        places.keep_working(self.port, "s1", str(self.work))
        places.keep_working(self.port, "s2", str(self.work / "harness"))
        self.assertEqual(places.working(self.port, "s2"), str(self.work / "harness"))
        self.assertEqual(places.working(self.port, "s1"), str(self.work))


if __name__ == "__main__":
    unittest.main()
