"""s4.backlog.ticked (plan 179): orchestra.tidy groups the old harness issues and drafts (utils/orchestra/backlog.py),
answers one form, and closes only the groups the user ticked; a plan open here, a person's issue, a pull request, a
draft touched in the last day and a ready pull request are left alone."""
import calendar
import inspect
import unittest

from harness.assemble.engine import runner
from harness.utils.orchestra import backlog
from harness.tests.utils.test_review import Scenario

NOW = calendar.timegm((2026, 11, 30, 12, 0, 0, 0, 0, 0)) * 1000
OLD, NEW = "2026-11-27T09:30:49Z", "2026-11-30T11:30:00Z"
BLOCK = "Goal\n<!-- harness-issue\n{}\nsha256: " + "0" * 64 + "\n-->"


class Hub:
    """GitHub as tidy reads it: one repository's open issues and pull requests, and each child branch's pull requests
    (orch/p10/a merged, orch/p11/b open and unmerged, the others none); a PATCH is kept."""

    def __init__(self, open_plan):
        self.closed = []
        self.issues = [{"number": 1, "title": "[p10] a: x", "body": BLOCK}, {"number": 2, "title": "[p11] b: y", "body": BLOCK},
                       {"number": 3, "title": "[p12] c: z", "body": BLOCK},
                       {"number": 4, "title": f"[p{open_plan}] d: w", "body": BLOCK},  # its plan is open here
                       {"number": 5, "title": "A person's own issue", "body": "x"},
                       {"number": 6, "title": "[p13] e: v", "body": BLOCK, "pull_request": {}},  # a pull request
                       {"number": 12, "title": "[p14] f: u", "body": "no harness block"}]
        self.pulls = [{"number": 7, "draft": True, "head": {"ref": "orch/p11/b"}, "updated_at": OLD},
                      {"number": 8, "draft": True, "head": {"ref": "plan/p30"}, "updated_at": NEW},  # touched today
                      {"number": 9, "draft": True, "head": {"ref": f"orch/p{open_plan}/d"}, "updated_at": OLD},
                      {"number": 10, "draft": True, "head": {"ref": "feature/x"}, "updated_at": OLD},
                      {"number": 11, "draft": False, "head": {"ref": "orch/p14/f"}, "updated_at": OLD}]  # ready

    def __call__(self, method, path, fields=None):
        if method == "PATCH":
            self.closed.append((path, dict(fields or {})))
            return {}
        if "/issues?state=open" in path:
            return self.issues if path.endswith("page=1") else []
        if "/pulls?state=open" in path:
            return self.pulls if path.endswith("page=1") else []
        if "/pulls?state=all&head=" in path:
            head = path.split("head=", 1)[1].split(":", 1)[1]
            return ([{"merged_at": "2026-11-20T00:00:00Z"}] if head == "orch/p10/a" else
                    [{"merged_at": None, "state": "open"}] if head == "orch/p11/b" else [])
        raise AssertionError(f"{method} {path}")


class BacklogTest(Scenario):
    def test_tidy_asks_one_form_and_closes_only_the_ticked_groups(self):
        hub = Hub(self.plan)
        self.assertIn(self.plan, backlog.open_plans(self.port))
        groups = backlog.survey(hub, ["o/r"], backlog.open_plans(self.port), NOW)
        self.assertEqual({g: [i["number"] for i in items] for g, items in groups.items()},
                         {"merged": [1], "unmerged": [2, 3], "drafts": [7]})
        asked = backlog.run(self.port, "s1", hub, ["o/r"], NOW)
        form = backlog.question(["o/r"], groups)
        self.assertIn(form["question"], asked)
        self.assertEqual([o["label"] for o in form["options"]],
                         ["Issues of merged children (1)", "Issues of unmerged children (2)", "Old drafts (1)", "Keep all"])
        self.assertEqual(hub.closed, [])  # the form closes nothing
        keep = backlog.tidy_accepts(self.port, {form["question"]: "Keep all, Old drafts (1)"})
        self.assertIn("ticked nothing", keep[0])
        self.assertNotIn("Closed", backlog.run(self.port, "s1", hub, ["o/r"], NOW))  # Keep all: the form again
        self.assertEqual(hub.closed, [])
        form = backlog.question(["o/r"], groups)
        notes = backlog.tidy_accepts(self.port, {form["question"]: "Issues of merged children (1), Old drafts (1)"})
        self.assertIn("ticked Issues of merged children, Old drafts", notes[0])
        done = backlog.run(self.port, "s1", hub, ["o/r"], NOW)
        self.assertEqual(hub.closed, [("repos/o/r/issues/1", {"state": "closed", "state_reason": "completed"}),
                                      ("repos/o/r/pulls/7", {"state": "closed"})])
        self.assertIn("- o/r (plan 10): issue #1 is closed (completed).", done)
        self.assertIn("- o/r (plan 11): draft #7 is closed.", done)
        self.assertNotIn("Closed", backlog.run(self.port, "s1", hub, ["o/r"], NOW))  # a tick is used once
        self.assertEqual(len(hub.closed), 2)
        self.assertIn("name the repositories", backlog.run(self.port, "s1", hub, ["not a slug"], NOW))
        self.assertIn("backlog.tidy_accepts", inspect.getsource(runner))  # the hook keeps the ticks


if __name__ == "__main__":
    unittest.main()
