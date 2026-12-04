"""The map's sync (harness/utils/context/sync.py): the map follows the clone's code from its last checkpoint."""
import json
import subprocess
import unittest

from harness.tests import tree
from harness.utils.context import checkpoints, semantic, sync

URL = "https://github.com/acme/shop"
MAP = """\
repo: https://github.com/acme/shop
modules:
  src/plan:
    path: src/plan/
    does: the plan
    features:
      steps:
        does: Ends a step.
        why: ""
        ac: []
        code: [src/plan/steps.py]
        tests: [tests/test_steps.py]
      verify:
        does: runs the tests by hand
        why: kept as written
        ac: [a rule of the map]
        code: src/plan/verify.py
"""
CODE = {"src/plan/__init__.py": "", "src/plan/steps.py": '"""Ends a step."""\nX = 1\n',
        "src/plan/verify.py": '"""Runs the tests."""\nY = 1\n',
        "tests/test_steps.py": "from plan import steps\n"}
BEHAVIORS = {"version": 1, "behaviors": {
    "s1.steps": {"what": "a step with no test is refused", "why": "every step is proven", "tests":
                 ["tests/test_steps.py#test_it"], "status": "active"},
    "s0.old": {"what": "an old rule", "why": "old", "tests": ["tests/test_steps.py"], "status": "retired"}}}


def git(folder, *words):
    return subprocess.run(["git", "-C", str(folder), "-c", "user.name=t", "-c", "user.email=t@example.com", *words],
                          check=True, capture_output=True, text=True).stdout


