"""s1.branch (plan 192): a plan the form approves on a protected branch or a detached HEAD gets a branch of its own,
plan/p<N>-<the desk id's last 6 hex>, made at HEAD by the harness (utils/plan/branching.py); a parent's plan and a plan
on a branch of its own are left as they are. step_done and push on a detached HEAD refuse, naming that move: the fresh
session of plan 190 committed its plan 191 on a detached HEAD, and its push refusal named no next step."""
import unittest

from harness.assemble.engine.ports import LedgerPort
from harness.utils.contracts import YES
from harness.utils.git.branches import current
from harness.utils.git.run import git
from harness.utils.plan import branching, desk, tickets
from harness.utils.plan.approval import approvals
from harness.utils.plan.ship import ShipError, git_push
from harness.utils.plan.steps import StepError, step_done
from harness.utils.plan.verify import verify
from harness.tests.e2e import copy_tree, git_repo


class BranchTest(unittest.TestCase):
    def setUp(self):
        self.port = LedgerPort(copy_tree(self))
        self.port.touch_session("s1")
        self.repo = git_repo(self, {"a.py": "X = 1\n"})  # on the branch work

    def approve(self):
        """Present and approve a light plan of a.py in the repository; the approval's notes."""
        items = {**desk.normalize(desk.clean({"title": "Set the value", "what": ["w"], "files": ["a.py"]})),
                 "root": str(self.repo)}
        self.plan_id, _, q = self.port.present(items, sid="s1")
        return approvals(self.port, "s1", {q: YES})

    def expected(self):
        ticket = self.port.ticket("s1")
        return f"plan/p{tickets.number(ticket)}-{ticket['draft'][-6:]}"

    def test_s1_branch_made_on_main_or_a_detached_head_and_left_alone_elsewhere(self):
        """s1.branch.made: on main, and on a detached HEAD, the approval makes plan/p<N>-<hex> at HEAD and keeps the
        changes not committed yet; on a branch of its own nothing moves; a parent's plan is left as it is."""
        for start in ("main", "detached"):
            with self.subTest(start=start):
                self.setUp()
                if start == "main":
                    git(self.repo, "branch", "-m", "work", "main")
                else:
                    git(self.repo, "checkout", "-q", "--detach")
                head = git(self.repo, "rev-parse", "HEAD").strip()
                (self.repo / "a.py").write_text("X = 2\n", encoding="utf-8")  # a change not committed yet
                notes = "\n".join(self.approve())
                self.assertEqual(current(self.repo), self.expected())
                self.assertIn(f"The harness made the plan's branch {self.expected()} at {head[:12]}", notes)
                self.assertEqual(git(self.repo, "rev-parse", "HEAD").strip(), head)
                self.assertEqual((self.repo / "a.py").read_text(encoding="utf-8"), "X = 2\n")
        self.setUp()
        self.assertNotIn("made the plan's branch", "\n".join(self.approve()))  # on work, its own branch
        self.assertEqual(current(self.repo), "work")
        git(self.repo, "checkout", "-q", "--detach")
        self.port.write(lambda con, rec: tickets.save(con, {**tickets.latest(con, "s1"), "plan": {
            **tickets.latest(con, "s1")["plan"], "children": [{"name": "kid"}]}}))
        self.assertEqual(branching.made(self.port, "s1"), [])  # a parent's control branch flow stays its own
        self.assertEqual(current(self.repo), "")
        fresh = git_repo(self, {"a.py": "X = 1\n"})
        git(fresh, "checkout", "-q", "--orphan", "main")  # a new repository: no commit on main yet
        self.port.write(lambda con, rec: tickets.save(con, {**tickets.latest(con, "s1"), "plan": {
            **tickets.latest(con, "s1")["plan"], "children": [], "root": str(fresh)}}))
        self.assertEqual(branching.made(self.port, "s1"), [])  # its root commit is made on main (s1.first-commit)
        self.assertEqual(current(fresh), "main")

    def test_s1_branch_move_named_step_done_and_push_on_a_detached_head_name_the_branch_to_make(self):
        """s1.branch.move-named: step_done and push on a detached HEAD refuse and name git switch -c plan/p<N>-<hex>."""
        self.approve()  # on work: no branch made
        git(self.repo, "checkout", "-q", "--detach")
        (self.repo / "a.py").write_text("X = 2\n", encoding="utf-8")
        verify(self.port, [], self.plan_id)
        move = f"git switch -c {self.expected()}"
        with self.assertRaises(StepError) as refused:
            step_done(self.port, "s1", "Set X")
        self.assertIn("a detached HEAD is not a branch of the plan", str(refused.exception))
        self.assertIn(move, str(refused.exception))
        git(self.repo, "switch", "-q", "work")
        step_done(self.port, "s1", "Set X")  # the last step: the plan is in Deliver
        git(self.repo, "checkout", "-q", "--detach")
        with self.assertRaises(ShipError) as refused:
            git_push(self.port, "s1", lambda repo, words: None)
        self.assertIn("a detached HEAD is not a branch of the plan", str(refused.exception))
        self.assertIn(move, str(refused.exception))


if __name__ == "__main__":
    unittest.main()
