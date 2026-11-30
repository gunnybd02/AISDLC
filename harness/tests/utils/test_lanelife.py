"""The life of a lane (plan 196, utils/orchestra/lanelife.py): the order words and the folder of a lane."""
import tempfile
import unittest
from pathlib import Path

from harness.utils.orchestra import lanelife


class LaneLifeTest(unittest.TestCase):
    def test_p196_lifetest_ac1_fix_words_hold_the_reason_and_hand_back_again(self):
        """p196.lifetest.ac1: the fix text formatted with a reason holds that reason, and the words say to hand back
        again."""
        text = lanelife.ORDER_WORDS["fix"].format(body="X")
        self.assertIn("X", text)
        self.assertIn("hand back again", text)

    def test_p196_lifetest_ac2_folder_for_outside_a_clone_is_lanes_beside_the_work(self):
        """p196.lifetest.ac2: a folder in no clone, with plan 7 and name hug, gives <folder>/lanes/p7-hug."""
        with tempfile.TemporaryDirectory() as work:
            self.assertEqual(lanelife.folder_for(work, 7, "hug"), Path(work) / "lanes" / "p7-hug")


if __name__ == "__main__":
    unittest.main()
