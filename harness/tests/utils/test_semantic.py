"""The context folder (harness/utils/context/semantic.py): a folder given by path or setting yields a repository's map,
found by its URL in any form; each missing or broken piece says what to make."""
import unittest
from unittest import mock

from harness.tests import tree
from harness.utils.context import semantic
from harness.utils.context.semantic import ContextError

REPOS = "shop:\n  url: https://github.com/acme/shop\n  base: main\nbare:\n  url: https://github.com/acme/bare\n"
MAP = "repo: https://github.com/acme/shop\nmodules:\n  plan:\n    does: the one way work is approved\n"


class SemanticTest(unittest.TestCase):
    def folder(self, files=None):
        return tree(self, files if files is not None else {"repos.yaml": REPOS, "shop/semantic.yaml": MAP})

    def message(self, call, *args):
        with self.assertRaises(ContextError) as caught:
            call(*args)
        return str(caught.exception)

    def test_s2_context_load_a_folder_by_path_or_setting_gives_a_map_found_by_url(self):
        """s2.context.load: the folder comes from the path, else HARNESS_CONTEXT; the repository is found by its URL
        in any form (https, ssh, a proxy remote); the map is its semantic.yaml."""
        folder = self.folder()
        for url in ("https://github.com/acme/shop", "git@github.com:acme/shop.git",
                    "http://local_proxy@127.0.0.1:9/git/Acme/Shop"):
            found = semantic.repo_map(str(folder), url)
            self.assertEqual((found["name"], found["row"]["base"]), ("shop", "main"), url)
            self.assertEqual(found["map"]["modules"]["plan"]["does"], "the one way work is approved")
        with mock.patch.dict("os.environ", {semantic.SETTING: str(folder)}):
            self.assertEqual(semantic.repo_map("", "https://github.com/acme/shop")["name"], "shop")

    def test_s2_context_load_each_missing_piece_says_what_to_make(self):
        """s2.context.load: no folder, a path that is no folder, no row, no map, a row with no url and broken YAML
        each name what to make."""
        folder = self.folder()
        with mock.patch.dict("os.environ", {semantic.SETTING: ""}):
            self.assertIn("no context folder: give path", self.message(semantic.folder_of, ""))
        self.assertIn("is no folder on this machine", self.message(semantic.folder_of, str(folder / "nope")))
        self.assertIn("has no row for acme/other: run context map",
                      self.message(semantic.repo_map, str(folder), "https://github.com/acme/other"))
        self.assertIn("semantic.yaml is missing: run context map",
                      self.message(semantic.repo_map, str(folder), "https://github.com/acme/bare"))
        broken = self.folder({"repos.yaml": "shop:\n  base: main\n"})
        self.assertIn("the row shop needs a url", self.message(semantic.repo_map, str(broken), "acme/shop"))
        bad = self.folder({"repos.yaml": REPOS, "shop/semantic.yaml": "modules:\n\tplan: x\n"})
        self.assertIn("line 2: a tab", self.message(semantic.repo_map, str(bad), "https://github.com/acme/shop"))

    def test_s2_context_where_rank_a_name_match_comes_before_a_mention(self):
        """s2.context.where-rank: an entry whose name holds the words is listed above one that only mentions them,
        though the mention comes first in the map; ties keep the map's order."""
        rmap = {"name": "shop", "file": "f", "map": {"modules": {
            "gear": {"features": {"commit": {"does": "what a commit made by step_done holds"},
                                  "stepcount": {"does": "counts the steps"}}},
            "plan": {"features": {"steps": {"does": "step_done commits the current step"}}}}}}
        hits = [line.split(":")[0] for line in semantic.where(rmap, "step done") if not line.startswith(" ")]
        self.assertEqual(hits, ["plan.steps", "gear.commit", "gear.stepcount"])

    def test_s1_context_why_ac_a_feature_is_found_by_name_by_code_and_by_its_why_and_ac(self):
        """s1.context.why-ac: a feature is found by its full or short name (a short name two modules share finds
        none), by a path of its code, and where finds words in its why and ac."""
        steps = {"does": "ends a step", "why": "every step is proven before it is kept",
                 "ac": ["a step with no test is refused"], "code": ["src/plan/steps.py"]}
        rmap = {"name": "shop", "file": "f", "map": {"modules": {
            "plan": {"features": {"steps": steps, "verify": {"code": ["src/plan/verify.py"]}}},
            "web": {"features": {"verify": {"code": ["web/verify.js"]}}}}}}
        self.assertIs(semantic.feature(rmap, "plan.steps"), steps)
        self.assertIs(semantic.feature(rmap, "steps"), steps)
        self.assertIsNone(semantic.feature(rmap, "verify"))  # two modules hold one
        self.assertIsNone(semantic.feature(rmap, "nothing"))
        self.assertEqual([n for n, _ in semantic.features_of(rmap, ["src/plan/steps.py", "web/verify.js"])],
                         ["plan.steps", "web.verify"])
        self.assertTrue(semantic.where(rmap, "proven")[0].startswith("plan.steps: ends a step"))
        self.assertTrue(semantic.where(rmap, "refused")[0].startswith("plan.steps: ends a step"))


if __name__ == "__main__":
    unittest.main()
