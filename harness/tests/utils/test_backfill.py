"""The registry backfill (harness/utils/context/backfill.py): sync fills empty ac from the behaviour registry."""
import json
import subprocess
import unittest

from harness.tests import tree
from harness.utils.context import backfill, semantic, sync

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
      verify:
        does: Runs.
        why: ""
        ac: []
        code: [src/plan/verify.py]
      ship:
        does: Ships.
        why: ""
        ac: [kept rule]
        code: [src/plan/ship.py]
"""
CODE = {"src/plan/__init__.py": "", "src/plan/steps.py": "X = 1\n", "src/plan/verify.py": "Y = 1\n",
        "src/plan/ship.py": "Z = 1\n",
        "tests/test_steps.py": "from plan import steps\n",
        "tests/test_other.py": "from plan import verify\n",
        "tests/test_ship.py": "from plan import ship\n",
        "tests/test_verify.py": "import json\n"}


def registry(**behaviours):
    return json.dumps({"version": 1, "behaviors": behaviours})


def b(what, tests, status="active"):
    return {"what": what, "why": "w", "tests": tests, "status": status}


def git(folder, *words):
    return subprocess.run(["git", "-C", str(folder), "-c", "user.name=t", "-c", "user.email=t@example.com", *words],
                          check=True, capture_output=True, text=True).stdout


class BackfillTest(unittest.TestCase):
    def setUp(self):
        self.context = tree(self, {"repos.yaml": f"shop:\n  url: {URL}\n", "shop/semantic.yaml": MAP})
        self.clone = tree(self, CODE)
        git(self.clone, "init", "-q", "-b", "main")
        git(self.clone, "remote", "add", "origin", URL + ".git")

    def commit(self, reg=None):
        if reg is not None:
            (self.clone / ".claude/project").mkdir(parents=True, exist_ok=True)
            (self.clone / backfill.REGISTRY).write_text(reg)
        git(self.clone, "add", "-A")
        git(self.clone, "commit", "-q", "-m", "c")
        return git(self.clone, "rev-parse", "HEAD").strip()

    def rmap(self):
        return semantic.repo_map(str(self.context), URL)

    def run_fill(self, sha, ledger=None, counts=False):
        rmap = self.rmap()
        sync.sync(rmap, str(self.clone), URL, "t", None, sha)
        got = backfill.fill(rmap, str(self.clone), URL, sha, "t", ledger)
        return got if counts else got[:2]

    def ac(self, name):
        return semantic.listed(semantic.feature(self.rmap(), name)["ac"])

    def test_p256_backfill_ac1_an_active_behaviour_is_drafted_onto_the_feature_its_test_imports_and_is_named_after(self):
        """AC1: with the registry, an active behaviour's '[from id]' line fills the empty ac of the feature whose
        file its test imports and is named after; an ac that is not empty stays."""
        sha = self.commit(registry(**{"s1.steps": b("a step ends", ["tests/test_steps.py#test_a"]),
                                      "s1.ship": b("ships", ["tests/test_ship.py"])}))
        lines, said = self.run_fill(sha)
        self.assertEqual((lines, said), (["src/plan.steps <- s1.steps"], ""))
        self.assertEqual(self.ac("steps"), ["a step ends [from s1.steps]"])
        self.assertEqual(self.ac("ship"), ["kept rule"])

    def test_p256_backfill_ac2_a_test_not_named_after_the_file_or_not_importing_it_drafts_nowhere(self):
        """AC2: a behaviour whose test is not named after the feature's file, or does not import it, is drafted
        nowhere (an inactive one too)."""
        sha = self.commit(registry(**{"s1.other": b("named other", ["tests/test_other.py"]),
                                      "s1.verify": b("no import", ["tests/test_verify.py"]),
                                      "s1.off": b("retired", ["tests/test_steps.py"], "retired")}))
        lines, said = self.run_fill(sha)
        self.assertEqual((lines, said), ([], ""))
        self.assertEqual((self.ac("steps"), self.ac("verify")), ([], []))

    def test_p256_backfill_ac3_the_registry_is_read_at_the_commit_and_none_drafts_nothing_and_says_so(self):
        """AC3: the registry is read at the sync's commit, not the working tree; with none there, nothing is drafted
        and it is said."""
        first = self.commit()
        (self.clone / ".claude/project").mkdir(parents=True)
        (self.clone / backfill.REGISTRY).write_text(registry(**{"s1.steps": b("a step ends", ["tests/test_steps.py"])}))
        lines, said = self.run_fill(first)
        self.assertEqual(lines, [])
        self.assertIn(f"no registry {backfill.REGISTRY} at {first[:12]}: nothing drafted", said)
        self.assertEqual(self.ac("steps"), [])
        later = self.commit()
        self.assertEqual(self.run_fill(later)[0], ["src/plan.steps <- s1.steps"])

    def test_p262_ledgerfill_ac1_registry_true_drafts_an_active_ledger_behaviour_onto_its_feature(self):
        """AC1: an active ledger behaviour whose test is named after the feature's file and imports it is drafted,
        with no registry file at the commit."""
        sha = self.commit()
        ledger = {"p1.steps": {"what": "a step ends", "tests": ["tests/test_steps.py#test_a"], "status": "active"}}
        lines, said, counts = self.run_fill(sha, ledger, True)
        self.assertEqual(lines, ["src/plan.steps <- p1.steps"])
        self.assertEqual(counts, {"file": 0, "ledger": 1})
        self.assertIn("no registry", said)
        self.assertEqual(self.ac("steps"), ["a step ends [from p1.steps]"])

    def test_p262_ledgerfill_ac2_a_retired_skipped_or_missing_test_behaviour_is_drafted_nowhere(self):
        """AC2: a ledger behaviour retired or skipped, or whose tests are not files at the commit, is drafted
        nowhere."""
        sha = self.commit()
        ok = ["tests/test_steps.py"]
        ledger = {"p1.a": {"what": "a", "tests": ok, "status": "retired"},
                  "p1.b": {"what": "b", "tests": ok, "status": "skipped"},
                  "p1.c": {"what": "c", "tests": ["tests/test_steps.py", "tests/test_gone.py"], "status": "active"}}
        lines, _, counts = self.run_fill(sha, ledger, True)
        self.assertEqual((lines, counts["ledger"]), ([], 0))
        self.assertEqual(self.ac("steps"), [])

    def test_p262_ledgerfill_ac3_an_id_in_the_file_and_the_ledger_is_drafted_once(self):
        """AC3: an id in both the registry file and the ledger is drafted once, from the file."""
        sha = self.commit(registry(**{"s1.steps": b("from file", ["tests/test_steps.py"])}))
        ledger = {"s1.steps": {"what": "from ledger", "tests": ["tests/test_steps.py"], "status": "active"}}
        lines, _, counts = self.run_fill(sha, ledger, True)
        self.assertEqual(lines, ["src/plan.steps <- s1.steps"])
        self.assertEqual(counts, {"file": 1, "ledger": 0})
        self.assertEqual(self.ac("steps"), ["from file [from s1.steps]"])

    def test_p262_ledgerfill_ac4_the_counts_say_how_many_came_from_each_source(self):
        """AC4: fill answers the behaviours taken from the file and from the ledger."""
        sha = self.commit(registry(**{"s1.steps": b("from file", ["tests/test_steps.py"])}))
        ledger = {"p1.ship": {"what": "ships", "tests": ["tests/test_ship.py"], "status": "active"}}
        self.assertEqual(self.run_fill(sha, ledger, True)[2], {"file": 1, "ledger": 1})

    def test_p256_backfill_ac4_a_list_is_cut_at_twenty_names_then_says_how_many_more(self):
        """AC4: at most 20 lines are named, then '(+N more)'."""
        self.assertEqual(backfill.capped(["a"] * 20), ["a"] * 20)
        got = backfill.capped([str(i) for i in range(23)])
        self.assertEqual((len(got), got[-1]), (21, "  (+3 more)"))


if __name__ == "__main__":
    unittest.main()
