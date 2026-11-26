"""Sessions part 5, the doorbell (utils/orchestra/doorbell.py): when a CI result wakes the parent, the harness reads
each child's draft on GitHub (a fake here): the project's own CI on the head commit (every check run and status,
whatever they are named; none at all is no CI) and the comments (the child's question or handback names its commit);
it records what is new once and names the next step."""
import json
import unittest
from unittest import mock

from harness.assemble.engine.ports import LedgerPort
from harness.mcp.actions.orchestra_parent import Doorbell
from harness.utils.contracts import ActionContext
from harness.utils.git.github import GitHubError
from harness.utils.orchestra import autopilot, doorbell
from harness.utils.orchestra.review import ReviewError
from harness.utils.orchestra.draft import DRAFTS
from harness.utils.orchestra.talk import MARK
from harness.utils.plan import tickets
from harness.tests.e2e import copy_tree
from harness.tests.utils import test_review as review_tests
from harness.utils.orchestra import review

HEAD = "a" * 40
QUESTION = ("**Question of api** (plan 7)\n\nWhich status code for a closed account?\n\n"
            + MARK.format(meta=json.dumps({"child": "api", "kind": "question", "plan": 7, "n": 1, "sha": HEAD},
                                          sort_keys=True)))
HANDBACK = ("**Handback of api** (plan 7)\n\nChanged: app/orders.py\n\n```json\n{\"name\": \"api\"}\n```\n\n"
            + MARK.format(meta=json.dumps({"child": "api", "kind": "handback", "plan": 7, "sha": HEAD}, sort_keys=True)))


def said(body, n=1):
    """A comment of the child on its draft, as GitHub gives it."""
    return {"id": n, "body": body, "html_url": f"https://github.com/o/r/pull/5#c{n}", "user": {"login": "bot"}}


def run(name="lint", status="completed", conclusion="success"):
    """One check run of the project's own CI."""
    return {"name": name, "status": status, "conclusion": conclusion, "html_url": f"https://github.com/o/r/runs/{name}"}


def status(context="secrets", state="success"):
    """One commit status of the project's own CI."""
    return {"context": context, "state": state, "target_url": f"https://ci.example/{context}"}


class FakeGitHub:
    """GitHub REST for one draft, #5 of o/r, in the state a test sets: its head, its check runs, its statuses, whether
    the commit has a workflow file, and its comments; refuse makes the CI unreadable, unreadable makes the workflow
    folder unreadable (not a 404)."""

    def __init__(self, runs=(), statuses=(), comments=(), refuse=False, workflow=False, unreadable=False):
        self.runs, self.statuses, self.comments, self.refuse = list(runs), list(statuses), list(comments), refuse
        self.workflow, self.unreadable = workflow, unreadable

    def __call__(self, method, path, fields=None):
        if path == "repos/o/r/pulls/5":
            return {"head": {"sha": HEAD}}
        if path == f"repos/o/r/commits/{HEAD}/check-runs?filter=latest&per_page=100":
            if self.refuse:
                raise GitHubError("gh api: HTTP 502")
            return {"check_runs": self.runs, "total_count": len(self.runs)}
        if path == f"repos/o/r/commits/{HEAD}/status":
            return {"statuses": self.statuses, "total_count": len(self.statuses)}
        if path == f"repos/o/r/contents/.github/workflows?ref={HEAD}":
            if self.unreadable:
                raise GitHubError("gh api: HTTP 502")
            if self.workflow:
                return [{"name": "ci.yml", "type": "file"}]
            raise GitHubError("gh: Not Found (HTTP 404)")
        if path == "repos/o/r/issues/5/comments?per_page=100":
            return self.comments
        raise AssertionError(path)


GREEN = [run("lint"), run("nets", conclusion="neutral"), run("docs", conclusion="skipped")]
RED = [run("lint"), run("secrets", conclusion="failure")]


