"""utils.plan.testlayout: the layout of the harness tests has one owner. plan_present and plan_revise refuse a card test
that names no module (AC1-AC4); the layout net reads the same rule (AC5)."""
import re
import unittest
from unittest import mock

from harness.assemble.engine.ports import LedgerPort
from harness.tests import tree
from harness.tests.e2e import copy_tree
from harness.tests.mcp import caller
from harness.tests.nets import test_tests_layout as net
from harness.utils.plan import testlayout

OVERVIEW = {"problem": ["no greeting"], "need": ["greet the user"], "how": ["a function"], "accept": ["hello shows"]}
PLAN = {"title": "Add a greeting", "what": ["say hello"], "files": ["harness/utils/plan/nomodule.py"],
        "tests": ["harness/tests/utils/test_nomodule.py"], "overview": OVERVIEW}
HARNESS = {"harness/tests/utils/test_a.py": "", "harness/utils/plan/a.py": ""}


class LayoutRuleTest(unittest.TestCase):
    def test_a_test_must_name_a_module_that_exists_or_is_planned(self):
        root = tree(self, HARNESS)
        self.assertEqual(testlayout.problems(root, ["harness/tests/utils/test_a.py"]), [])
        self.assertEqual(testlayout.problems(root, ["harness/tests/utils/test_b.py"]),
                         ["harness/tests/utils/test_b.py: harness/utils/ has no module b.py"])
        self.assertEqual(testlayout.problems(root, ["harness/tests/utils/test_b.py"],
                                             ["harness/utils/plan/b.py"]), [])

    def test_a_planned_pattern_is_no_module(self):
        root = tree(self, HARNESS)
        self.assertEqual(testlayout.problems(root, ["harness/tests/utils/test_b.py"], ["harness/utils/plan/*.py"]),
                         ["harness/tests/utils/test_b.py: harness/utils/ has no module b.py"])

    def test_a_test_sits_in_a_block_folder_and_a_block_is_known(self):
        root = tree(self, HARNESS)
        self.assertEqual(testlayout.problems(root, ["harness/tests/test_a.py"]),
                         ["harness/tests/test_a.py: a test sits right in tests/<block>/"])
        self.assertEqual(testlayout.problems(root, ["harness/tests/cats/test_a.py"]),
                         ["harness/tests/cats/test_a.py: cats is no block (hooks, gear, mcp, assemble, utils, nets, e2e, features)"])

    def test_nets_and_entries_and_other_paths_are_not_checked(self):
        root = tree(self, HARNESS)
        self.assertEqual(testlayout.problems(root, ["harness/tests/nets/test_x.py", "harness/tests/e2e/test_y.py",
                                                    "harness/tests/features/test_any_name.py",
                                                    "tests/utils/test_z.py", "harness/tests/utils/helper.py"]), [])

    def test_s3_plan_testlayout_features_a_feature_test_has_any_name(self):
        """s3.plan.testlayout-features: a test in tests/features/ with any name passes; the old named exceptions are
        gone, so a test in a block folder named for no module is reported."""
        root = tree(self, HARNESS)
        self.assertEqual(testlayout.problems(root, ["harness/tests/features/test_fitness.py"]), [])
        self.assertFalse(hasattr(testlayout, "NAMED"))
        self.assertEqual(testlayout.problems(root, ["harness/tests/mcp/test_action_registry.py"]),
                         ["harness/tests/mcp/test_action_registry.py: harness/mcp/ has no module action_registry.py"])

    def test_ac5_the_layout_net_reads_the_rule_from_testlayout(self):  # AC5: one owner of the rule
        self.assertIs(net.problems, testlayout.problems)


class PlanLayoutTest(unittest.TestCase):
    def setUp(self):
        self.code = copy_tree(self)  # the writes of the plan block meet the real judge of this tree
        self.port = LedgerPort(self.code)
        self.port.touch_session("s1")
        self.run = caller(self.code)
        self.root = tree(self, {"harness/tests/utils/test_a.py": "", "harness/utils/a.py": ""})
        patch = mock.patch("harness.mcp.actions.plan.root_of", return_value=str(self.root))
        patch.start()
        self.addCleanup(patch.stop)

    def call(self, name, **args):
        result = self.run("plan", name, **args)
        if result.is_error:
            raise ValueError(result.text)
        return result.text

    def test_ac1_a_card_test_that_names_no_module_is_refused(self):  # AC1
        with self.assertRaises(ValueError) as caught:
            self.call("plan_present", plan={**PLAN, "files": ["harness/utils/a.py"]})
        self.assertIn("nomodule.py", str(caught.exception))

    def test_ac2_the_same_card_with_the_module_it_adds_is_accepted(self):  # AC2
        out = self.call("plan_present", plan={**PLAN, "files": ["harness/utils/plan/nomodule.py"]})
        self.assertIn("is waiting for the user's approval", out)

    def test_ac3_a_revision_adding_such_a_test_is_refused(self):  # AC3
        plan_id = re.search(r"plan (pd-\S+) rev", self.call("plan_present", plan={
            "title": "Add a greeting", "what": ["say hello"], "files": ["harness/utils/a.py"],
            "tests": ["harness/tests/utils/test_a.py"], "overview": OVERVIEW})).group(1)
        with self.assertRaises(ValueError) as caught:
            self.call("plan_revise", plan=plan_id, changes={"tests": ["harness/tests/utils/test_nomodule.py"]})
        self.assertIn("nomodule.py", str(caught.exception))

    def test_ac4_a_root_without_a_harness_tests_folder_is_checked_as_before(self):  # AC4
        self.root = tree(self, {"README.md": "x", "src/app.py": ""})
        with mock.patch("harness.mcp.actions.plan.root_of", return_value=str(self.root)):
            out = self.call("plan_present", plan=PLAN)
        self.assertIn("is waiting for the user's approval", out)

