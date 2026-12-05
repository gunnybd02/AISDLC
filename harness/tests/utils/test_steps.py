"""h9.step-done: the harness commits a plan step by step: only after what the step owes is proven, only the step's
files, never a secret or on a protected branch; the last step delivers a home plan with no form; a skip gives a step
up; a write in deliver goes back to execute for a fix."""
import json
import unittest

from harness.assemble.engine.ports import LedgerPort
from harness.utils.contracts import YES
from harness.utils.git.run import git
from harness.utils.plan.approval import approvals
from harness.utils.plan.steps import StepError, step_done, step_skip
from harness.utils.plan.verify import verify
from harness.tests import tree
from harness.tests.e2e import copy_tree, git_repo

TEST = "import unittest\n\nclass T(unittest.TestCase):\n    def test_x(self):\n        pass\n"
LIGHT = {"title": "Set the value", "what": ["X becomes 2"], "files": ["a.py"], "tests": ["test_a.py"]}
STEPS = {**LIGHT, "files": [], "tests": [], "steps": [
    {"commit": "Set A", "points": ["a"], "files": ["a.py"], "tests": ["test_a.py"],
     "behaviors": [{"id": "sets-a", "what": "a is 2", "how": "unit test", "why": "w", "test": "test_a.py"}]},
    {"commit": "Set B", "points": ["b"], "files": ["lib/*.py"]}]}