class CiStateTest(unittest.TestCase):
    def test_every_check_run_and_status_makes_one_state(self):
        """s1.doorbell.ci-state: red, running, none, green and unknown, whatever the checks are named."""
        for github, want in (
                (FakeGitHub(GREEN, [status()]), ("green", [])),
                (FakeGitHub(RED), ("red", ["secrets (https://github.com/o/r/runs/secrets)"])),
                (FakeGitHub([run("lint", conclusion="timed_out")]), ("red", ["lint (https://github.com/o/r/runs/lint)"])),
                (FakeGitHub(GREEN, [status(state="error")]), ("red", ["secrets (https://ci.example/secrets)"])),
                (FakeGitHub([run("lint", status="in_progress", conclusion=None)]), ("running", [])),
                (FakeGitHub(GREEN, [status(state="pending")]), ("running", [])),
                (FakeGitHub(), ("none", [])),
                (FakeGitHub(statuses=[status()]), ("green", []))):
            with self.subTest(want=want[0], runs=len(github.runs), statuses=len(github.statuses)):
                self.assertEqual(doorbell.ci_state(github, "o/r", HEAD), want)
        state, why = doorbell.ci_state(FakeGitHub(refuse=True), "o/r", HEAD)
        self.assertEqual(state, "unknown")
        self.assertIn("HTTP 502", why[0])

    def test_a_workflow_with_no_run_yet_is_waiting_not_none(self):
        """s1.doorbell.ci-waiting: AC1: no run and no status but a workflow file at the commit is waiting, not none;
        AC2: no run, no status and no workflow file (404 on .github/workflows at that ref) is none, as before; a
        workflow folder GitHub cannot read is unknown, so it is waited for and never read as no CI."""
        self.assertEqual(doorbell.ci_state(FakeGitHub(workflow=True), "o/r", HEAD), ("waiting", []))
        self.assertEqual(doorbell.ci_state(FakeGitHub(), "o/r", HEAD), ("none", []))
        self.assertEqual(doorbell.ci_state(FakeGitHub(GREEN, workflow=True), "o/r", HEAD), ("green", []))
        self.assertEqual(doorbell.ci_state(FakeGitHub(RED, workflow=True), "o/r", HEAD)[0], "red")
        self.assertEqual(doorbell.ci_state(FakeGitHub([run(status="queued", conclusion=None)], workflow=True),
                                           "o/r", HEAD)[0], "running")
        state, why = doorbell.ci_state(FakeGitHub(workflow=True, unreadable=True), "o/r", HEAD)
        self.assertEqual(state, "unknown")
        self.assertIn("HTTP 502", why[0])


class Drafts(unittest.TestCase):
    """A parent with one running child, api, whose draft is #5 of o/r."""

    def setUp(self):
        self.port = LedgerPort(copy_tree(self))
        self.port.write(lambda con, rec: tickets.save(con, {**tickets.blank("s1"), DRAFTS: {
            "api": {"repo": "o/r", "number": 5, "url": "https://github.com/o/r/pull/5", "watched": 1}},
            "crew": {"api": {"sid": "session_child0001", "state": "running"}}}))

    def ring(self, github):
        return doorbell.ring(self.port, "s1", github)


