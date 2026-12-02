"""Takeover (plan 226, utils/plan/takeover.py): a new session carries an old session's open plan on after the user's
Approve. The old session old1 works in its own ledger: its plan approved, step 1 done and pushed to a bare test origin
(stepush); its ledger is then this session's memory, as the join of its copy leaves it. This session s9 takes it over."""
import shutil
import unittest

from harness.assemble.engine.ports import LedgerPort
from harness.tests import tree
from harness.tests.e2e import copy_tree, git_repo
from harness.utils.contracts import YES
from harness.utils.git.run import git
from harness.utils.ledger import store
from harness.utils.ledger.join import memory_of
from harness.utils.plan import desk, takeover, tickets
from harness.utils.plan.approval import approvals
from harness.utils.plan.steps import step_done
from harness.utils.plan.verify import verify
from harness.utils.sessions import names

TEST = "import unittest\n\nclass T(unittest.TestCase):\n    def test_x(self):\n        pass\n"
PLAN = {"title": "Set the values", "what": ["X and B become 2"], "files": [], "tests": [], "steps": [
    {"commit": "Set A", "points": ["a"], "files": ["a.py"], "tests": ["test_a.py"],
     "behaviors": [{"id": "sets-a", "what": "a is 2", "how": "unit test", "why": "w", "test": "test_a.py"}]},
    {"commit": "Set B", "points": ["b"], "files": ["lib/*.py"]}]}
UNITTEST = ["{python}", "-m", "unittest", "discover", "-s", "."]


def judge_of(claude_dir):
    """The rules' verdict on a git command, as the MCP server wires it."""
    from harness.assemble.engine.build import items_of
    from harness.assemble.engine.wire_mcp import ports_of
    return ports_of(items_of(claude_dir), claude_dir)["git_judge"]


