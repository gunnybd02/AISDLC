"""plan steps (mcp/actions/steps.py): test_add registers a test of a behaviour of the caller's plan (plan 195)."""
import unittest

from harness.assemble.engine.ports import LedgerPort
from harness.mcp.actions.steps import TestAdd
from harness.utils.contracts import ActionContext, ActionError
from harness.tests.e2e import copy_tree, git_repo


class TestAddTest(unittest.TestCase):
    def setUp(self):
        self.port = LedgerPort(copy_tree(self))
        self.repo = git_repo(self, {"app.py": "X = 1\n", "tests/test_app.py": "def test_x():\n    pass\n"})

    def run_it(self, sid, **args):
        ports = {"plans": self.port, "session": lambda: sid}
        return TestAdd().run(ActionContext(ports), args)

    def test_s2_steps_test_add_registers_a_test_of_the_callers_plan(self):
        """s2.steps.test-add: a path from the plan's root or absolute is registered for the behaviour, active when the
        file exists and pending when not; no plan, a bad id or no what is refused."""
        self.port.present({"title": "lane card", "files": ["app.py"], "root": str(self.repo)}, sid="s1~thanks")
        self.port.approve("s1~thanks", self.port.waiting()[0])
        said = self.run_it("s1~thanks", file="tests/test_app.py", behavior="p195.thanks.ac1", what="AC1: x is 1")
        self.assertEqual(said, "behaviour p195.thanks.ac1: test tests/test_app.py added (active).")
        later = self.run_it("s1~thanks", file=str(self.repo / "tests/test_more.py"), behavior="p195.thanks.ac2",
                            what="AC2: later")
        self.assertIn("added (pending)", later)
        registry = self.port.registry(self.port.approved("s1~thanks"))
        self.assertEqual(registry["p195.thanks.ac1"]["tests"], ["tests/test_app.py"])
        with self.assertRaises(ActionError):
            self.run_it("s2", file="tests/test_app.py", behavior="p195.thanks.ac1", what="AC1")  # no plan in force
        for bad in ({"behavior": "Not An Id", "what": "AC1"}, {"behavior": "p195.thanks.ac1", "what": " "}):
            with self.assertRaises(ActionError):
                self.run_it("s1~thanks", file="tests/test_app.py", **bad)


if __name__ == "__main__":
    unittest.main()
