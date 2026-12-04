"""The registry backfill (harness/utils/context/backfill.py): empty ac filled from the behaviour registry by a strict
rule, read at the commit; the cap of an answer's list."""
import json
import subprocess
import unittest

from harness.tests import tree
from harness.utils.context import backfill

REGISTRY = {"behaviors": {
    "p1.steps.ok": {"what": "a step ends green", "status": "active", "tests": ["tests/test_steps.py#test_a"]},
    "p1.steps.old": {"what": "an old rule", "status": "retired", "tests": ["tests/test_steps.py"]},
    "p1.verify.other": {"what": "named elsewhere", "status": "active", "tests": ["tests/test_other.py"]},
    "p1.verify.noimport": {"what": "no import", "status": "active", "tests": ["tests/test_verify.py"]}}}
CODE = {"src/plan/__init__.py": "", "src/plan/steps.py": "X = 1\n", "src/plan/verify.py": "Y = 1\n",
        "tests/test_steps.py": "from src.plan import steps\n", "tests/test_other.py": "from src.plan import verify\n",
        "tests/test_verify.py": "import json\n"}


def git(folder, *words):
    return subprocess.run(["git", "-C", str(folder), "-c", "user.name=t", "-c", "user.email=t@example.com", *words],
                          check=True, capture_output=True, text=True).stdout


def data():
    return {"modules": {"plan": {"features": {
        "steps": {"ac": [], "code": ["src/plan/steps.py"]},
        "verify": {"ac": [], "code": ["src/plan/verify.py"]}}}}}


class BackfillTest(unittest.TestCase):
    def clone(self, registry=True):
        files = dict(CODE)
        if registry:
            files[backfill.REGISTRY] = json.dumps(REGISTRY)
        folder = tree(self, files)
        git(folder, "init", "-q", "-b", "main")
        git(folder, "add", "-A")
        git(folder, "commit", "-q", "-m", "base")
        return folder

    def test_p249_backfill_ac1_registry_true_drafts_an_active_behaviour_from_id(self):
        """AC1: an active behaviour whose test is named after the feature's file and imports it is drafted."""
        folder = self.clone()
        d = data()
        added, note = backfill.fill(d, folder, "HEAD")
        self.assertEqual(added, ["plan.steps <- p1.steps.ok"])
        self.assertEqual(d["modules"]["plan"]["features"]["steps"]["ac"], ["a step ends green [from p1.steps.ok]"])
        self.assertEqual(note, "")

    def test_p249_backfill_ac2_a_test_not_named_after_the_file_or_not_importing_it_is_drafted_nowhere(self):
        """AC2: test_other imports verify but is not named after it; test_verify is named after it, imports nothing;
        a retired behaviour and a feature that keeps an ac are left alone."""
        folder = self.clone()
        d = data()
        backfill.fill(d, folder, "HEAD")
        self.assertEqual(d["modules"]["plan"]["features"]["verify"]["ac"], [])
        kept = data()
        kept["modules"]["plan"]["features"]["steps"]["ac"] = ["mine"]
        self.assertEqual(backfill.fill(kept, folder, "HEAD")[0], [])
        self.assertEqual(kept["modules"]["plan"]["features"]["steps"]["ac"], ["mine"])

    def test_p249_backfill_ac3_the_registry_is_read_at_the_commit_none_drafts_nothing_and_says_so(self):
        """AC3: with no registry at the commit nothing is drafted and the note says so; a registry only in the working
        tree is not read."""
        folder = self.clone(registry=False)
        (folder / backfill.REGISTRY).parent.mkdir(parents=True)
        (folder / backfill.REGISTRY).write_text(json.dumps(REGISTRY))
        d = data()
        added, note = backfill.fill(d, folder, "HEAD")
        self.assertEqual(added, [])
        self.assertIn("no registry (.claude/project/behaviors.json) at ", note)
        self.assertIn("nothing drafted", note)
        self.assertEqual(d["modules"]["plan"]["features"]["steps"]["ac"], [])

    def test_p249_backfill_ac4_a_list_is_cut_at_twenty_then_more(self):
        """AC4: capped keeps 20 lines then one (+N more); 20 or fewer are whole."""
        lines = [f"  x{i}" for i in range(25)]
        out = backfill.capped(lines)
        self.assertEqual(out[:20], lines[:20])
        self.assertEqual(out[20:], ["  (+5 more)"])
        self.assertEqual(backfill.capped(lines[:20]), lines[:20])


if __name__ == "__main__":
    unittest.main()
