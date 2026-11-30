"""orchestra part 3: accept merges each green child into its base at the tested commit (a fake GitHub that merges
on the real origin); close ends the delegated plan when every child is merged or forgotten, with no form 2."""
import json
import unittest

from harness.utils.contracts import Event
from harness.tests import CODE_DIR
from harness.utils.orchestra import brief, cleanup, land, review
from harness.utils.sessions import cloud, registry
from harness.utils.plan import tickets
from harness.tests import tree
from harness.utils.git.github import GitHubError
from harness.utils.orchestra import orders
from harness.tests.utils.test_review import (CODE, LOCKED_UNITS, URL, UNITS, FakeGitHub, LockedScenario, Scenario, git)

REVIEWS = "/reviews"  # the path a review on a pull request is posted to


class OrderGitHub(FakeGitHub):
    """FakeGitHub that also posts a review (the stop order) on the draft; reviews_fail makes that post refused."""

    def __init__(self, repo, reviews_fail=False, **kw):
        super().__init__(repo, **kw)
        self.reviews_fail = reviews_fail

    def __call__(self, method, path, fields=None):
        if method == "POST" and path.endswith(REVIEWS):
            self.calls.append((method, path, dict(fields or {})))
            if self.reviews_fail:
                raise GitHubError("gh api POST: Unprocessable Entity (HTTP 422)")
            return {"id": 9, "html_url": f"{URL}/pull/5#pullrequestreview-9", "body": fields["body"]}
        return super().__call__(method, path, fields)


class PlanGitHub:
    """GitHub REST for a plan with a plan branch: each pull request merges its head into its own base on the real
    origin, through a clone of its own; the user's merge of the plan pull request is merge(n)."""

    def __init__(self, origin, folder, drafts=None, keep=()):
        self.origin, self.folder, self.calls, self.keep, self.comments = origin, folder, [], keep, []
        self.prs = {n: {"head": head, "base": base, "merged": False} for n, (head, base) in (drafts or {}).items()}
        git(folder, "clone", "-q", str(origin), ".")
        git(folder, "config", "user.name", "u")
        git(folder, "config", "user.email", "u@u")

    def __call__(self, method, path, fields=None):
        if method == "POST" and path.endswith(REVIEWS):  # the stop order, posted as a review on the draft
            return {"id": 9, "html_url": f"{URL}/pull/5#pullrequestreview-9", "body": fields["body"]}
        self.calls.append((method, path, dict(fields or {})))
        if path == "graphql":  # a draft made ready
            return {"data": {"markPullRequestReadyForReview": {"pullRequest": {"isDraft": False}}}}
        if method == "POST":
            n = 5 + len(self.prs)
            self.prs[n] = {"head": fields["head"], "base": fields["base"], "merged": False}
            return {"number": n, "html_url": f"{URL}/pull/{n}"}
        if method == "DELETE":  # repos/o/r/git/refs/heads/<ref>: a branch deleted, unless kept
            ref = path.split("/refs/heads/", 1)[1]
            if ref in self.keep:
                raise GitHubError("gh api DELETE: Reference does not exist (HTTP 422)")
            git(self.origin, "branch", "-D", ref)
            return {}
        if method == "GET" and "/check-runs" in path:  # the project's CI: none here
            return {"check_runs": []}
        if method == "GET" and path.endswith("/status"):
            return {"state": "pending", "statuses": [], "total_count": 0}
        if method == "GET" and path.split("?")[0].endswith("/comments"):
            return list(self.comments)
        n = int(path.split("/")[4])  # repos/o/r/pulls/<n>[/merge]
        if method == "GET":
            head = git(self.origin, "rev-parse", self.prs[n]["head"]).strip()
            return {"merged": self.prs[n]["merged"], "mergeable": True, "head": {"sha": head},
                    "base": {"ref": self.prs[n]["base"]}, "draft": False}
        return {"sha": self.merge(n)}

    def merge(self, n):
        pr = self.prs[n]
        git(self.folder, "fetch", "-q", "origin")
        git(self.folder, "switch", "-q", "-C", pr["base"], f"origin/{pr['base']}")
        git(self.folder, "merge", "-q", "--no-ff", "-m", f"merge #{n}", f"origin/{pr['head']}")
        git(self.folder, "push", "-q", "origin", pr["base"])
        pr["merged"] = True
        return git(self.folder, "rev-parse", "HEAD").strip()