class StepsTest(unittest.TestCase):
    def setUp(self):
        self.claude_dir = copy_tree(self)
        self.repo = git_repo(self, {"a.py": "X = 1\n", "test_a.py": TEST, "other.py": "Y = 1\n", "lib/b.py": "B = 1\n"})
        self.port = LedgerPort(self.claude_dir)

    def approve(self, items):
        from harness.utils.plan import desk
        normal = {**desk.normalize(desk.clean(items)), "root": str(self.repo)}
        plan_id, _, q = self.port.present(normal, sid="s1")
        approvals(self.port, "s1", {q: YES})
        self.plan_id = plan_id

    def verify(self):
        return verify(self.port, ["{python}", "-m", "unittest", "discover", "-s", "."], self.plan_id)

    def write(self, name, text):
        (self.repo / name).write_text(text, encoding="utf-8")

    def refused(self, why, message="Set X"):
        with self.assertRaises(StepError) as caught:
            step_done(self.port, "s1", message)
        self.assertIn(why, str(caught.exception))

    def subjects(self):
        return git(self.repo, "log", "--format=%s").split("\n")[:-1]

    def test_a_light_plan_is_one_step_committed_alone_then_delivered(self):
        self.approve(LIGHT)
        self.write("a.py", "X = 2\n")
        self.write("other.py", "Y = 2\n")  # changed, staged even, but no file of the plan
        git(self.repo, "add", "other.py")
        self.verify()
        said = step_done(self.port, "s1", "Set X")
        self.assertIn("stays open in Deliver", said)  # p102.planmerge.ac1
        self.assertIn("run('plan', 'merge', {pr: <its number>})", said)
        self.assertEqual(git(self.repo, "show", "--name-only", "--format=%s", "HEAD").split(), ["Set", "X", "a.py"])
        self.assertIn("other.py", git(self.repo, "diff", "--cached", "--name-only"))
        ticket = self.port.ticket("s1")
        self.assertEqual((ticket["state"], ticket["phase"], len(ticket["commits"])), ("open", "deliver", 1))
        self.refused("only a step in Execute")

    def test_a_childs_commit_names_its_issue(self):
        """s2.commit.step: "#N <name>: " starts the message once; one that starts with it already is kept."""
        from harness.utils.plan import tickets

        def as_child(con, rec):
            fresh = tickets.latest(con, "s1")
            tickets.save(con, {**fresh, "child": {"name": "api", "record": {"issue": {"number": 41}}}})
        self.approve(STEPS)
        self.port.write(as_child)
        self.write("a.py", "X = 2\n")
        self.verify()
        step_done(self.port, "s1", "Set A")
        self.write("lib/b.py", "B = 2\n")
        self.verify()
        step_done(self.port, "s1", "#41 api: Set B")
        self.assertEqual(self.subjects()[:2], ["#41 api: Set B", "#41 api: Set A"])

    def test_steps_commit_one_by_one_and_the_last_delivers(self):
        self.approve(STEPS)
        self.write("a.py", "X = 2\n")
        self.write("lib/b.py", "B = 2\n")
        self.verify()
        self.refused("step-other-files: lib/b.py")
        git(self.repo, "checkout", "--", "lib/b.py")
        self.verify()
        self.assertIn("Step 1 is done; step 2 of 2 is open", step_done(self.port, "s1", "Set A"))
        self.write("lib/b.py", "B = 2\n")
        self.refused("changed after the last verify: lib/b.py")
        self.verify()
        self.assertIn("stays open in Deliver", step_done(self.port, "s1", "Set B"))
        self.assertEqual(self.subjects()[:2], ["Set B", "Set A"])
        self.assertEqual(len(self.port.rows("SELECT 1 FROM rec_commits")), 2)

    def test_what_a_step_owes(self):
        self.approve({**STEPS, "steps": [{**STEPS["steps"][0], "behaviors": [
            {"id": "sets-a", "what": "a is 2", "how": "h", "why": "w", "test": "test_new.py"}]}, STEPS["steps"][1]]})
        self.write("a.py", "X = 2\n")
        self.verify()
        self.refused("test_new.py is not written yet")
        self.approve({**STEPS, "steps": [{**STEPS["steps"][0], "behaviors": [
            {"id": "sets-a", "what": "a is 2", "how": "h", "why": "w"}]}, STEPS["steps"][1]]})
        self.verify()
        self.refused("has no test")

    def test_a_step_does_not_owe_the_unwritten_test_of_a_later_step(self):
        later = {"commit": "Set B", "points": ["b"], "files": ["lib/*.py"], "tests": ["lib/test_b.py"], "behaviors": [
            {"id": "sets-b", "what": "b is 2", "how": "unit test", "why": "w", "test": "lib/test_b.py"}]}
        self.approve({**STEPS, "steps": [STEPS["steps"][0], later]})
        self.write("a.py", "X = 2\n")
        self.verify()
        self.assertIn("step 2 of 2 is open", step_done(self.port, "s1", "Set A"))  # lib/test_b.py is not written yet
        self.write("lib/b.py", "B = 2\n")
        self.verify()
        self.refused("its test lib/test_b.py is not written yet", "Set B")  # its own step still owes it
        self.write("lib/test_b.py", TEST)
        self.verify()
        self.assertIn("stays open in Deliver", step_done(self.port, "s1", "Set B"))

    def test_a_deletion_already_staged_is_committed(self):
        self.approve({**LIGHT, "files": ["a.py", "other.py"]})
        git(self.repo, "rm", "-q", "other.py")  # staged: in neither the tree nor the index
        self.write("a.py", "X = 2\n")
        self.verify()
        self.assertIn("stays open in Deliver", step_done(self.port, "s1", "Set X and drop other"))
        self.assertEqual(sorted(git(self.repo, "show", "--name-only", "--format=", "HEAD").split()), ["a.py", "other.py"])
        self.assertNotIn("other.py", git(self.repo, "ls-files"))

    def test_no_commit_without_a_green_verify_of_the_current_files(self):
        self.approve(LIGHT)
        self.write("a.py", "X = 2\n")
        self.refused("no green verify")
        self.write("test_a.py", TEST.replace("pass", "self.fail()"))
        self.verify()
        self.refused("no green verify")
        self.write("test_a.py", TEST)
        self.verify()
        self.write("a.py", "X = 3\n")
        self.refused("changed after the last verify: a.py")

    def judge(self):
        from harness.assemble.engine.build import items_of
        from harness.assemble.engine.wire_mcp import ports_of
        return ports_of(items_of(self.claude_dir), self.claude_dir)["commit_judge"]

    def test_no_commit_of_a_secret_an_ai_mark_or_on_a_protected_branch(self):
        self.approve(LIGHT)
        self.write("a.py", "KEY = 'AKIA" + "ABCDEFGHIJKLMNOP'\n")
        self.verify()
        with self.assertRaises(StepError) as caught:
            step_done(self.port, "s1", "Set X", self.judge())
        self.assertIn("A secret never reaches a commit", str(caught.exception))
        self.assertIn("(a.py holds an AWS access key)", str(caught.exception))
        self.write("a.py", "X = 2\n")
        self.verify()
        with self.assertRaises(StepError) as caught:
            step_done(self.port, "s1", "Set X\n\nCo-Authored-By: Claude <noreply@anthropic.com>", self.judge())
        self.assertIn("no AI mark", str(caught.exception))
        git(self.repo, "checkout", "-q", "-b", "main")
        self.refused("step-protected-branch: main")
        self.assertEqual(git(self.repo, "rev-list", "--count", "HEAD").strip(), "1")
        git(self.repo, "checkout", "-q", "work")
        self.assertIn("Deliver", step_done(self.port, "s1", "Set X", self.judge()))

    def test_refusals_before_anything(self):
        self.approve(LIGHT)
        self.refused("step-no-message", message="  ")
        self.verify()
        self.refused("step-nothing-to-commit")
        git(self.repo, "commit", "--allow-empty", "-q", "-m", "moved")
        self.write("a.py", "X = 2\n")
        self.refused("repository moved")

    def moved_head(self):
        self.approve(LIGHT)
        base = git(self.repo, "rev-parse", "HEAD").strip()
        git(self.repo, "commit", "--allow-empty", "-q", "-m", "moved")
        self.write("a.py", "X = 2\n")
        return base, git(self.repo, "rev-parse", "HEAD").strip()

    def test_moved_names_expected_and_found_head(self):  # p262.movedbase.ac1
        base, found = self.moved_head()
        with self.assertRaises(StepError) as caught:
            step_done(self.port, "s1", "Set X")
        self.assertIn(f"expects {base[:12]}, HEAD is {found[:12]}", str(caught.exception))

    def test_moved_parent_names_the_branch(self):  # p262.movedbase.ac2
        from unittest import mock
        from harness.utils.plan import steps as steps_mod, tickets
        base, _ = self.moved_head()
        ticket, plan = tickets.in_force(self.port, "s1")
        with mock.patch.object(steps_mod, "in_force", lambda p, s: (ticket, {**plan, "children": [{"name": "c"}]})):
            with self.assertRaises(StepError) as caught:
                step_done(self.port, "s1", "Set X")
        self.assertIn(f"git switch -c {steps_mod.branching.name(ticket)} {base[:12]}", str(caught.exception))
        with self.assertRaises(StepError) as plain:  # no children: no branch named
            step_done(self.port, "s1", "Set X")
        self.assertNotIn("git switch", str(plain.exception))

    def test_moved_still_says_the_repository_moved(self):  # p262.movedbase.ac3
        self.moved_head()
        self.refused("the repository moved")

    def ask_with(self, rel, text):
        """A child's question commit (wip, plan 116) holding rel, kept in the ticket's asks as work.ask keeps it."""
        from harness.utils.plan import tickets
        self.write(rel, text)
        git(self.repo, "add", rel)
        git(self.repo, "commit", "-q", "-m", "Question 1 of api (plan 7)")
        sha = git(self.repo, "rev-parse", "HEAD").strip()

        def asked(con, rec):
            fresh = tickets.latest(con, "s1")
            tickets.save(con, {**fresh, "asks": list(fresh.get("asks", [])) + [{"n": 1, "text": "q", "at": 1, "sha": sha}]})
        self.port.write(asked)
        return sha

    def test_s1_steps_adopt_question_a_step_its_question_committed_is_done(self):
        """s1.steps.adopt-question (plan 203): a bare step_done adopts the question commit that holds the step's file
        once a green verify saw it: no new commit, the step done with its behaviour active; with no green verify of
        that content it is refused (step-unproven)."""
        self.approve(STEPS)
        sha = self.ask_with("a.py", "X = 2\n")
        self.refused("step-unproven")  # no green verify yet
        self.verify()
        said = step_done(self.port, "s1", "Set A")
        self.assertIn(f"Adopted {sha[:12]} (the commit of your question", said)
        self.assertIn("Step 1 is done; step 2 of 2 is open", said)
        ticket = self.port.ticket("s1")
        self.assertEqual((ticket["stepCommits"]["0"], ticket["commits"][-1]), ([sha], sha))
        self.assertEqual(self.subjects()[0], "Question 1 of api (plan 7)")  # nothing was committed again
        self.assertNotIn("skip", [r["op"] for r in self.port.rows("SELECT op FROM pl_behaviors")])

    def test_s1_steps_adopt_once_an_earlier_steps_question_commit_is_not_adopted_again(self):
        """s1.steps.adopt-once (plan 203): the next step with no change is refused as before: the question commit
        counted for the step it was adopted by; a question commit holding no plan file is never adopted."""
        self.approve(STEPS)
        self.ask_with("a.py", "X = 2\n")
        self.verify()
        step_done(self.port, "s1", "Set A")
        self.refused("step-nothing-to-commit", "Set B")
        self.ask_with("other.py", "Y = 2\n")  # a question commit of no file of the plan
        self.verify()
        self.refused("step-nothing-to-commit", "Set B")

    def test_a_skip_gives_the_step_up_and_a_write_in_deliver_goes_back_for_a_fix(self):
        self.approve(STEPS)
        self.write("a.py", "X = 2\n")
        with self.assertRaises(StepError):
            step_skip(self.port, "s1", "not needed")  # plan files are changed
        git(self.repo, "checkout", "--", "a.py")
        self.assertIn("step 2 is open", step_skip(self.port, "s1", "not needed"))
        self.assertEqual([r["op"] for r in self.port.rows("SELECT op FROM pl_behaviors ORDER BY rowid")], ["add", "skip"])
        self.assertIn("the ticket is in Deliver", step_skip(self.port, "s1", "nor this"))
        self.assertEqual(self.port.ticket("s1")["phase"], "deliver")
        self.port.back("s1")
        self.assertEqual((self.port.ticket("s1")["phase"], self.port.ticket("s1")["backs"]), ("execute", 1))

    def test_the_hook_sends_a_write_in_deliver_back_to_execute(self):
        from harness.assemble.engine.runner import Act
        from harness.gear.translate.place import Places
        from harness.utils.contracts import Event, Verdict
        self.approve(LIGHT)
        step_skip(self.port, "s1", "done elsewhere")
        self.assertEqual(self.port.ticket("s1")["phase"], "deliver")
        other = Event("PostToolUse", "Write", {"file_path": str(self.repo / "other.py")}, "s1", str(self.repo))
        Act(self.port).run(other, {**Places().translate(other), "plan": self.port.approved("s1")}, Verdict("allow"))
        self.assertEqual(self.port.ticket("s1")["phase"], "deliver")  # a write outside the plan keeps deliver
        write = Event("PostToolUse", "Write", {"file_path": str(self.repo / "a.py")}, "s1", str(self.repo))
        Act(self.port).run(write, {**Places().translate(write), "plan": self.port.approved("s1")}, Verdict("allow"))
        self.assertEqual(self.port.ticket("s1")["phase"], "execute")

    def git_judge(self):
        from harness.assemble.engine.build import items_of
        from harness.assemble.engine.wire_mcp import ports_of
        return ports_of(items_of(self.claude_dir), self.claude_dir)["git_judge"]

    def test_s1_step_pushed_each_step_goes_to_origin_and_a_failed_push_is_said(self):
        """s1.step.pushed (plan 226): after its commit step_done pushes the plan's branch to origin and keeps the push;
        a push that fails is said, and the step stays done."""
        origin = tree(self, {})
        git(origin, "init", "-q", "--bare")
        git(self.repo, "remote", "add", "origin", str(origin))
        self.approve(STEPS)
        self.write("a.py", "X = 2\n")
        self.verify()
        said = step_done(self.port, "s1", "Set A", git_judge=self.git_judge())
        sha = git(self.repo, "rev-parse", "HEAD").strip()
        self.assertIn(f"Pushed work ({sha[:12]}) to origin.", said)
        self.assertEqual(git(origin, "rev-parse", "work").strip(), sha)
        self.assertEqual([dict(r) for r in self.port.rows("SELECT kind, local_ref, sha FROM pl_git_audit")],
                         [{"kind": "push", "local_ref": "work", "sha": sha}])
        git(self.repo, "remote", "set-url", "origin", str(origin) + "-gone")
        self.write("lib/b.py", "B = 2\n")
        self.verify()
        said = step_done(self.port, "s1", "Set B", git_judge=self.git_judge())
        self.assertIn("Not pushed to origin (exit", said)
        self.assertIn("Deliver", said)  # the step is done all the same
        self.assertEqual(self.port.ticket("s1")["phase"], "deliver")

    def test_s1_step_not_pushed_with_no_origin_no_judge_on_main_or_for_a_child(self):
        """s1.step.not-pushed (plan 226): no push with no origin remote, with no judge, on a protected branch, or for
        a child's (a lane's) or a parent's plan, whose own flow pushes."""
        from harness.utils.plan import stepush, tickets
        self.approve(LIGHT)
        ticket, plan = tickets.in_force(self.port, "s1")
        repo = str(self.repo)
        self.assertEqual(stepush.branch_of(self.port, ticket, plan, repo), "")  # no origin
        git(self.repo, "remote", "add", "origin", repo)
        self.assertEqual(stepush.branch_of(self.port, ticket, plan, repo), "work")
        self.assertEqual(stepush.push(self.port, "s1", ticket, plan, repo, None), "")  # no judge
        self.assertEqual(stepush.branch_of(self.port, {**ticket, "child": {"lane": {}}}, plan, repo), "")
        self.assertEqual(stepush.branch_of(self.port, ticket, {**plan, "children": [{"name": "c"}]}, repo), "")
        git(self.repo, "checkout", "-q", "-b", "main")
        self.assertEqual(stepush.branch_of(self.port, ticket, plan, repo), "")  # protected