class DoorbellTest(Drafts):

    def test_ac1_no_ci_and_no_handback_says_wait_with_no_check_in(self):
        """AC1: with no CI and no handback yet, the doorbell says wait and gives no check-in call; no_ci still reads
        the last state of the child."""
        self.assertFalse(doorbell.no_ci(self.port, "s1", "api"))  # nothing read yet
        text = self.ring(FakeGitHub())
        self.assertIn("api (draft #5): no CI on", text)
        self.assertIn(", no handback yet: wait.", text)
        self.assertNotIn("send_later", text)
        self.assertTrue(doorbell.no_ci(self.port, "s1", "api"))
        self.assertNotIn("send_later", self.ring(FakeGitHub(GREEN)))
        self.assertFalse(doorbell.no_ci(self.port, "s1", "api"))  # the newest state counts

    def test_each_state_names_its_next_step(self):
        """s1.doorbell.ci-state: wait, reject naming the failed checks, answer, or check then accept; no CI skips the
        CI phase."""
        receipt, question = [said(HANDBACK)], [said(QUESTION)]
        older = [said(HANDBACK.replace(HEAD, "b" * 40))]  # a handback of an older commit is not for the head
        short = HEAD[:12]
        for github, words in (
                (FakeGitHub([run(status="queued", conclusion=None)]), f"CI runs on {short}: wait."),
                (FakeGitHub(RED, comments=receipt),
                 f"CI is RED on {short}: secrets (https://github.com/o/r/runs/secrets). Send it back: "
                 "run('orchestra', 'reject', {name: 'api', why: '<these failures>'})."),
                (FakeGitHub(RED), f"CI is red on {short} while it works (no handback yet): wait."),
                (FakeGitHub(GREEN, comments=question), "it asked a question (its comment below)"),
                (FakeGitHub(GREEN, comments=receipt),
                 f"it handed back and CI is green on {short}: run('orchestra', 'check', {{name: 'api'}}), then accept."),
                (FakeGitHub(comments=receipt),
                 f"it handed back and no CI on {short}: run('orchestra', 'check', {{name: 'api'}}), then accept."),
                (FakeGitHub(GREEN, comments=older), f"CI is green on {short}, no handback yet: wait."),
                (FakeGitHub(refuse=True, comments=receipt), f"the CI of {short} cannot be read"),
                (FakeGitHub(workflow=True, comments=receipt), f"CI has not started on {short}: wait.")):
            with self.subTest(words=words[:30]):
                self.assertIn(f"api (draft #5): {words}", self.ring(github))

    def test_ac2_a_handback_waiting_on_ci_that_runs_or_has_not_started_gets_the_check_in(self):
        """AC2: while a handback waits on CI that runs or has not started, the doorbell still gives the 3-minute
        check-in; a wait with no handback on a running CI gives none."""
        check = "mcp__claude-code-remote__send_later with delay_minutes 3 and message \"Orchestra: run `" + autopilot.SHELL_CALL
        for github in (FakeGitHub([run(status="queued", conclusion=None)], comments=[said(HANDBACK)]),
                       FakeGitHub(workflow=True, comments=[said(HANDBACK)])):
            self.assertIn(check, self.ring(github))
        self.assertNotIn("send_later", self.ring(FakeGitHub([run(status="queued", conclusion=None)])))

    def test_ac3_the_check_in_says_ci_wakes_the_child_and_no_answer_says_no_ci_wakes_you(self):
        """AC3: the check-in's words say CI results wake the child, not the parent, and no answer of the doorbell
        says 'No CI wakes you here'."""
        queued = [run(status="queued", conclusion=None)]
        texts = [self.ring(FakeGitHub(queued, comments=[said(HANDBACK)])), self.ring(FakeGitHub(workflow=True)),
                 self.ring(FakeGitHub()), self.ring(FakeGitHub(GREEN)), self.ring(FakeGitHub(RED))]
        for text in texts:
            self.assertNotIn("No CI wakes you here", text)
        self.assertIn("CI results wake the child, not you: look again soon: mcp__claude-code-remote__send_later", texts[0])
        self.assertIn("(CI results wake the child, not you).", texts[0])

    def test_a_handback_on_a_waiting_commit_is_never_checked_or_accepted(self):
        """s3.doorbell.ci-waiting: AC3: a handback whose CI is waiting gets 'CI has not started on <sha12>: wait', with
        no check and no accept, and the autopilot takes no step on it."""
        text = self.ring(FakeGitHub(workflow=True, comments=[said(HANDBACK)]))
        self.assertIn(f"api (draft #5): CI has not started on {HEAD[:12]}: wait.", text)
        self.assertNotIn("'check'", text)
        self.assertNotIn("accept", text)
        self.assertEqual(autopilot.steps(text), [])

    def test_a_question_is_answered_whatever_ci_does(self):
        """s2.doorbell.question-first: a question of the head commit names answer while CI runs, is red, is green or
        is none (live run 10: it waited for CI on its empty commit); a handback still waits while CI runs."""
        question = [said(QUESTION)]
        answer = ("api (draft #5): it asked a question (its comment below): "
                  "run('orchestra', 'answer', {name: 'api', text}).")
        for runs in ([run(status="queued", conclusion=None)], RED, GREEN, []):
            with self.subTest(runs=runs[:1]):
                self.assertIn(answer, self.ring(FakeGitHub(runs, comments=question)))
        self.assertIn(f"CI runs on {HEAD[:12]}: wait.",
                      self.ring(FakeGitHub([run(status="queued", conclusion=None)], comments=[said(HANDBACK)])))

    def test_results_and_comments_are_recorded_once_with_sender_and_receiver(self):
        """s2.doorbell.read: each CI result and each comment is one ledger row; a second ring adds none."""
        comments = [{"id": 11, "body": QUESTION, "html_url": "https://github.com/o/r/pull/5#c11",
                     "user": {"login": "bot"}},
                    {"id": 12, "body": "Looks fine to me", "html_url": "https://github.com/o/r/pull/5#c12",
                     "user": {"login": "someone"}}]
        github = FakeGitHub(GREEN, comments=comments)
        text = self.ring(github)
        self.assertIn("  New comment: from api: **Question of api** (plan 7) Which status code for a closed account?", text)
        self.assertIn("  New comment: from @someone: Looks fine to me", text)
        self.assertNotIn("New comment", self.ring(github))  # nothing new the second time
        results = self.port.rows("SELECT target, key, text FROM pl_notes WHERE kind = 'ci.result'")
        self.assertEqual([(r["target"], r["key"]) for r in results], [("o/r#5", f"{HEAD}:green")])
        said = {json.loads(r["text"])["from"]: json.loads(r["text"]) for r in
                self.port.rows("SELECT text FROM pl_notes WHERE kind = 'child.comment'")}
        self.assertEqual((said["api"]["fromSession"], said["api"]["to"]), ("session_child0001", "s1"))
        self.assertEqual((said["@someone"]["fromSession"], said["@someone"]["to"]), (None, "s1"))
        self.ring(FakeGitHub([run(status="in_progress", conclusion=None)]))  # a new state of the same commit is a new row
        self.assertEqual(len(self.port.rows("SELECT 1 AS x FROM pl_notes WHERE kind = 'ci.result'")), 2)

    def test_a_comment_of_the_orchestrator_is_never_the_childs(self):
        """s1.talk.from-parent: the parent's own answer is recorded from the orchestrator to the child."""
        answer = ("**Answer of the orchestrator** (plan 7)\n\nUse 409.\n\n" + MARK.format(meta=json.dumps(
            {"child": "api", "from": "orchestrator", "kind": "answer", "plan": 7}, sort_keys=True)))
        text = self.ring(FakeGitHub(GREEN, comments=[
            {"id": 21, "body": answer, "html_url": "https://github.com/o/r/pull/5#c21", "user": {"login": "bot"}}]))
        self.assertIn("  New comment: from orchestrator: **Answer of the orchestrator** (plan 7) Use 409.", text)
        kept = json.loads(self.port.rows("SELECT text FROM pl_notes WHERE kind = 'child.comment'")[0]["text"])
        self.assertEqual((kept["from"], kept["fromSession"], kept["to"]), ("orchestrator", "s1", "session_child0001"))

    def test_a_github_wake_up_of_a_parent_with_drafts_names_the_doorbell(self):
        """s3.doorbell.rung: the hook adds the line at a GitHub event; another prompt, or a session with no draft,
        gets none."""
        from harness.assemble.engine.runner import Act
        from harness.utils.contracts import Event, Verdict

        def prompt(text, sid="s1"):
            return Act(self.port).run(Event("UserPromptSubmit", "", {"prompt": text}, sid, "/w"), {}, Verdict("allow"))
        wake = ('<wake reason="external-event"><event source="github" kind="check_run" pr="5">harness-ci completed: '
                'failure</event></wake>')
        line = f"A GitHub event woke you: run the doorbell from the shell: `{autopilot.SHELL_CALL}`."
        self.assertTrue(any(n.startswith(line) for n in prompt(wake)))
        self.assertFalse(any(n.startswith(line) for n in prompt("go on with the plan")))
        self.assertFalse(any(n.startswith(line) for n in prompt(wake, sid="s9")))  # no draft in that session

    def test_a_github_notification_read_names_the_doorbell(self):
        """s4.doorbell.rung-notifications: in the cloud the CI result is a notification; its answer gets the line,
        as text or nested in an object."""
        from harness.assemble.engine.runner import Act
        from harness.utils.contracts import Event, Verdict
        line = f"A GitHub event woke you: run the doorbell from the shell: `{autopilot.SHELL_CALL}`."
        wake = ('<wake reason="external-event"><event source="github" kind="check_run.completed" pr="5">harness-ci '
                'completed: success</event></wake>\n0 remaining')
        for answer in (wake, {"notifications": [{"body": wake}], "remaining": 0}):
            notes = Act(self.port).run(Event("PostToolUse", doorbell.NOTIFICATIONS, {}, "s1", "/w", answer), {},
                                       Verdict("allow"))
            self.assertTrue(any(n.startswith(line) for n in notes))

    def test_another_tool_or_a_notification_without_github_gets_no_line(self):
        """s4.doorbell.rung-quiet: the line shows only when a GitHub event was read."""
        from harness.utils.contracts import Event
        wake = '<event source="github" kind="check_run.completed">harness-ci completed</event>'
        self.assertEqual(doorbell.rung(self.port, Event("PostToolUse", "Bash", {}, "s1", "/w", wake)), [])
        self.assertEqual(doorbell.rung(self.port, Event("PostToolUse", doorbell.NOTIFICATIONS, {}, "s1", "/w",
                                                        "A scheduled check-in: look at the plan. 0 remaining")), [])
        self.assertEqual(doorbell.rung(self.port, Event("PostToolUse", doorbell.NOTIFICATIONS, {}, "s9", "/w",
                                                        wake)), [])  # no draft in that session
        self.assertEqual(doorbell.rung(self.port, Event("PreToolUse", doorbell.NOTIFICATIONS, {}, "s1", "/w")), [])
        self.assertEqual(doorbell.words({"a": ["x", {"b": "y"}], "n": 3}), ["x", "y"])

    def test_no_draft_and_an_ended_child(self):
        self.port.write(lambda con, rec: tickets.save(con, {**tickets.latest(con, "s1"),
                                                             "crew": {"api": {"sid": "x", "state": "accepted"}}}))
        self.assertEqual(self.ring(FakeGitHub()), "api: accepted; nothing to do.")
        self.assertIn("No child has a draft pull request", doorbell.ring(self.port, "s9", FakeGitHub()))