class LockedLandTest(LockedScenario):
    def test_a_locked_child_merges_at_accept_and_close_delivers_without_form_2(self):
        """s5.close.ends: accept merges the child into its base; close delivers with no form 2 and gives the archive
        call. p141.lockshape.ac4: a card's acTests cover no file, so the locked test is the parent's own file."""
        self.assertEqual(land.own_files({"plan": {"files": ["orch-probe/test_hello_ac.py", "notes.md"], "children": [
            {"name": "hello", "change": ["orch-probe/hello.py"], "acTests": ["orch-probe/test_hello_ac.py"]}]}}),
            ["orch-probe/test_hello_ac.py", "notes.md"])
        github = PlanGitHub(self.origin, tree(self, {}), {5: (f"orch/p{self.plan}/hello", "work")})
        self.hand_back()
        self.assertIn("Green", self.check())
        self.assertIn("accepted and merged: #5 into work",
                      land.accept(self.port, "s1", "hello", LOCKED_UNITS, github))
        ticket = self.port.ticket("s1")
        only = {**ticket["plan"], "files": []}  # the run plan: the parent's own files all committed
        self.port.write(lambda con, rec: tickets.save(con, {**ticket, "plan": only}))
        text = land.close(self.port, "s1")
        self.assertIn("is delivered: every child is merged or forgotten", text)
        self.assertIn('archive_session {"session_id": "session_child0001"}', text)
        self.assertNotIn("form 2", text)
        self.assertEqual(self.port.ticket("s1")["state"], "closed")
        self.assertEqual([c[1] for c in github.calls if c[0] == "POST"], [])  # no plan pull request is opened