class ControlStartTest(StepsTest):
    """p109.controlbase: the parent's empty start commit on its control branch counts as the plan's base."""
    BRANCH = "plan/p1"

    def control(self, branch=None, empty=True):
        """Approve the plan, then make the control branch with its start commit (empty, or with a file)."""
        self.approve(STEPS)
        git(self.repo, "checkout", "-q", "-b", self.BRANCH)
        if empty:
            git(self.repo, "commit", "-q", "--allow-empty", "-m", "p1: start of the control pull request")
        else:
            self.write("other.py", "Y = 2\n")
            git(self.repo, "commit", "-q", "-am", "someone changed a file")
        from harness.utils.orchestra.draft import CONTROL
        from harness.utils.plan import tickets

        def keep(con, rec):
            tickets.save(con, {**tickets.latest(con, "s1"), CONTROL: {"branch": branch or self.BRANCH}})
        self.port.write(keep)

    def first_step(self):
        self.write("a.py", "X = 2\n")
        self.verify()

    def test_ac1_a_bare_step_done_commits_on_the_control_branch_at_its_start_commit(self):
        self.control()  # p109.controlbase.ac1
        self.first_step()
        self.assertIn("Committed", step_done(self.port, "s1", "Set A"))
        self.assertEqual(len(self.port.ticket("s1")["commits"]), 1)

    def test_ac2_the_start_commit_counts_only_on_the_ticket_control_branch(self):
        self.control(branch="plan/other")  # p109.controlbase.ac2: this branch is not the ticket's control branch
        self.first_step()
        self.refused("the repository moved", "Set A")

    def test_ac3_a_commit_that_changes_a_file_is_still_a_move(self):
        self.control(empty=False)  # p109.controlbase.ac3
        self.first_step()
        self.refused("the repository moved", "Set A")

    def test_ac4_after_the_first_step_the_next_works_as_before(self):
        self.control()  # p109.controlbase.ac4
        self.first_step()
        step_done(self.port, "s1", "Set A")
        self.write("lib/b.py", "B = 2\n")
        self.verify()
        self.assertIn("Committed", step_done(self.port, "s1", "Set B"))
        self.assertEqual(len(self.port.ticket("s1")["commits"]), 2)


