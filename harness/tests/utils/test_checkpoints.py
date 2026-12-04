"""The checkpoint log (harness/utils/context/checkpoints.py): one row per map sync."""
import unittest

from harness.tests import tree
from harness.utils.context import checkpoints


class CheckpointsTest(unittest.TestCase):
    def test_p246_mapsync_ac5_rows_are_appended_and_the_last_of_a_branch_is_found(self):
        """AC5: each row holds repo, branch, commit, yaml sha256, at and by; the last row of the branch wins, else the
        repository's newest."""
        file = tree(self, {}) / "shop" / "checkpoints.csv"
        self.assertEqual((checkpoints.rows(file), checkpoints.last(file, "a/b", "main")), ([], None))
        checkpoints.add(file, "a/b", "main", "c1", "s1", "me")
        checkpoints.add(file, "a/b", "dev", "c2", "s2", "me")
        checkpoints.add(file, "x/y", "main", "c3", "s3", "me")
        self.assertEqual(file.read_text().splitlines()[0], "repo,branch,commit,yaml sha256,at,by")
        self.assertEqual(len(checkpoints.rows(file)), 3)
        self.assertEqual(checkpoints.last(file, "a/b", "main")["commit"], "c1")
        self.assertEqual(checkpoints.last(file, "a/b", "other")["commit"], "c2")
        self.assertEqual(checkpoints.last(file, "none/none", "main"), None)


if __name__ == "__main__":
    unittest.main()