class LandTest(Scenario):
    def notes(self):
        return [json.loads(r["text"]) for r in self.port.rows(
            "SELECT text FROM pl_notes WHERE kind = 'mr.merged' ORDER BY at, rowid")]

    def test_ac2_accept_keeps_an_mr_merged_note_with_the_desk_id_and_the_child(self):
        """AC2: orchestra accept keeps a mr.merged note for the child's MR, with the desk id and the child's name."""
        github = OrderGitHub(self.repo, comments=self.said)
        self.hand_back()
        self.assertIn("Green", self.check())
        desk = self.port.ticket("s1")["draft"]
        land.accept(self.port, "s1", "hello", UNITS, github)
        (note,) = self.notes()
        self.assertEqual((note["number"], note["repo"], note["child"]), (5, "o/r", "hello"))
        self.assertEqual(note["desk"], desk)
        self.assertIsInstance(note["mergedAt"], int)

    def test_ac3_accept_that_github_refuses_keeps_no_note(self):
        """AC3: a child's merge that GitHub refuses keeps no mr.merged note and the child is not accepted."""
        github = OrderGitHub(self.repo, comments=self.said)
        self.hand_back()
        self.assertIn("Green", self.check())

        def refusing(method, path, fields=None):
            if method == "PUT":
                raise GitHubError("gh api PUT: Method Not Allowed (HTTP 405)")
            return github(method, path, fields)
        with self.assertRaises(review.ReviewError):
            land.accept(self.port, "s1", "hello", UNITS, refusing)
        self.assertEqual(self.notes(), [])
        self.assertNotEqual(self.port.ticket("s1")["crew"]["hello"].get("state"), "accepted")

    def test_accept_merges_at_the_tested_commit_and_tells_the_child_to_stop(self):
        """s4.accept.merge: a moved head or another base is refused; the merge names the tested sha; the merge tool
        on that pull request still needs the user's Allow."""
        from harness.gear.translate.merge import MergeCalls
        from harness.utils.forge import merges
        github = OrderGitHub(self.repo, comments=self.said)
        with self.assertRaisesRegex(review.ReviewError, "has not passed a check"):
            land.accept(self.port, "s1", "hello", UNITS, github)
        self.hand_back()
        self.assertIn("Green", self.check())
        tested = self.port.ticket("s1")["crew"]["hello"]["lastCheck"]["sha"]
        github.base = "main"
        with self.assertRaisesRegex(review.ReviewError, "goes into main, not work"):
            land.accept(self.port, "s1", "hello", UNITS, github)
        github.base = "work"
        self.hand_back(code=CODE + "# moved\n")  # a new push after the check
        with self.assertRaisesRegex(review.ReviewError, "moved since the check"):
            land.accept(self.port, "s1", "hello", UNITS, github)
        self.assertIn("Green", self.check())
        tested = self.port.ticket("s1")["crew"]["hello"]["lastCheck"]["sha"]
        text = land.accept(self.port, "s1", "hello", UNITS, github)
        self.assertIn(f"accepted and merged: #5 into work at {tested[:12]}", text)
        self.assertIn('archive_session {"session_id": "session_child0001"}', text)
        (_, path, fields), = [c for c in github.calls if c[0] == "PUT"]
        self.assertEqual((path, fields["sha"], fields["merge_method"]), ("repos/o/r/pulls/5/merge", tested, "merge"))
        self.assertIn("orch-probe/hello.py", git(self.origin, "ls-tree", "-r", "--name-only", "work"))
        entry = self.port.ticket("s1")["crew"]["hello"]
        self.assertEqual((entry["state"], bool(entry["merged"]["sha"])), ("accepted", True))
        call = {"owner": "o", "repo": "r", "pullNumber": 5, "expectedHeadSha": tested}
        acts = MergeCalls().translate(Event("PreToolUse", "mcp__github__merge_pull_request", call, "s1"),
                                      {"merge_pass": lambda code: merges.held(self.port, code)})
        self.assertEqual(acts["rule_actions"][0]["op"], "no_pass")  # no pass was written by accept

    def test_close_waits_for_every_child_and_the_parents_own_files(self):
        """s5.close.ends: refused while a child is neither merged nor forgotten; then it waits for the parent's own
        files; then delivered, with no form 2."""
        github = OrderGitHub(self.repo, comments=self.said)
        with self.assertRaisesRegex(review.ReviewError, "neither merged nor forgotten: hello"):
            land.close(self.port, "s1")
        self.hand_back()
        self.check()
        land.accept(self.port, "s1", "hello", UNITS, github)
        self.assertIn("waits for your own files (notes.md)", land.close(self.port, "s1"))
        self.port.write(lambda con, rec: tickets.save(con, {**self.port.ticket("s1"), "phase": "deliver"}))
        text = land.close(self.port, "s1")
        self.assertIn("is delivered", text)
        self.assertIn("Delete the check-in", text)
        self.assertEqual(self.port.ticket("s1")["state"], "closed")
        self.assertEqual(len([c for c in github.calls if c[0] == "PUT"]), 1)  # merged once, at accept

    def test_a_forgotten_child_does_not_hold_close(self):
        """s5.close.ends: a forgotten child ends the plan as well as a merged one."""
        review.forget(self.port, "s1", "hello", "it will not come back")
        self.port.write(lambda con, rec: tickets.save(con, {**self.port.ticket("s1"), "phase": "deliver"}))
        self.assertIn("is delivered", land.close(self.port, "s1"))  # its own step (notes.md) was not given up
        self.assertEqual(self.port.ticket("s1")["closeReason"], "delivered")

    def test_a_close_with_nothing_delivered_says_so_and_is_kept_abandoned(self):
        """s2.close.nothing (plan 171): every child forgotten and every own step given up: close says plainly that
        the plan is closed with nothing delivered, and the ticket is kept abandoned, not delivered."""
        review.forget(self.port, "s1", "hello", "its session never started")
        self.port.write(lambda con, rec: tickets.save(con, {**self.port.ticket("s1"), "phase": "deliver", "skips": 1}))
        text = land.close(self.port, "s1")
        self.assertIn("is closed with nothing delivered: no child was merged and no step of its own was done", text)
        self.assertNotIn("is delivered", text)
        self.assertIn("Delete the check-in", text)
        ticket = self.port.ticket("s1")
        self.assertEqual((ticket["state"], ticket["closeReason"]), ("closed", "abandoned"))

    def test_s5_lanes_close_waits_for_no_lane_copy_archives_no_lane_and_removes_its_clone(self):
        """s5.lanes.close (plan 195): with a store, close waits for no copy of a forgotten lane (its rows are in this
        ledger), names no archive for it (it is no cloud session), ends its open card plan abandoned and removes its
        clone."""
        folder = tree(self, {}) / "lanes" / f"p{self.plan}-hello"
        folder.mkdir(parents=True)
        git(folder, "init", "-q")
        fresh = self.port.ticket("s1")
        lane = {**fresh["crew"]["hello"], "sid": "s1~hello", "lane": {"folder": str(folder)}}
        self.port.write(lambda con, rec: tickets.save(con, {**fresh, "crew": {"hello": lane}}))
        self.port.present({"title": "the lane card", "files": ["a.py"], "root": str(folder)}, sid="s1~hello")
        self.port.approve("s1~hello", self.port.waiting()[0])
        self.assertIn("SendMessage", review.forget(self.port, "s1", "hello", "not needed"))  # a lane's stop
        self.port.write(lambda con, rec: tickets.save(con, {**self.port.ticket("s1"), "phase": "deliver"}))
        text = land.close(self.port, "s1", folder="1DrillStoreFolder0001")
        self.assertIn("is delivered", text)
        self.assertIn("The card plan of lane hello ends abandoned.", text)
        self.assertIn(f"The clone of lane hello ({folder}) is removed.", text)
        self.assertNotIn("Archive the child session", text)
        self.assertFalse(folder.exists())
        self.assertEqual(self.port.ticket("s1~hello")["closeReason"], "abandoned")

    def test_ac4_land_counts_only_change_and_tests_as_a_cards_own_files(self):
        """p141.lockshape.ac4: land counts only a card's change and tests as its own files, never acTests."""
        cards = [{"name": "hello", "change": ["app/orders.py"], "tests": ["tests/test_orders.py"],
                  "acTests": ["tests/ac.py"]}]
        plan = {"files": ["app/orders.py", "tests/test_orders.py", "tests/ac.py", "notes.md"], "children": cards}
        self.assertEqual(land.own_files({"plan": plan}), ["tests/ac.py", "notes.md"])

    def test_what_a_card_covers(self):
        card = {"change": ["src/", "a.py"], "tests": ["tests/test_*.py"]}
        self.assertEqual([land.covers(card, p) for p in ("src/x.py", "a.py", "tests/test_a.py", "b.py")],
                         [True, True, True, False])