GREEN_CHECK = ("Check of api: Green: accept it with run('orchestra', 'accept', {name}): it merges the pull request.\n"
               "The locked acceptance tests are unchanged; they run alone in the . folder: green.")
RED_CHECK = ("Check of api: Not green: send it back with run('orchestra', 'reject', {name, why}).\n"
             "The locked acceptance tests are unchanged; they run alone in the . folder: green.\n"
             "uncommitted at handback: __pycache__/")
PARENT = "harness.mcp.actions.orchestra_parent."


class AutopilotTest(Drafts):
    """s5.autopilot: after the doorbell read the drafts, the harness takes the mechanical steps itself."""

    def doorbell(self, github, args=None):
        ctx = ActionContext({"plans": self.port, "session": lambda: "s1", "github": github, "units": dict,
                             "verify_command": lambda: ["{python}", "{test}"],
                             "limits": lambda: {"children": 3, "rounds": 3}})
        return Doorbell().run(ctx, {"shell": True} if args is None else args)  # the shell door unless args says else

    def test_the_steps_come_from_the_doorbells_own_lines(self):
        """s5.autopilot.steps: a handback with CI green or none is checked; a handback with red CI is sent back with
        the failed checks; a question, running CI or no handback is left as the doorbell says."""
        receipt = [said(HANDBACK)]
        for github, want in ((FakeGitHub(comments=receipt), [("api", autopilot.CHECK)]),
                             (FakeGitHub(GREEN, comments=receipt), [("api", autopilot.CHECK)]),
                             (FakeGitHub(RED, comments=receipt), [("api", autopilot.CI_RED)]),
                             (FakeGitHub(GREEN, comments=[said(QUESTION)]), []),
                             (FakeGitHub([run(status="queued", conclusion=None)], comments=receipt), []),
                             (FakeGitHub(workflow=True, comments=receipt), []),  # waiting: no check, no send-back
                             (FakeGitHub(GREEN), [])):
            with self.subTest(want=want):
                self.assertEqual(autopilot.steps(self.ring(github)), want)
        rung = self.ring(FakeGitHub(RED, comments=receipt))
        self.assertEqual(autopilot.failed_of(rung, "api"), "secrets (https://github.com/o/r/runs/secrets)")
        self.assertIn("secrets (https://github.com/o/r/runs/secrets)", autopilot.why_red(autopilot.failed_of(rung, "api")))

    def test_green_and_the_reason_of_a_send_back(self):
        """s5.autopilot.why: green is the check's first line; a send-back names the check's own lines, cut short."""
        self.assertTrue(autopilot.green(GREEN_CHECK, "api"))
        self.assertFalse(autopilot.green(RED_CHECK, "api"))
        self.assertFalse(autopilot.green(GREEN_CHECK, "web"))
        why = autopilot.why_of(RED_CHECK)
        self.assertTrue(why.startswith("The parent's check of your handback is not green: The locked acceptance"))
        self.assertIn("uncommitted at handback: __pycache__/", why)
        self.assertLessEqual(len(autopilot.why_of(RED_CHECK + "\n" + "x" * 2000)), autopilot.MOST)

    def test_a_green_check_is_accepted_and_a_red_one_is_sent_back(self):
        """s5.autopilot.drive: the doorbell alone takes a handed-back child to merged (the stop order follows) or
        sends it back with the reason (the fix order follows); a question is never driven."""
        receipt = FakeGitHub(comments=[said(HANDBACK)])
        with mock.patch(PARENT + "review.check", return_value=GREEN_CHECK) as check, \
                mock.patch(PARENT + "land.accept", return_value="api accepted and merged: send the stop order.") as accept:
            text = self.doorbell(receipt)
        check.assert_called_once()
        accept.assert_called_once()
        self.assertIn("Autopilot: Check of api: Green", text)
        self.assertIn("api accepted and merged: send the stop order.", text)
        with mock.patch(PARENT + "review.check", return_value=RED_CHECK), \
                mock.patch(PARENT + "review.reject", return_value="api sent back (round 1 of 3).") as reject, \
                mock.patch(PARENT + "with_order", side_effect=lambda done, *a: done + " ORDER") as order:
            text = self.doorbell(receipt)
        self.assertIn("uncommitted at handback: __pycache__/", reject.call_args[0][3])
        self.assertEqual(order.call_args[0][3:], ("fix", reject.call_args[0][3]))
        self.assertIn("api sent back (round 1 of 3). ORDER", text)
        with mock.patch(PARENT + "review.check") as check, mock.patch(PARENT + "review.reject") as reject:
            self.doorbell(FakeGitHub(GREEN, comments=[said(QUESTION)]))
        check.assert_not_called()
        reject.assert_not_called()

    def test_red_ci_is_sent_back_and_a_refusal_is_said_not_raised(self):
        """s5.autopilot.refused: red CI on a handback is sent back naming the failed checks; a check that cannot go
        yet names a short check-in; a send-back the rounds refuse goes to the user."""
        with mock.patch(PARENT + "review.reject", return_value="api sent back (round 1 of 3).") as reject, \
                mock.patch(PARENT + "with_order", side_effect=lambda done, *a: done):
            text = self.doorbell(FakeGitHub(RED, comments=[said(HANDBACK)]))
        self.assertIn("secrets (https://github.com/o/r/runs/secrets)", reject.call_args[0][3])
        self.assertIn("Autopilot: api sent back for red CI.", text)
        receipt = FakeGitHub(comments=[said(HANDBACK)])
        with mock.patch(PARENT + "review.check", side_effect=ReviewError("#5 was a draft and shows no CI yet")):
            text = self.doorbell(receipt)
        self.assertIn("Autopilot: api not checked yet: #5 was a draft and shows no CI yet", text)
        self.assertIn("mcp__claude-code-remote__send_later", text)
        with mock.patch(PARENT + "review.check", return_value=RED_CHECK), \
                mock.patch(PARENT + "review.reject", side_effect=ReviewError("api was sent back 3 times: the user "
                                                                             "decides now")):
            text = self.doorbell(receipt)
        self.assertIn("It stopped there for api: api was sent back 3 times: the user decides now Tell the user.", text)


