"""h10.maint-grant: utils/maint/grant.py and entry/hook.py read the same rows the same way."""
import importlib.util
import json
import re
import time
import unittest

from harness.utils.ledger import mask
from harness.utils.maint import grant
from harness.utils.plan import files
from harness.tests import CODE_DIR, entry_of, tree

HOOK = (entry_of(CODE_DIR, "hook")).read_text(encoding="utf-8")


def rows_of(*texts):
    return lambda sql, args: [{"text": t, "why": "w"} for t in texts[:1]]


class GrantTest(unittest.TestCase):
    def test_the_hook_reads_the_same_rows(self):
        self.assertIn(f'GRANT = "{grant.KIND}"', HOOK)
        self.assertIn(f'LATEST = "{grant.LATEST}"', HOOK)
        self.assertIn(f"MAX_MINUTES = {grant.MAX_MINUTES}", HOOK)
        hook_question = re.search(r'PAUSE = re.compile\("(.*)"\)', HOOK).group(1).encode().decode("unicode_escape")
        self.assertEqual(hook_question, grant.QUESTION.pattern)

    def test_the_hook_masks_the_shapes_the_ledger_masks(self):
        """s7.grant.trace: the trace of the hook (standard library only) redacts what utils/ledger/mask.py redacts."""
        spec = importlib.util.spec_from_file_location("harness_hook_entry", entry_of(CODE_DIR, "hook"))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.assertEqual([(p.pattern, p.flags) for p in module.SECRET_SHAPES],
                         [(p.pattern, p.flags) for p in mask.SECRETS.values()])
        self.assertEqual(module.REDACTED, mask.REDACTED)
        payload = {"tool_input": {"command": "ls\nAKIA" + "A" * 16, "description": "List it", "other": "x"}}
        self.assertEqual(module.summary(payload), {"command": "ls\n[redacted]", "description": "List it"})

    def test_a_grant_lasts_until_its_end_and_never_past_the_longest(self):
        now = 1000.0
        self.assertIsNone(grant.active(rows_of(), now))
        self.assertEqual(grant.active(rows_of(json.dumps({"until": now + 60})), now)["until"], now + 60)
        for text in (json.dumps({"until": now - 1}), json.dumps({"until": now + 121 * 60}), "{", "[]"):
            with self.subTest(text=text):
                self.assertIsNone(grant.active(rows_of(text), now))
        self.assertIsNotNone(grant.active(rows_of(json.dumps({"until": time.time() + 5}))))


class ChildScopeTest(unittest.TestCase):
    """The plan doors' grant of a file (utils/plan/grants.py) in a child session: its scope is its card's."""

    def port(self, record):
        child = {"name": "api", "plan": 7, "record": record,
                 "card": {"change": ["app/orders.py", "app/views/"], "tests": ["tests/test_orders.py"],
                          "acTests": ["tests/test_orders_ac.py"]}}
        return type("Port", (), {"ticket": lambda self, sid: {"child": child}})()

    def test_a_registered_child_adds_only_files_of_its_scope(self):
        """s3.child.scope: change and tests (a folder holds its files) pass; anything else is refused with the issue."""
        from harness.utils.plan import grants
        port = self.port({"issue": {"number": 41}})
        for rel in ("app/orders.py", "app/views/list.py", "tests/test_orders.py"):
            grants.not_locked(port, "c1", rel)  # no refusal
        with self.assertRaisesRegex(grants.DoorError, r"app/other\.py is outside the scope of issue #41"):
            grants.not_locked(port, "c1", "app/other.py")
        with self.assertRaisesRegex(grants.DoorError, "acceptance test the orchestrator locked"):
            grants.not_locked(port, "c1", "tests/test_orders_ac.py")
        grants.not_locked(self.port({}), "c1", "app/other.py")  # a child without an issue keeps the old doors

    def test_a_registered_child_adds_any_test_file_of_its_unit(self):
        """p96.freetests.ac2: an older test file outside the card passes the scope check of a child with an issue; a
        code file outside it is still refused, and the refusal names it."""
        from harness.utils.plan import grants
        port = self.port({"issue": {"number": 41}})
        grants.not_locked(port, "c1", "harness/tests/utils/test_old.py")  # no refusal
        with self.assertRaisesRegex(grants.DoorError, r"harness/utils/x\.py is outside the scope of issue #41"):
            grants.not_locked(port, "c1", "harness/utils/x.py")