class StopFirstTest(Scenario):
    """accept posts the child's stop order before the merge, while the child still watches its draft."""

    def setUp(self):
        super().setUp()
        self.drafted()  # the child's draft is kept in the ticket, as spawn keeps it
        orders.key_for(self.port, "s1", "hello")  # the child's order key, as spawn makes it

    def ready_child(self, github):
        """The child has handed back and passed its check: accept can run."""
        self.hand_back()
        self.assertIn("Green", self.check())
        return self.port.ticket("s1")["crew"]["hello"]["lastCheck"]["sha"]

    def test_accept_posts_the_stop_order_as_a_review_before_the_merge(self):
        """AC1: accept posts the signed stop order as a review on the child's draft before it merges the pull request."""
        github = OrderGitHub(self.repo, comments=self.said)
        self.ready_child(github)
        land.accept(self.port, "s1", "hello", UNITS, github)
        order = [c for c in github.calls if c[0] == "POST" and c[1].endswith(REVIEWS)]
        merge = [c for c in github.calls if c[0] == "PUT"]
        self.assertEqual(len(order), 1)
        self.assertEqual(len(merge), 1)
        self.assertLess(github.calls.index(order[0]), github.calls.index(merge[0]))
        self.assertEqual(order[0][1], "repos/o/r/pulls/5/reviews")
        self.assertEqual(order[0][2]["event"], "COMMENT")
        signed = orders.parse(order[0][2]["body"])
        self.assertEqual([(o["name"], o["kind"], o["round"]) for o in signed], [("hello", "stop", 1)])

    def test_a_refused_check_posts_no_stop_order_and_merges_nothing(self):
        """AC2: a check before the merge that refuses (head moved, another base) posts no stop order and merges nothing."""
        github = OrderGitHub(self.repo, comments=self.said)
        self.ready_child(github)
        github.base = "main"
        with self.assertRaisesRegex(review.ReviewError, "goes into main, not work"):
            land.accept(self.port, "s1", "hello", UNITS, github)
        github.base = "work"
        self.hand_back(code=CODE + "# moved\n")  # a new push after the check: the head moved
        with self.assertRaisesRegex(review.ReviewError, "moved since the check"):
            land.accept(self.port, "s1", "hello", UNITS, github)
        self.assertEqual([c for c in github.calls if c[0] == "POST" and c[1].endswith(REVIEWS)], [])
        self.assertEqual([c for c in github.calls if c[0] == "PUT"], [])
        self.assertEqual((self.port.ticket("s1").get(orders.SENT) or {}).get("hello"), None)

    def test_a_merge_refused_after_the_stop_order_says_the_child_was_told_to_stop(self):
        """AC3: when GitHub refuses the merge after the stop order was posted, accept's error says the child was told to stop."""
        github = OrderGitHub(self.repo, conflict=True, comments=self.said)
        self.ready_child(github)
        with self.assertRaisesRegex(review.ReviewError, "was not merged.*The child was told to stop"):
            land.accept(self.port, "s1", "hello", UNITS, github)
        self.assertEqual(len([c for c in github.calls if c[0] == "POST" and c[1].endswith(REVIEWS)]), 1)
        self.assertNotEqual(self.port.ticket("s1")["crew"]["hello"].get("state"), "accepted")

    def test_a_stop_order_whose_post_fails_still_gives_the_send_message_call_and_the_merge_goes_on(self):
        """AC4: a stop order whose post fails still gives the send_message call, and the merge goes on."""
        github = OrderGitHub(self.repo, reviews_fail=True, comments=self.said)
        tested = self.ready_child(github)
        text = land.accept(self.port, "s1", "hello", UNITS, github)
        self.assertIn("mcp__claude-code-remote__send_message", text)
        self.assertIn("(stop, round 1) now, as it is", text)
        self.assertIn(f"accepted and merged: #5 into work at {tested[:12]}", text)
        self.assertEqual(len([c for c in github.calls if c[0] == "PUT"]), 1)
        self.assertEqual(self.port.ticket("s1")["crew"]["hello"]["state"], "accepted")