class WorkflowGitHub(review_tests.FakeGitHub):
    """The review tests' fake, with a workflow file at the head (its folder is there, and no run is yet)."""

    def __call__(self, method, path, fields=None):
        if method == "GET" and "/contents/.github/workflows" in path:
            return [{"name": "ci.yml", "type": "file"}]
        return super().__call__(method, path, fields)


class WaitingCiTest(review_tests.LockedScenario):
    def setUp(self):
        super().setUp()
        self.gh = WorkflowGitHub(self.repo, comments=self.said)

    def test_a_workflow_with_no_run_yet_waits_and_a_draft_is_made_ready_once(self):
        """s4.check.ci-waiting: AC4: on a waiting commit a draft is made ready once and the check waits; a ready pull
        request waits too; the child's tests never run while CI has not started."""
        self.hand_back()
        self.gh.draft = True
        ready_calls = lambda: [c for c in self.gh.calls if c[1] == "graphql" or "ready_for_review" in c[1]]
        with mock.patch("harness.utils.orchestra.review.rerun") as rerun:
            with self.assertRaisesRegex(review.ReviewError, "it is ready now"):
                self.check()
            self.assertFalse(self.gh.draft)
            self.assertEqual(len(ready_calls()), 1)
            with self.assertRaisesRegex(review.ReviewError, "CI has not started on"):
                self.check()
            with self.assertRaisesRegex(review.ReviewError, "CI has not started on"):
                self.check()
            self.assertEqual(len(ready_calls()), 1)  # made ready once, not again
            rerun.assert_not_called()  # the child's locked tests never ran


if __name__ == "__main__":
    unittest.main()
