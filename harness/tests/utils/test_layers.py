"""The two layers as lines (harness/utils/context/layers.py): one owner for the context actions, a child's brief and the
parent's check."""
import json
import unittest

from harness.tests import tree
from harness.utils.context import layers

URL = "https://github.com/acme/shop"
MAP = """\
repo: https://github.com/acme/shop
modules:
  plan:
    features:
      step_done:
        does: ends a step
        why: every step is proven before it is kept
        ac: [a step with no test is refused]
        code: [src/plan/steps.py]
        tests: [tests/test_steps.py]
"""
CODE = {"src/plan/__init__.py": "", "src/plan/steps.py": "X = 1\n", "src/plan/ship.py": "from plan import steps\n",
        "tests/test_steps.py": "from plan import ship\n"}


class LayersTest(unittest.TestCase):
    def test_s1_context_layers_owner_brief_lines_and_check_impact(self):
        """s1.context.layers-owner: brief_lines gives each named feature's meaning and code layer (no verify line:
        the child runs impact itself), names an unknown feature or a missing map, and ends with what to run before
        the handback; check_impact gives the tests files reach and the features touched with their ac."""
        context, clone = tree(self, {"repos.yaml": f"shop:\n  url: {URL}\n", "shop/semantic.yaml": MAP}), tree(self, CODE)
        lines = layers.brief_lines(str(context), URL, str(clone), ["step_done", "billing"])
        self.assertTrue(lines[0].startswith("Your features: what each is for"))
        self.assertEqual(lines[1:9], ["plan.step_done: ends a step", "  why: every step is proven before it is kept",
                                      "  ac: a step with no test is refused", "  code: src/plan/steps.py",
                                      "  tests: tests/test_steps.py", "  Imported by (1): src/plan/ship.py",
                                      "  Tests a change reaches (1 of 1 test modules): tests/test_steps.py",
                                      "billing: not in the map of shop; work from your card's paths."])
        self.assertEqual(lines[-1], layers.BEFORE_HANDBACK)
        self.assertFalse([line for line in lines if "Run only these" in line])
        self.assertEqual(layers.brief_lines(str(context), URL, str(clone), []), [])
        bare = layers.brief_lines(str(tree(self, {})), URL, str(clone), ["step_done"])
        self.assertIn("no map at the orchestrator", bare[0])

        tests, said = layers.check_impact(str(context), URL, str(clone), ["src/plan/steps.py"])
        self.assertEqual(tests, ["tests/test_steps.py"])
        self.assertEqual(said, ["tests the change reaches, run again with its AC tests (1): tests/test_steps.py",
                                "features it touched (1): plan.step_done",
                                "  plan.step_done ac: a step with no test is refused"])
        _, nomap = layers.check_impact(str(tree(self, {})), URL, str(clone), ["src/plan/steps.py"])
        self.assertIn("features it touched: no map", nomap[-1])

    def test_p262_lanepath_ac1_ac3_brief_lines_name_the_folder_in_the_impact_call_only_when_given(self):
        """p262.lanepath.ac1, ac3: with an impact path the closing line names run('context', 'impact', {"path": ...});
        without one it is the call with no path."""
        context, clone = tree(self, {"repos.yaml": f"shop:\n  url: {URL}\n", "shop/semantic.yaml": MAP}), tree(self, CODE)
        given = layers.brief_lines(str(context), URL, str(clone), ["step_done"], str(context))[-1]
        self.assertIn("run('context', 'impact', " + json.dumps({"path": str(context)}) + ")", given)
        none = layers.brief_lines(str(context), URL, str(clone), ["step_done"])[-1]
        self.assertEqual(none, layers.BEFORE_HANDBACK)
        self.assertIn("run('context', 'impact', {})", none)
        nomap = layers.brief_lines(str(tree(self, {})), URL, str(clone), ["step_done"], "/ctx")[-1]
        self.assertIn('{"path": "/ctx"}', nomap)


if __name__ == "__main__":
    unittest.main()