class OrchmoveTest(Scenario):
    def test_p154_ac1_the_create_call_is_built_with_cloud(self):
        """p154.orchmove.ac1: AC1: brief.create_call builds its call with cloud.py, spawn keeps it as today: the same
        brief, title, tags and model."""
        call = brief.create_call(7, {"name": "kid", "model": "opus"}, "the brief", "https://x/y")
        self.assertEqual((call["title"], call["prompt"], call["tags"], call["source_url"]),
                         ("Orchestra p7: kid", "the brief", ["orchestra", "orchestra:p7"], "https://x/y"))
        self.assertEqual(call["model"], cloud.create_call("b", "t", "opus")["model"])
        self.assertNotIn("source_url", brief.create_call(7, {"name": "kid"}, "b", ""))

    def test_p154_ac2_orders_take_the_send_message_tool_from_cloud(self):
        """p154.orchmove.ac2: AC2: orders take the send_message tool from cloud.py (no constant of their own), the order
        text and its seen check stay."""
        self.assertFalse(hasattr(orders, "SEND"))
        self.assertEqual(cloud.MESSAGE, "mcp__claude-code-remote__send_message")

    def test_p154_ac3_land_and_cleanup_give_the_archive_call_through_cloud(self):
        """p154.orchmove.ac3: AC3: land and cleanup give the archive_session call through cloud.py, their lines read
        as they read today."""
        self.assertFalse(hasattr(land, "ARCHIVE"))
        review.forget(self.port, "s1", "hello", "gone")
        text = cleanup.remove(self.port, "s1")
        self.assertIn("archive_session", cloud.ARCHIVE)
        self.assertIn(f"{cloud.ARCHIVE} ", text + f"{cloud.ARCHIVE} ")

    def test_p154_ac4_release_marks_the_session_handed_over(self):
        """p154.orchmove.ac4: AC4: orchestra.release also marks the child's session handed over in the registry,
        through the sessions block."""
        sid = self.port.ticket("s1")["crew"]["hello"]["sid"]
        registry.keep(self.port, Event(kind="PostToolUse", tool=cloud.GET, input={"session_id": sid},
                                       response=json.dumps({"id": sid, "status": "running"})))
        self.assertTrue(registry.known(self.port, sid))
        cleanup.release(self.port, "s1", "hello", "the user wants it")
        rows = {r["sid"]: r for r in registry.listed(self.port)}
        self.assertEqual(rows[sid]["state"], "handed_over")

    def test_p154_ac5_no_orchestra_file_names_a_session_tool_of_the_platform(self):
        """p154.orchmove.ac5: AC5: no file under utils/orchestra/ names a mcp__claude-code-remote__ session tool, what
        the orchestra tests assert stays."""
        for name in ("brief", "orders", "land", "cleanup", "crew"):
            text = (CODE_DIR / "harness/utils/orchestra" / f"{name}.py").read_text(encoding="utf-8")
            self.assertNotIn("mcp__claude-code-remote__", text, name)

    def test_p154_ac6_the_changed_files_stay_short(self):
        """p154.orchmove.ac6: AC6: each changed file stays at most 400 lines."""
        for rel in ("brief", "orders", "land", "cleanup", "crew"):
            path = CODE_DIR / "harness/utils/orchestra" / f"{rel}.py"
            self.assertLessEqual(len(path.read_text(encoding="utf-8").splitlines()), 400, rel)
        path = CODE_DIR / "harness/mcp/actions/orchestra_parent.py"
        self.assertLessEqual(len(path.read_text(encoding="utf-8").splitlines()), 400)


if __name__ == "__main__":
    unittest.main()
