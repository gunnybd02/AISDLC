"""h3.three-tools: the actions of the server, pinned. A new or lost action changes this list on purpose; the doctor checks
each against its entry (block, name, effect, ports)."""
import unittest

from harness.assemble.engine.checks import action_problems
from harness.assemble.engine.loader import Loader
from harness.utils.contracts import READ, WRITE
from harness.tests import CODE_DIR

PINNED = {
    "health.doctor": READ, "health.items": READ,
    "ledger.db_query": READ, "ledger.plans_settle": WRITE, "ledger.export": WRITE, "ledger.store_status": READ,
    "ledger.usage_backfill": WRITE, "ledger.annotate": WRITE, "ledger.chain_check": READ, "ledger.join": WRITE,
    "ledger.rejoin": WRITE, "ledger.store_every": WRITE,  # plan 219
    "sessions.list": READ, "sessions.start": WRITE, "sessions.message": WRITE, "sessions.handover": WRITE,
    "sessions.close": WRITE, "sessions.rule": WRITE, "sessions.resume": READ,  # plan 212
    "report.mr_cost": WRITE,
    "report.children": WRITE, "report.analyze": WRITE,  # s2.report.analyze-action (plan 227)
    "report.load": WRITE,  # s6.report.load-action (plan 229)
    "maint.grant": READ, "maint.status": READ,
    "plan.plan_present": WRITE, "plan.plan_status": READ, "plan.plan_revise": WRITE, "plan.plan_show": READ,
    "plan.plan_drop": WRITE,
    "plan.merge": WRITE, "plan.takeover": WRITE,  # s2.takeover.action (plan 226)
    "plan.step_done": WRITE, "plan.step_skip": WRITE, "plan.plan_close": READ, "plan.test_add": WRITE,
    "plan.undo": WRITE,
    "verify.run": WRITE,
    "git.run": WRITE, "git.commit": WRITE, "git.push": WRITE, "git.mr_open": WRITE,
    "orchestra.tickets": WRITE, "orchestra.spawn": WRITE, "orchestra.started": WRITE, "orchestra.status": READ, "orchestra.take": WRITE,
    "orchestra.lane": WRITE,
    "orchestra.push": WRITE, "orchestra.question": WRITE, "orchestra.handback": WRITE, "orchestra.check": WRITE,
    "orchestra.accept": WRITE, "orchestra.reject": WRITE, "orchestra.answer": WRITE, "orchestra.forget": WRITE,
    "orchestra.read": READ, "orchestra.close": WRITE, "orchestra.release": WRITE, "orchestra.remove": WRITE,
    "orchestra.digest": READ, "orchestra.doorbell": WRITE, "orchestra.tidy": WRITE,
    "secret.expect": WRITE, "secret.keys": READ, "secret.run": WRITE,
    "lookback.plan": READ, "lookback.trace": READ, "lookback.notes": READ, "lookback.cost": READ,
}


def entries():
    return [e for f in Loader(CODE_DIR).action_files() for e in Loader.actions(f)]


class ActionRegistryTest(unittest.TestCase):
    def test_the_actions_of_the_server_are_the_pinned_ones(self):
        self.assertEqual({f"{b}.{n}": cls.effect for b, n, cls in entries()}, PINNED)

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
