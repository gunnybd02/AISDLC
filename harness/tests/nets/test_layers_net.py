"""The layers net (harness/nets/layers_net.py): inside utils, imports point down a fixed order of layers; the upward
imports left stay exactly at the budget, and a package in no layer is reported."""
import unittest
from unittest import mock

from harness.nets import layers_net
from harness.tests import CODE_DIR, tree

SMALL = {
    "harness/utils/contracts.py": "X = 1\n",
    "harness/utils/ledger/a.py": "from harness.utils.contracts import X\nfrom harness.utils.forge import b\n",
    "harness/utils/forge/b.py": ("from harness.utils.ledger import a\n\n\ndef f():\n"
                                 "    from harness.utils.plan.c import y\n    return y\n"),
    "harness/utils/plan/c.py": "from harness.utils import ledger, report\ny = 1\n",
    "harness/utils/report/d.py": "import harness.utils.plan.c\n",
}
UP = ["harness/utils/forge/b.py -> harness.utils.plan.c", "harness/utils/ledger/a.py -> harness.utils.forge",
      "harness/utils/plan/c.py -> harness.utils.report"]


class LayersNetTest(unittest.TestCase):
    def test_s3_nets_layers_upward_imports_stay_exactly_at_the_budget(self):
        """s3.nets.layers: the real tree holds exactly the budget and every package has a layer; an import inside a
        function counts, and so does each name of `from harness.utils import a, b`; one more upward import than the
        budget is reported with the list, one less asks to lower the budget."""
        up, unplaced = layers_net.upward(CODE_DIR)
        self.assertEqual((len(up), unplaced), (layers_net.BUDGET, []))
        self.assertEqual(layers_net.check(CODE_DIR), [])

        small = tree(self, SMALL)
        self.assertEqual(layers_net.upward(small), (UP, []))
        with mock.patch.object(layers_net, "BUDGET", 3):
            self.assertEqual(layers_net.check(small), [])
        with mock.patch.object(layers_net, "BUDGET", 2):
            over = layers_net.check(small)
        self.assertEqual(len(over), 1)
        self.assertIn("3 imports point up inside utils, at most 2", over[0])
        self.assertIn(UP[2], over[0])
        with mock.patch.object(layers_net, "BUDGET", 4):
            below = layers_net.check(small)
        self.assertEqual(len(below), 1)
        self.assertIn("lower BUDGET to 3", below[0])

    def test_s3_nets_layers_a_package_in_no_layer_is_reported(self):
        """s3.nets.layers: a new utils package must take its place in the order; its imports are not judged until
        then."""
        found = tree(self, {**SMALL, "harness/utils/newpkg/e.py": "from harness.utils.report import d\n"})
        self.assertEqual(layers_net.upward(found), (UP, ["newpkg"]))
        with mock.patch.object(layers_net, "BUDGET", 3):
            self.assertEqual(layers_net.check(found), ["layers: harness/utils/newpkg is in no layer: give it its place "
                                                       "in ORDER in harness/nets/layers_net.py"])


if __name__ == "__main__":
    unittest.main()
