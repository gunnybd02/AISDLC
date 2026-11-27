"""What is left of locked.py until lockchild removes it: the ticket's old lock is still read (locked_files), a card's
path in its unit (in_unit) and the branch test (on_origin) come from fetch.py, and the lock action is gone."""
import unittest

from harness.utils.orchestra import fetch, locked


class LockedLeftTest(unittest.TestCase):
    def test_a_card_path_in_its_unit(self):
        self.assertEqual(fetch.in_unit({"path": "."}, "a/t.py"), "a/t.py")
        self.assertEqual(fetch.in_unit({"path": "sub/"}, "a/t.py"), "sub/a/t.py")
        self.assertIs(locked.in_unit, fetch.in_unit)
        self.assertIs(locked.on_origin, fetch.on_origin)

    def test_an_old_lock_is_still_read_and_no_lock_is_nothing(self):
        held = {"lock": {"units": [{"files": {"t/a.py": "h1"}}, {"files": {"t/b.py": "h2"}}]}}
        self.assertEqual(locked.locked_files(held), {"t/a.py": "h1", "t/b.py": "h2"})
        self.assertEqual(locked.locked_files({}), {})
        self.assertEqual(locked.locked_files(None), {})
        for gone in ("lock", "texts", "changed", "unlocked", "clear", "LockError"):
            self.assertFalse(hasattr(locked, gone), gone)


if __name__ == "__main__":
    unittest.main()