class TakeoverTest(unittest.TestCase):
    def setUp(self):
        self.origin = tree(self, {})
        git(self.origin, "init", "-q", "--bare")
        self.repo = git_repo(self, {"a.py": "X = 1\n", "test_a.py": TEST, "lib/b.py": "B = 1\n"})
        git(self.repo, "remote", "add", "origin", str(self.origin))
        self.old_dir = copy_tree(self)
        self.old = LedgerPort(self.old_dir)
        self.me_dir = copy_tree(self)
        self.port = LedgerPort(self.me_dir)
        self.port.touch_session("s9")

    def old_step(self):
        """old1: its plan approved, step 1 done and pushed, its title kept; its ledger joined as this one's memory."""
        normal = {**desk.normalize(desk.clean(PLAN)), "root": str(self.repo)}
        self.plan_id, _, q = self.old.present(normal, sid="old1")
        approvals(self.old, "old1", {q: YES})
        (self.repo / "a.py").write_text("X = 2\n", encoding="utf-8")
        verify(self.old, UNITTEST, self.plan_id)
        self.assertIn("Pushed work", step_done(self.old, "old1", "Set A", git_judge=judge_of(self.old_dir)))
        self.old.write(lambda con, rec: store.note(con, names.TITLE, "session", "session_01OLD", "Old", "old1", 2))
        shutil.copy(self.old.path, memory_of(self.port.path))
        return git(self.repo, "rev-parse", "HEAD").strip()

    def refused(self, why, sid="old1"):
        with self.assertRaises(takeover.TakeoverError) as caught:
            takeover.found(self.port, "s9", sid)
        self.assertIn(why, str(caught.exception))

    def kept_ticket(self, sid, **change):
        """old1's ticket kept in this ledger as another session's, changed."""
        old = takeover.held(self.port, "old1")[0]
        body = {**old, "id": f"t-{sid}", "sid": sid, **change}
        self.port.write(lambda con, rec: tickets.save(con, body))

    def test_s2_takeover_present_the_old_plan_waits_here_under_its_desk_id(self):
        """s2.takeover.present: the old plan waits here for the form under its own desk id, with its items and no
        approval's keys; a note keeps its work: the old session and platform id, the branch it pushed and its head,
        and the ticket's commits and step."""
        sha = self.old_step()
        got = takeover.found(self.port, "s9", "old1")
        self.assertEqual((got["branch"], got["head"], got["platform"]), ("work", sha, "session_01OLD"))
        desk_id, rev, items, lines = takeover.present(self.port, "s9", "old1", got)
        self.assertEqual((desk_id, rev, items["title"]), (self.plan_id, 1, "Set the values"))
        self.assertFalse({"base", "sha", "type", "grants"} & set(items))
        self.assertEqual([w["sid"] for w in self.port.waiting() if w["plan_id"] == desk_id], ["s9"])
        self.assertIsNone(tickets.in_force(self.port, "s9"))  # nothing opens before the user's Approve
        self.assertIn("1 of 2 steps done, its branch work on origin at " + sha[:12], lines[0])
        self.assertIn("archives that session", lines[1])
        work = takeover.kept(self.port, "s9", desk_id)
        self.assertEqual((work["sid"], work["platform"], work["branch"], work["head"], work["number"]),
                         ("old1", "session_01OLD", "work", sha, 1))
        self.assertEqual((work["ticket"]["commits"], work["ticket"]["step"]), ([sha], 1))

    def test_s2_takeover_refused_with_why(self):
        """s2.takeover.refused: this session's own sid, a session held nowhere, no plan in force, a crew, no clone, a
        plan in force here, and origin's branch not at the copy's last commit are each refused with why."""
        self.refused("this session's own plan", sid="s9")
        self.refused("in neither the ledger nor the memory")
        self.old_step()
        self.port.write(lambda con, rec: tickets.save(con, {**tickets.blank("old2"), "state": tickets.CLOSED}))
        self.refused("has no plan in force", sid="old2")
        self.kept_ticket("old3", crew={"kid": {"state": "running"}})
        self.refused("has children or lanes", sid="old3")
        self.kept_ticket("old4", plan={**takeover.held(self.port, "old1")[0]["plan"], "root": str(tree(self, {}))})
        self.refused("is no clone here", sid="old4")
        git(self.repo, "commit", "-q", "--allow-empty", "-m", "a step the copy does not know")
        git(self.repo, "push", "-q", "origin", "work")
        self.refused("load the old session's newer copy")
        normal = {**desk.normalize(desk.clean(PLAN)), "root": str(self.repo)}
        _, _, q = self.port.present(normal, sid="s9")
        approvals(self.port, "s9", {q: YES})
        self.refused("this session has plan 1 in force")

    def take(self):
        """A new machine: the clone made again at the same folder; then the takeover presented and approved."""
        shutil.rmtree(self.repo)
        git(self.repo.parent, "clone", "-q", str(self.origin), str(self.repo))
        for key, value in (("user.name", "t"), ("user.email", "t@t")):
            git(self.repo, "config", key, value)
        normal = {**desk.normalize(desk.clean(PLAN)), "root": str(self.repo)}
        _, _, other = self.port.present(normal, sid="s5")  # another plan first: this ledger's next number is 2
        approvals(self.port, "s5", {other: YES})
        desk_id, _, _, _ = takeover.present(self.port, "s9", "old1", takeover.found(self.port, "s9", "old1"))
        question = [w["question"] for w in self.port.waiting() if w["plan_id"] == desk_id][0]
        return desk_id, approvals(self.port, "s9", {question: YES})

    def test_s3_takeover_carry_the_next_step_commits_on_the_old_branch(self):
        """s3.takeover.carry: after the Approve the ticket keeps the old number, step, commits and base; a fresh clone
        is on the old branch at origin's head; the next step_done commits there and pushes it."""
        sha = self.old_step()
        base = takeover.held(self.port, "old1")[0]["plan"]["base"]
        desk_id, notes = self.take()
        ticket = self.port.ticket("s9")
        self.assertEqual((tickets.number(ticket), ticket["plan"]["id"], ticket["step"], ticket["commits"]),
                         (1, 2, 1, [sha]))
        self.assertEqual((ticket["plan"]["base"], ticket["tookFrom"]["sid"]), (base, "old1"))
        self.assertEqual(git(self.repo, "branch", "--show-current").strip(), "work")
        self.assertEqual(git(self.repo, "rev-parse", "HEAD").strip(), sha)
        self.assertIn(f"Plan 1 is taken over from session old1: the clone is on work at {sha[:12]}; step 2 of 2 is "
                      "open.", "\n".join(notes))
        (self.repo / "lib" / "b.py").write_text("B = 2\n", encoding="utf-8")
        verify(self.port, UNITTEST, desk_id)
        said = step_done(self.port, "s9", "Set B", git_judge=judge_of(self.me_dir))
        self.assertIn("Pushed work", said)
        self.assertEqual(git(self.origin, "rev-parse", "work").strip(), git(self.repo, "rev-parse", "HEAD").strip())
        self.assertEqual(self.port.ticket("s9")["phase"], tickets.DELIVER)

    def test_s3_takeover_archive_the_answer_gives_the_old_sessions_archive_call(self):
        """s3.takeover.archive: the Approve's answer gives the archive call of the old session's platform id; with no
        platform id it says the user archives it."""
        self.old_step()
        _, notes = self.take()
        self.assertIn('mcp__claude-code-remote__archive_session {"session_id": "session_01OLD"}', "\n".join(notes))
        self.assertIn("ask the user to archive it in the app", takeover.archive_line(""))
        self.assertEqual(takeover.taken(self.port, "s9"), [])  # once: the ticket keeps where it came from


if __name__ == "__main__":
    unittest.main()
