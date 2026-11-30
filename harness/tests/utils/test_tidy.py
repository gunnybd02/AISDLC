"""s3.tidy.child (plan 179): a child's issue and draft end with it (utils/orchestra/tidy.py). accept closes the issue as
completed; the plan's close closes a forgotten child's issue and draft as not planned, and with nothing delivered the
control pull request; a released child's stay; GitHub's refusal is one line, never an error."""
import unittest

from harness.mcp.actions.orchestra_parent import Forget
from harness.utils.contracts import ActionContext
from harness.utils.git.github import GitHubError
from harness.utils.orchestra import crew, issues, land, orders, review, synced, tidy
from harness.utils.orchestra.draft import CONTROL, DRAFTS
from harness.utils.plan import tickets
from harness.tests.utils.test_land import REVIEWS, OrderGitHub
from harness.tests.utils.test_review import UNITS, Scenario


class Recording:
    """The review tests' GitHub, with each PATCH that closes an issue or a pull request kept apart (refuse: paths
    GitHub refuses)."""

    def __init__(self, inner=None, refuse=()):
        self.inner, self.closed, self.refuse = inner, [], set(refuse)

    def __call__(self, method, path, fields=None):
        if method == "PATCH" and ("/issues/" in path or "/pulls/" in path):
            if path in self.refuse:
                raise GitHubError("gh: Forbidden (HTTP 403)")
            self.closed.append((path, dict(fields or {})))
            return {}
        return self.inner(method, path, fields)


class TidyTest(Scenario):
    def keep(self, **keys):
        """Put keys on the parent's ticket, as tickets and spawn keep them."""
        self.port.write(lambda con, rec: tickets.save(con, {**tickets.latest(con, "s1"), **keys}))

    def test_accept_closes_the_childs_issue_as_completed(self):
        self.keep(**{tidy.ISSUES: {"children": {"hello": {"repo": "o/r", "number": 41}}}})
        self.hand_back()
        self.check()
        github = Recording(self.gh)
        said = land.accept(self.port, "s1", "hello", UNITS, github)
        self.assertIn(("repos/o/r/issues/41", {"state": "closed", "state_reason": "completed"}), github.closed)
        self.assertIn("Its issue #41 is closed (completed).", said)
        self.assertNotIn("repos/o/r/pulls/5", [p for p, _ in github.closed])  # the merge closes the draft itself

    def test_the_close_ends_a_forgotten_childs_issue_and_draft_and_forget_closes_nothing(self):
        self.keep(**{tidy.ISSUES: {"children": {"hello": {"repo": "o/r", "number": 41}}},
                     DRAFTS: {"hello": {"repo": "o/r", "number": 5}}, CONTROL: {"repo": "o/r", "number": 8}})
        github = Recording()
        review.forget(self.port, "s1", "hello", "it will not come back")
        self.assertEqual(github.closed, [])  # forget closes nothing: the child may be spawned again on them
        self.keep(phase="deliver")  # the parent's own step is done: the plan is delivered, not empty
        text = land.close(self.port, "s1", github=github)
        self.assertIn("hello (forgotten): Its issue #41 is closed (not planned). Its draft #5 is closed.", text)
        self.assertEqual(github.closed, [("repos/o/r/issues/41", {"state": "closed", "state_reason": "not_planned"}),
                                         ("repos/o/r/pulls/5", {"state": "closed"})])  # the control stays: delivered

    def test_an_empty_close_ends_the_control_a_released_child_keeps_its_own_and_a_refusal_is_one_line(self):
        github = Recording(refuse={"repos/o/r/issues/7"})
        ticket = {"crew": {"kid": {"state": crew.RELEASED}, "gone": {"state": crew.FORGOTTEN}},
                  tidy.ISSUES: {"children": {"kid": {"repo": "o/r", "number": 6}, "gone": {"repo": "o/r", "number": 7}}},
                  CONTROL: {"repo": "o/r", "number": 8}}
        lines = tidy.closed(ticket, github, nothing=True)
        self.assertIn("gone (forgotten): Its issue #7 stays open: GitHub refused (gh: Forbidden (HTTP 403)).", lines)
        self.assertIn("The plan's control pull request #8 is closed.", lines)
        self.assertEqual(github.closed, [("repos/o/r/pulls/8", {"state": "closed"})])  # the released kid's #6 stays
        self.assertEqual(tidy.closed(ticket, Recording(), nothing=False)[-1:],
                         ["gone (forgotten): Its issue #7 is closed (not planned)."])  # delivered: the control stays
        self.assertEqual(tidy.closed(ticket, None, nothing=True), [])  # no github: nothing is closed
        self.assertEqual(tidy.accepted(ticket, "none", Recording()), "")  # no issue kept: nothing to close
        self.assertEqual((tidy.ISSUES, tidy.FORGOTTEN), (issues.ISSUES, crew.FORGOTTEN))  # one meaning each


class ForgetStopTest(Scenario):
    """s1.forget.stop (plan 185): forget tells the child to stop, as accept does (plan 183: a forgotten child got no
    stop order and idled until it was archived). Its signed stop order is posted as a review on its draft and counted
    as sent, so the close waits for its stop copy; a refused post gives the send_message call; nothing is closed."""

    def setUp(self):
        super().setUp()
        self.drafted()  # the child's draft is kept in the ticket, as spawn keeps it
        orders.key_for(self.port, "s1", "hello")  # the child's order key, as spawn makes it

    def forget(self, github):
        """orchestra.forget, as the MCP server runs it with its ports."""
        ctx = ActionContext({"plans": self.port, "session": lambda: "s1", "github": github})
        return Forget().run(ctx, {"name": "hello", "why": "it will not come back"})

    def test_forget_posts_the_stop_order_on_the_draft_and_closes_nothing(self):
        github = OrderGitHub(self.repo, comments=self.said)
        said = self.forget(github)
        posts = [c for c in github.calls if c[0] == "POST" and c[1].endswith(REVIEWS)]
        self.assertEqual([(p[1], p[2]["event"]) for p in posts], [("repos/o/r/pulls/5/reviews", "COMMENT")])
        self.assertEqual([(o["name"], o["kind"], o["round"]) for o in orders.parse(posts[0][2]["body"])],
                         [("hello", "stop", 1)])
        self.assertIn("hello forgotten", said)
        self.assertIn("The signed order to hello (stop, round 1) is posted as a review on its draft", said)
        self.assertNotIn("send_message", said)
        self.assertEqual(self.port.ticket("s1")["crew"]["hello"]["state"], crew.FORGOTTEN)
        self.assertTrue(orders.stop_sent(self.port, "s1", "hello"))  # counted as sent at once
        self.assertGreater(synced.stopped_at(self.port, "s1", "hello"), 0)  # the close waits for its stop copy
        self.assertEqual([c for c in github.calls if c[0] == "PATCH"], [])  # forget closes nothing

    def test_a_refused_post_gives_the_send_message_call_and_counts_nothing(self):
        said = self.forget(OrderGitHub(self.repo, reviews_fail=True, comments=self.said))
        self.assertIn("Send hello its signed order (stop, round 1) now", said)
        self.assertIn("send_message", said)
        self.assertFalse(orders.stop_sent(self.port, "s1", "hello"))  # it counts when the hook sees it sent
        self.assertEqual(self.port.ticket("s1")["crew"]["hello"]["state"], crew.FORGOTTEN)


if __name__ == "__main__":
    unittest.main()
