"""Acceptance tests of the digest child (locked): the orchestra digest names a run and each child's branch by the run's
number (tickets.number, the rootId a revision keeps), as spawn names the branches; never by a revision's own number."""
import unittest

from harness.assemble.engine.ports import LedgerPort
from harness.utils.orchestra import cleanup
from harness.utils.plan import tickets
from harness.tests import tree

RUN = {"children": [{"name": "api"}, {"name": "web"}], "repos": {"h": {"url": "https://github.com/o/harness"}}}


def plan(n, rev):
    """An approved delegated plan of number n, revision rev, of draft pd-a."""
    return {"id": n, "plan_id": "pd-a", "rev": rev, "base": "abc", "title": "t", "files": ["a.py"], "tests": [],
            "root": "/r", **RUN}


class DigestAcceptanceTest(unittest.TestCase):
    def setUp(self):
        self.port = LedgerPort(tree(self, {}))
        for n, rev in ((85, 1), (86, 2)):  # plan 86 revises run 85
            self.port.write(lambda con, rec, n=n, rev=rev: tickets.open_plan(con, "s1", plan(n, rev)))

    def test_ac1_the_first_line_names_the_run_number(self):
        lines = cleanup.digest(self.port, "s1").splitlines()
        self.assertTrue(lines[0].startswith("Plan 85 "), lines[0])
        self.assertEqual(len(lines), 3)

    def test_ac2_each_child_line_names_the_branch_spawn_made(self):
        text = cleanup.digest(self.port, "s1")
        for name in ("api", "web"):
            with self.subTest(name=name):
                self.assertIn(f"orch/p85/{name}", text)
        self.assertNotIn("orch/p86", text)


if __name__ == "__main__":
    unittest.main()
