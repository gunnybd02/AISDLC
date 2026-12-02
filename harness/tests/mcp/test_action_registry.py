"""h3.three-tools: the actions of the server, read from their files. The doctor checks each against its entry (block,
name, effect, ports), and each write action against its allow row (plan 230: no pinned list to keep by hand)."""
import json
import shutil
import unittest

from harness.assemble.engine.checks import action_problems, rule_problems
from harness.assemble.engine.loader import Loader
from harness.utils.contracts import READ, WRITE
from harness.tests import CODE_DIR, tree

RULES = CODE_DIR / "harness" / "gear" / "rules"


def entries():
    """(block, name, class) of every action of the tree."""
    return [e for f in Loader(CODE_DIR).action_files() for e in Loader.actions(f)]


class Flipped:
    """An action class read as another effect."""

    def __init__(self, effect):
        self.effect = effect


class ActionRegistryTest(unittest.TestCase):
    def test_s1_actions_rule_check_each_write_action_has_its_allow_row_and_each_row_a_write_action(self):
        """s1.actions.rule-check (plan 230): the tree is clean; a rules folder missing one allow row, one with a row for
        no action, and a write action read as a read one (its row now stale) are each a problem."""
        found = entries()
        self.assertEqual(rule_problems(CODE_DIR, found), [])
        self.assertGreater(sum(1 for _, _, c in found if c.effect == WRITE), 40)
        rules = tree(self, {})
        shutil.copytree(RULES, rules / "rules")
        path = rules / "rules" / "actions.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data["rules"] = [r for r in data["rules"] if r["code"] != "action.report.load"]
        extra = dict(next(r for r in data["rules"] if r["code"] == "action.report.analyze"), code="action.report.gone")
        extra["when"] = {"kind": "mcp_action", "name": "report.gone"}
        data["rules"].append(extra)
        path.write_text(json.dumps(data), encoding="utf-8")
        self.assertEqual(rule_problems(CODE_DIR, found, rules / "rules"), [
            "write action report.load has no allow row action.report.load in gear/rules",
            "rule action.report.gone names no write action"])
        flipped = [(b, n, Flipped(READ) if f"{b}.{n}" == "plan.merge" else c) for b, n, c in found]
        self.assertEqual(rule_problems(CODE_DIR, flipped), ["rule action.plan.merge names no write action"])

    def test_the_lock_action_is_gone_from_the_actions_and_their_rules(self):
        """p141.lockparent.ac1: AC1: no orchestra.lock in the actions or their rules; tickets locks nothing first."""
        import inspect
        import json
        from harness.mcp.actions import orchestra
        self.assertNotIn("orchestra.lock", {f"{b}.{n}" for b, n, _ in entries()})
        rules = json.loads((CODE_DIR / "harness" / "gear" / "rules" / "actions.json").read_text(encoding="utf-8"))["rules"]
        self.assertEqual([r["code"] for r in rules if "orchestra.lock" in r["code"]], [])
        self.assertNotIn("locked", inspect.getsource(orchestra.Tickets))
        self.assertNotIn("locked", inspect.getsource(orchestra.Spawn))

    def test_each_action_matches_its_entry(self):
        self.assertEqual(action_problems(entries()), [])


if __name__ == "__main__":
    unittest.main()