class NewRepoTest(unittest.TestCase):
    """s1.first-commit and s1.not-new: the root commit of a new repository (no commit here, none on its remote) is
    made on main; a remote that holds a branch keeps main protected."""
    README = {"title": "Add the readme", "what": ["the first commit"], "files": ["README.md"], "tests": []}

    def setUp(self):
        from harness.tests.e2e import tree
        self.claude_dir = copy_tree(self)
        self.port = LedgerPort(self.claude_dir)
        self.origin, self.repo = tree(self, {}), tree(self, {})
        git(self.origin, "init", "-q", "--bare", "-b", "main")
        for args in (("init", "-q", "-b", "main"), ("config", "user.name", "t"), ("config", "user.email", "t@t"),
                     ("remote", "add", "origin", str(self.origin))):
            git(self.repo, *args)

    def take(self):
        from harness.utils.plan import desk
        normal = {**desk.normalize(desk.clean(self.README)), "root": str(self.repo)}
        plan_id, _, q = self.port.present(normal, sid="s1")
        approvals(self.port, "s1", {q: YES})
        (self.repo / "README.md").write_text("# New\n", encoding="utf-8")
        verify(self.port, ["{python}", "-c", "pass"], plan_id)

    def test_the_first_commit_of_a_new_repository_is_made_on_main(self):
        self.take()
        self.assertIn("Committed", step_done(self.port, "s1", "Add README"))
        self.assertEqual(git(self.repo, "log", "--format=%s %P").split("\n")[:-1], ["Add README "])  # a root commit
        self.assertEqual(git(self.repo, "symbolic-ref", "--short", "HEAD").strip(), "main")
        self.assertEqual(len(self.port.ticket("s1")["commits"]), 1)

    def test_a_repo_whose_remote_has_a_branch_is_no_new_repository(self):
        from harness.tests.e2e import git_repo
        work = git_repo(self, {"a.py": "X = 1\n"})
        git(work, "push", "-q", str(self.origin), "work:main")
        self.take()
        with self.assertRaises(StepError) as caught:
            step_done(self.port, "s1", "Add README")
        self.assertIn("the repository moved", str(caught.exception))
        self.assertEqual(git(self.repo, "ls-files"), "")


if __name__ == "__main__":
    unittest.main()
