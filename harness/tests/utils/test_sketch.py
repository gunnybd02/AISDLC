"""map (harness/utils/context/sketch.py): a first draft of a repository's map from its code, written into the context
folder only when the repository has none; the draft reads back with yamlite."""
import unittest

from harness.tests import tree
from harness.utils.context import semantic, sketch, yamlite
from harness.utils.context.semantic import ContextError

URL = "https://github.com/acme/shop"
CODE = {"src/plan/__init__.py": '"""Plan: the one way work is approved."""\n',
        "src/plan/steps.py": '"""Steps: end a step and commit it.\n\nMore words."""\nx = 1\n',
        "src/plan/verify.py": "y = 1\n",
        "web/app.js": "let a = 1;\n",
        "tests/test_steps.py": "z = 1\n",
        "README.md": "# Shop\n",
        "node_modules/lib/index.js": "skip = 1;\n"}
DRAFT = {"repo": URL, "modules": {
    "src/plan": {"path": "src/plan/", "does": "Plan: the one way work is approved.", "features": {
        "steps": {"does": "Steps: end a step and commit it.", "why": "", "ac": [], "code": ["src/plan/steps.py"],
                  "tests": ["tests/test_steps.py"]},
        "verify": {"does": "", "why": "", "ac": [], "code": ["src/plan/verify.py"]}}},
    "web": {"path": "web/", "does": "", "features": {"app": {"does": "", "why": "", "ac": [], "code": ["web/app.js"]}}}}}


class SketchTest(unittest.TestCase):
    def test_s4_context_map_drafts_a_map_only_when_there_is_none(self):
        """s4.context.map: each code folder is a module and each code file a feature with its docstring's first line
        and its tests by name (test folders, other files and skipped folders are not modules); the draft and its
        repos.yaml row are written and read back the same; a second map, or a name another repository holds, is
        refused."""
        clone = tree(self, CODE)
        self.assertEqual(sketch.draft(clone, URL), DRAFT)

        context = tree(self, {"repos.yaml": "# rows\nother:\n  url: https://github.com/acme/other"})
        done = sketch.write(str(context), URL, str(clone))
        self.assertEqual({k: done[k] for k in ("name", "modules", "features", "row")},
                         {"name": "shop", "modules": 2, "features": 3, "row": True})
        self.assertEqual(semantic.repo_map(str(context), URL)["map"], DRAFT)
        self.assertEqual(yamlite.load((context / "repos.yaml").read_text()),
                         {"other": {"url": "https://github.com/acme/other"}, "shop": {"url": URL}})
        self.assertTrue((context / "repos.yaml").read_text().startswith("# rows\n"))  # appended, never rewritten

        with self.assertRaises(ContextError) as again:
            sketch.write(str(context), URL, str(clone))
        self.assertIn("exists: map never writes over a map", str(again.exception))
        with self.assertRaises(ContextError) as clash:
            sketch.write(str(context), "https://github.com/someone/shop", str(clone))
        self.assertIn("already names shop for https://github.com/acme/shop: give another name", str(clash.exception))
        named = sketch.write(str(context), "https://github.com/someone/shop", str(clone), name="shop2")
        self.assertTrue(named["file"].endswith("shop2/semantic.yaml"))

    def test_s1_context_map_folder_map_makes_a_missing_folder_and_reading_still_refuses_one(self):
        """s1.context.map-folder: map drafts into a context folder that does not exist yet by making it with its
        parents; a path that is a file is refused; now and where (folder_of without make) still refuse a missing
        folder."""
        clone, base = tree(self, CODE), tree(self, {"afile": "x\n"})
        missing = base / "new" / "context"
        with self.assertRaises(ContextError) as reading:
            semantic.folder_of(str(missing))
        self.assertIn("is no folder on this machine", str(reading.exception))
        done = sketch.write(str(missing), URL, str(clone))
        self.assertTrue(missing.is_dir())
        self.assertEqual(semantic.repo_map(str(missing), URL)["file"], done["file"])
        with self.assertRaises(ContextError) as onto_file:
            sketch.write(str(base / "afile"), URL, str(clone))
        self.assertIn("is no folder on this machine", str(onto_file.exception))
        self.assertEqual((base / "afile").read_text(), "x\n")

    def test_doesline_first_sentence_joined_cut_and_plain(self):
        """p262.doesline: a wrapped first sentence is joined; one over 200 characters is cut with ...; a one-line
        docstring with no period is kept."""
        clone = tree(self, {"a/one.py": '"""Wraps over\ntwo lines. Then more."""\n',
                            "a/two.py": '"""' + "word " * 60 + 'end."""\n',
                            "a/three.py": '"""No period here"""\n'})
        feats = sketch.draft(clone, URL)["modules"]["a"]["features"]
        self.assertEqual(feats["one"]["does"], "Wraps over two lines.")
        self.assertEqual(feats["two"]["does"], ("word " * 60)[:200] + "...")
        self.assertEqual(feats["three"]["does"], "No period here")


if __name__ == "__main__":
    unittest.main()