class SyncTest(unittest.TestCase):
    def setUp(self):
        self.context = tree(self, {"repos.yaml": f"shop:\n  url: {URL}\n", "shop/semantic.yaml": "# draft\n" + MAP})
        self.clone = tree(self, CODE)
        git(self.clone, "init", "-q", "-b", "main")
        git(self.clone, "remote", "add", "origin", URL + ".git")
        git(self.clone, "add", "-A")
        git(self.clone, "commit", "-q", "-m", "base")
        self.first = self.run_sync()

    def rmap(self):
        return semantic.repo_map(str(self.context), URL)

    def run_sync(self):
        return sync.sync(self.rmap(), str(self.clone), URL, "tester")

    def commit(self, message="change"):
        git(self.clone, "add", "-A")
        git(self.clone, "commit", "-q", "-m", message)

    def entry(self, name):
        return semantic.feature(self.rmap(), name)

    def test_p246_mapsync_ac1_a_renamed_file_moves_its_path_and_nothing_else_changes(self):
        """AC1: a renamed mapped file moves its path in the feature's code and tests, nothing else changes."""
        before = self.rmap()["map"]
        git(self.clone, "mv", "src/plan/steps.py", "src/plan/stages.py")
        git(self.clone, "mv", "tests/test_steps.py", "tests/test_stages.py")
        self.commit()
        done = self.run_sync()
        self.assertEqual(done["renamed"], [("src/plan/steps.py", "src/plan/stages.py"),
                                           ("tests/test_steps.py", "tests/test_stages.py")])
        after = self.rmap()["map"]
        steps = after["modules"]["src/plan"]["features"]["steps"]
        self.assertEqual((steps["code"], steps["tests"]), (["src/plan/stages.py"], ["tests/test_stages.py"]))
        steps["code"], steps["tests"] = ["src/plan/steps.py"], ["tests/test_steps.py"]
        self.assertEqual(after, before)
        self.assertTrue((self.context / "shop" / "semantic.yaml").read_text().startswith("# draft\n"))

    def test_p246_mapsync_ac2_a_new_file_is_drafted_and_a_does_equal_to_the_old_docstring_follows(self):
        """AC2: a new code file gets a draft feature in its folder's module; a does still equal to the old docstring
        follows the new one, one the people changed stays."""
        (self.clone / "src/plan/steps.py").write_text('"""Ends and commits a step."""\nX = 1\n')
        (self.clone / "src/plan/verify.py").write_text('"""Runs all tests."""\nY = 1\n')
        (self.clone / "src/plan/ship.py").write_text('"""Ships it."""\n')
        (self.clone / "src/new").mkdir()
        (self.clone / "src/new/tool.py").write_text("Z = 1\n")
        self.commit()
        done = self.run_sync()
        self.assertEqual(done["added"], ["src/new.tool", "src/plan.ship"])
        self.assertEqual(self.entry("steps")["does"], "Ends and commits a step.")
        self.assertEqual(self.entry("verify")["does"], "runs the tests by hand")
        ship = self.entry("src/plan.ship")
        self.assertEqual((ship["does"], ship["code"], ship["why"], ship["ac"]), ("Ships it.", ["src/plan/ship.py"],
                                                                                 "", []))
        self.assertEqual(self.entry("src/new.tool")["code"], ["src/new/tool.py"])
        self.assertIn("src/new", self.rmap()["map"]["modules"])

    def test_p246_mapsync_ac3_a_behaviour_whose_test_imports_a_touched_file_adds_its_rule_once(self):
        """AC3: a behaviour whose test imports a touched file adds 'what [from id]' to the feature's ac once and fills
        an empty why; a retired one adds nothing; a why already written stays."""
        (self.clone / ".claude/project").mkdir(parents=True)
        (self.clone / ".claude/project/behaviors.json").write_text(json.dumps(BEHAVIORS))
        (self.clone / "src/plan/steps.py").write_text('"""Ends a step."""\nX = 2\n')
        (self.clone / "src/plan/verify.py").write_text('"""Runs the tests."""\nY = 2\n')
        self.commit()
        done = self.run_sync()
        steps = self.entry("steps")
        self.assertEqual(steps["ac"], ["a step with no test is refused [from s1.steps]"])
        self.assertEqual(steps["why"], "every step is proven")
        self.assertEqual(done["ac"], ["src/plan.steps <- s1.steps"])
        self.assertEqual(self.entry("verify")["why"], "kept as written")
        (self.clone / "src/plan/steps.py").write_text('"""Ends a step."""\nX = 3\n')
        self.commit()
        self.assertEqual(self.run_sync()["ac"], [])
        self.assertEqual(self.entry("steps")["ac"], ["a step with no test is refused [from s1.steps]"])

    def test_p246_mapsync_ac4_a_touched_feature_with_no_ac_is_named(self):
        """AC4: a touched feature with no ac that no behaviour covers is named; one with an ac is not."""
        (self.clone / "src/plan/steps.py").write_text('"""Ends a step."""\nX = 2\n')
        (self.clone / "src/plan/verify.py").write_text('"""Runs the tests."""\nY = 2\n')
        (self.clone / "src/plan/ship.py").write_text("W = 1\n")
        self.commit()
        self.assertEqual(self.run_sync()["uncovered"], ["src/plan.steps", "src/plan.ship"])

    def test_p246_mapsync_ac5_each_sync_adds_a_checkpoint_row_and_the_next_reads_only_since(self):
        """AC5: each sync adds a checkpoints.csv row (repo, branch, commit, yaml sha256, at, by); the next sync reads
        only the files changed since."""
        log = self.context / "shop" / "checkpoints.csv"
        self.assertEqual(checkpoints.rows(log)[0]["by"], "tester")
        self.assertEqual(self.first["since"], None)
        self.assertEqual(self.first["files"], 4)
        (self.clone / "src/plan/steps.py").write_text('"""Ends a step."""\nX = 2\n')
        self.commit()
        done = self.run_sync()
        self.assertEqual((done["files"], done["since"]), (1, self.first["commit"]))
        rows = checkpoints.rows(log)
        self.assertEqual(len(rows), 2)
        self.assertEqual(list(rows[1]), checkpoints.COLUMNS)
        self.assertEqual((rows[1]["repo"], rows[1]["branch"], rows[1]["commit"]), ("acme/shop", "main", done["commit"]))
        self.assertEqual(rows[1]["yaml sha256"], semantic.digest(self.rmap()))
        self.assertEqual(self.run_sync()["files"], 0)
        self.assertEqual(len(checkpoints.rows(log)), 3)

    def test_p246_mapsync_ac6_note_sets_why_and_ac_answers_the_old_and_refuses_an_unknown_name(self):
        """AC6: note sets a feature's why and ac and answers the old ones; an unknown name is refused."""
        old = semantic.note(self.rmap(), "steps", "it proves steps", ["a step with no test is refused"])
        self.assertEqual(old, ("", []))
        self.assertEqual(semantic.note(self.rmap(), "src/plan.steps", "", []), ("it proves steps",
                                                                              ["a step with no test is refused"]))
        self.assertEqual(self.entry("steps")["why"], "it proves steps")
        for name in ("billing", "src/plan"):
            with self.assertRaises(semantic.ContextError):
                semantic.note(self.rmap(), name, "x", [])


if __name__ == "__main__":
    unittest.main()
