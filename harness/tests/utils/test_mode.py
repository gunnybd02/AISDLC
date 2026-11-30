"""Mode (plan 195, utils/orchestra/mode.py): a plan's cards run as child sessions (orchestra session, the default) or
as subagent lanes in this session (orchestra own), with the lanes at once the user sets per plan."""
import unittest

from harness.assemble.engine.ports import LedgerPort
from harness.mcp.actions.orchestra import Spawn
from harness.utils.contracts import ActionContext, ActionError
from harness.utils.orchestra import mode
from harness.tests.e2e import copy_tree, git_repo

CARD = {"name": "echo", "unit": "home", "goal": "Add echo(text)", "ac": ["echo('a') returns 'a'"],
        "change": ["echo.py"], "tests": ["test_echo.py"]}


class ModeTest(unittest.TestCase):
    def test_s3_mode_item_a_plan_names_its_mode_and_its_lanes_at_once(self):
        """s3.mode.item: session or own, atOnce 1 to 5; anything else is a problem; session is the default."""
        self.assertEqual(mode.problems({"mode": "own", "atOnce": 3}), [])
        self.assertEqual(mode.problems({"mode": "session"}), [])
        for bad in ("own", {"mode": "lanes"}, {"mode": "own", "atOnce": 0}, {"mode": "own", "atOnce": 6},
                    {"mode": "own", "atOnce": True}, {"mode": "own", "atOnce": "2"}, {"mode": "own", "speed": 1}):
            self.assertTrue(mode.problems(bad), bad)
        self.assertEqual((mode.of({"orchestra": {"mode": "own"}}), mode.of({}), mode.of(None)),
                         (mode.OWN, mode.SESSION, mode.SESSION))
        self.assertEqual(mode.at_once({"orchestra": {"mode": "own", "atOnce": 4}}, 3), 4)
        self.assertEqual((mode.at_once({"orchestra": {"mode": "own"}}, 3), mode.at_once({}, 3)), (3, 3))
        own, sessions = {"id": 7, "orchestra": {"mode": "own"}}, {"id": 7}
        self.assertIn("orchestra own", mode.refusal(own, "spawn"))
        self.assertIn("orchestra session", mode.refusal(sessions, "lane"))
        self.assertEqual((mode.refusal(sessions, "spawn"), mode.refusal(own, "lane")), ("", ""))

    def test_s3_mode_item_spawn_refuses_a_plan_in_mode_own(self):
        """s3.mode.item: the parent's spawn of a card of a plan in mode own is refused and names the lane door."""
        port = LedgerPort(copy_tree(self))
        repo = git_repo(self, {"a.py": "X = 1\n"})
        port.present({"title": "two lanes", "children": [CARD], "orchestra": {"mode": "own", "atOnce": 2},
                      "root": str(repo)}, sid="s1")
        port.approve("s1", port.waiting()[0])
        ports = {"plans": port, "session": lambda: "s1", "units": lambda: {}, "limits": lambda: {}, "github": None}
        with self.assertRaises(ActionError) as caught:
            Spawn().run(ActionContext(ports), {"name": "echo"})
        self.assertIn("start each with run('orchestra', 'lane', {name}), not spawn", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
