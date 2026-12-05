"""The code layer (harness/utils/context/codemap.py): a clone's import graph, a file's importers and the test modules a
change reaches, computed from the code itself."""
import json
import unittest
from pathlib import Path

from harness.tests import tree
from harness.utils.context import codemap
from harness.utils.plan.verify import map_path

FILES = {"pkg/__init__.py": "",
         "pkg/core.py": "X = 1\n",
         "pkg/mid.py": "from pkg import core\n",
         "pkg/top.py": "def f():\n    from pkg.mid import y\n    return y\n",
         "pkg/rel.py": "from . import core\nfrom .mid import z\n",
         "pkg/named.py": "from pkg import X\n",
         "tests/test_top.py": "import pkg.top\n",
         "tests/test_core.py": "x = 1\n",
         "tests/test_other.py": "import json\n",
         "tests/test_data.py": "y = 1\n",
         "data/config.json": "{}\n"}


class CodemapTest(unittest.TestCase):
    def test_s2_context_code_layer_importers_and_the_tests_a_change_reaches(self):
        """s2.context.code-layer: imports at any depth, relative ones and a package's name resolve to files; a file's
        importers are direct; a change reaches the tests that import it through other files, those named after it
        and those the fast map saw read it, never an unrelated test; a non-Python file reaches only the last two."""
        clone = tree(self, FILES)
        Path(map_path(clone)).write_text(json.dumps({
            "tests.test_data": {"reads": ["pkg/core.py", "data/config.json"], "process": False},
            "tests.test_other": {"reads": ["pkg/other.py"], "process": True}}), encoding="utf-8")
        g = codemap.graph(clone)
        self.assertEqual(g["pkg/mid.py"], {"pkg/core.py"})
        self.assertEqual(g["pkg/top.py"], {"pkg/mid.py"})  # an import inside a function counts
        self.assertEqual(g["pkg/rel.py"], {"pkg/core.py", "pkg/mid.py"})
        self.assertEqual(g["pkg/named.py"], {"pkg/__init__.py"})  # a name of the package, not a module
        self.assertEqual(codemap.importers(g, "pkg/core.py"), ["pkg/mid.py", "pkg/rel.py"])

        self.assertEqual(codemap.impacted_tests(clone, g, ["pkg/core.py"]),
                         ["tests/test_core.py", "tests/test_data.py", "tests/test_top.py"])
        self.assertEqual(codemap.impacted_tests(clone, g, ["data/config.json"]), ["tests/test_data.py"])
        self.assertEqual(codemap.impacted_tests(clone, g, ["tests/test_other.py"]), ["tests/test_other.py"])
        self.assertEqual(codemap.impacted_tests(clone, g, ["pkg/named.py"]), [])


class FastModulesTest(unittest.TestCase):
    def test_s3_codemap_fast_modules_the_runners_map_is_read_under_its_modules_key(self):
        """s3.codemap.fast-modules: a map written as the fast runner writes it, {"modules": {...}}, gives its modules,
        so a test that reads a file only by name (no import) is found as a test the change of that file reaches."""
        clone = tree(self, FILES)
        Path(map_path(clone)).write_text(json.dumps({"modules": {
            "tests.test_other": {"reads": ["pkg/core.py"], "process": False}}}), encoding="utf-8")
        self.assertEqual(codemap.fast_reads(clone), {"tests.test_other": {"reads": ["pkg/core.py"], "process": False}})
        self.assertIn("tests/test_other.py", codemap.impacted_tests(clone, codemap.graph(clone), ["pkg/core.py"]))


if __name__ == "__main__":
    unittest.main()