class IsTestTest(unittest.TestCase):
    def test_is_test_names_the_test_files_only(self):
        """p96.freetests.ac4: tests/a.py, src/test_a.py, a_test.go, a.spec.ts are tests; src/a.py and testing.md are not."""
        for rel in ("tests/a.py", "src/test_a.py", "a_test.go", "a.spec.ts", "harness/tests/utils/test_old.py"):
            with self.subTest(rel=rel):
                self.assertTrue(files.is_test(rel))
        for rel in ("src/a.py", "testing.md", "contest.py"):
            with self.subTest(rel=rel):
                self.assertFalse(files.is_test(rel))


class FreeTestsTest(unittest.TestCase):
    """A child's plan frees its unit's test files (freeTests) but never its locked acceptance tests (lockedTests); a
    plan with no freeTests keeps the old gate (p96.freetests.ac5)."""
    CHILD = {"files": ["app/orders.py"], "tests": ["tests/test_orders.py"], "freeTests": True,
             "lockedTests": ["tests/test_orders_ac.py"]}

    def test_a_child_writes_any_test_of_its_unit_but_no_code_outside_its_card(self):
        """p96.freetests.ac1: a Write of an older test outside the card is allowed; a code file outside it is refused
        and the refusal names the file."""
        from harness.gear.translate.planfiles import PlanPaths
        from harness.utils.contracts import RULE_ACTIONS, Event
        root = str(tree(self, {})).replace("\\", "/")
        plan = {**self.CHILD, "root": root, "plan_id": "pd-x", "id": 1}
        self.assertTrue(files.allows(plan, "harness/tests/utils/test_old.py"))
        self.assertFalse(files.allows(plan, "tests/test_orders_ac.py"))  # locked: never written
        writes = {}
        for rel in ("harness/tests/utils/test_old.py", "harness/utils/x.py"):
            facts = {"plan": plan, "state_dir": root + "/.state", "writes": [f"{root}/{rel}"]}
            actions = PlanPaths().translate(Event("PreToolUse", "Write", {"file_path": f"{root}/{rel}"}, "c1", root),
                                            facts)[RULE_ACTIONS]
            writes[rel] = next(a for a in actions if a["kind"] == "write")
        self.assertTrue(writes["harness/tests/utils/test_old.py"]["in_plan"])
        self.assertFalse(writes["harness/utils/x.py"]["in_plan"])
        self.assertIn(f"{root}/harness/utils/x.py is not a file of plan pd-x", writes["harness/utils/x.py"]["details"]["in_plan"])

    def test_step_done_would_commit_an_older_test_the_child_changed(self):
        """p96.freetests.ac1: the older test a child changed is one of the changed files its step commits."""
        from harness.tests.e2e import git_repo
        from harness.utils.plan.verify import dirty
        repo = git_repo(self, {"harness/tests/utils/test_old.py": "def test_old():\n    assert 1\n"})
        (repo / "harness/tests/utils/test_old.py").write_text("def test_old():\n    assert 2\n", encoding="utf-8")
        plan = {**self.CHILD, "root": str(repo)}
        self.assertEqual(dirty(plan), ["harness/tests/utils/test_old.py"])
        self.assertEqual(dirty({**plan, "freeTests": False}), [])  # a plan with no free tests commits none of them

    def test_a_plan_with_no_free_tests_refuses_a_test_outside_it(self):
        """p96.freetests.ac5: a session that is no child keeps the old gate: a test file outside its plan is refused."""
        plan = {"files": ["app/orders.py"], "tests": ["tests/test_orders.py"]}
        self.assertFalse(files.allows(plan, "harness/tests/utils/test_old.py"))
        self.assertTrue(files.allows(plan, "tests/test_orders.py"))


if __name__ == "__main__":
    unittest.main()
