"""watch_drill: the watcher run as real processes on a copy of the repository. It stays alive after the process that
started it exits, prepares the first main and a later change as next, takes nothing for a quiet ledger, ends when
killed, and the home the drill came from is left as it was."""
import tempfile
import unittest
from pathlib import Path

from harness.assemble.engine import watch_drill

TIER = "seam"
ROOT = Path(__file__).resolve().parents[3]


@unittest.skipUnless((ROOT / ".git").exists(), "the drill copies a repository; this tree is not one")
class WatchDrillTest(unittest.TestCase):
    def test_the_drill_passes_every_check_with_real_processes(self):
        """a.survive, a.prepare, a.idle, a.stop: one run of the drill, each check's line says PASS."""
        with tempfile.TemporaryDirectory() as work:
            lines = watch_drill.drill(Path(work), ROOT, seconds=90)
        self.assertEqual(len(lines), 6, lines)
        for line in lines:
            self.assertTrue(line.startswith("PASS"), line)
        text = "\n".join(lines)
        self.assertIn("alive after its parent exited", text)
        self.assertIn("a change on the origin became the next release", text)
        self.assertIn("took nothing and ended", text)
        self.assertIn("killed by its pid, the watcher ended", text)

    def test_until_and_gone_tell_the_truth(self):
        """a.stop: a wait gives up at its time and a process id that is not running counts as gone."""
        self.assertFalse(watch_drill.until(lambda: False, 0.2))
        self.assertTrue(watch_drill.until(lambda: True, 0.2))
        self.assertTrue(watch_drill.gone(2 ** 22 + 12345))


if __name__ == "__main__":
    unittest.main()
