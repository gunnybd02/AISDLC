"""Sessions part 3, the issues: the parent's harness opens one GitHub issue per child (a fake GitHub here), each with its
card in words and a machine block with its sha256, keeps them in the ticket, and opens none again."""
from harness.utils.ledger.places import harness_project
import base64
import csv
import io
import json
import re
import unittest
from pathlib import Path
from unittest import mock

from harness.mcp.actions.orchestra import Spawn, Started, Tickets
from harness.utils.contracts import YES, ActionContext, ActionError, Event
from harness.utils.forge import fill
from harness.utils.plan.approval import approvals
from harness.utils.ledger import layout, store
from harness.utils.orchestra import issues
from harness.utils.plan import tickets as plan_tickets
from harness.tests import tree
from harness.tests.utils.test_review import AC_TEST, LOCKED_UNITS, LockedScenario


class FakeIssues:
    """GitHub REST as the issues call it: each POST opens the next issue number."""

    def __init__(self):
        self.calls = []

    def __call__(self, method, path, fields=None):
        if path.endswith("/pulls"):  # the control pull request of the plan: not an issue
            return {"number": 5, "html_url": "https://github.com/o/r/pull/5", "node_id": "PR_kw5"}
        self.calls.append((method, path, dict(fields or {})))
        n = 40 + len(self.calls)
        return {"number": n, "html_url": f"https://github.com/o/r/issues/{n}"}


class IssuesTest(LockedScenario):
    def ctx(self, github):
        return ActionContext({"plans": self.port, "session": lambda: "s1", "units": lambda: LOCKED_UNITS,
                              "github": github, "limits": lambda: {"children": 3, "rounds": 3}})

    def tickets(self, github=None):
        return Tickets().run(self.ctx(github or FakeIssues()), {"into": str(self.work)})

    def setUp(self):
        super().setUp()
        self.work = tree(self, {})
        self.port.write(lambda con, rec: plan_tickets.save(con, {**self.port.ticket("s1"), "crew": {}}))  # not started

    def revise(self, card=None, banned=None):
        """The user approves a revision of the plan: each child's card gets the keys of card (None keeps it), and the
        plan's banned commands may change (a rendered item, so its block's sha does too)."""
        draft = self.port.ticket("s1")["draft"]
        items = dict(self.port.revision(draft)["items"])
        if card is not None:
            items["children"] = [{**c, **card} for c in items["children"]]
        if banned is not None:
            items["banned"] = banned
        _, _, question = self.port.present(items, draft, sid="s1")
        approvals(self.port, "s1", {question: YES})

    def test_ac1_an_opened_issue_is_kept_with_the_plan_sha_its_block_names(self):
        """p147.ticketsync.ac1: AC1: tickets keeps, with each issue it opens, the plan sha its block names (planSha)."""
        github = FakeIssues()
        self.tickets(github)
        ticket = self.port.ticket("s1")
        held = ticket[issues.ISSUES]["children"]["hello"]
        block, _ = issues.read_block(github.calls[0][2]["body"])
        self.assertEqual(held["planSha"], ticket["plan"]["sha"])
        self.assertEqual(held["planSha"], block["planSha"])

    def test_ac2_a_row_names_its_issues_kept_plan_sha_or_else_the_plans(self):
        """p147.ticketsync.ac2: AC2: a ticket row's plan sha is its issue's kept planSha; an issue kept without one
        falls back to the plan's sha."""
        plan = self.port.ticket("s1")["plan"]
        held = {"hello": {"number": 41, "repo": "o/r", "sha": "ab" * 32}}

        def row_plan_sha():
            return next(csv.DictReader(io.StringIO(issues.ticket_csv(plan, held, "2026-01-01T00:00:00Z"))))["plan sha"]
        self.assertEqual(row_plan_sha(), plan["sha"])  # kept without a planSha: the plan's sha
        held["hello"]["planSha"] = "cd" * 32
        self.assertEqual(row_plan_sha(), "cd" * 32)  # the kept planSha

    def test_ac3_a_revision_that_keeps_a_card_keeps_its_issue_and_its_row_names_the_issues_plan_sha(self):
        """p147.ticketsync.ac3: AC3: after a revision that keeps a card, its issue stays as it is and the new ticket row
        names the issue's plan sha."""
        github = FakeIssues()
        self.tickets(github)
        before = self.port.ticket("s1")
        held, old_plan = before[issues.ISSUES]["children"]["hello"], before["plan"]["sha"]
        calls = len(github.calls)
        self.revise(banned=["force push"])
        self.assertNotEqual(self.port.ticket("s1")["plan"]["sha"], old_plan)
        self.tickets(github)
        ticket = self.port.ticket("s1")
        self.assertEqual(ticket[issues.ISSUES]["children"]["hello"], held)  # the issue is not touched
        self.assertEqual(len(github.calls), calls)
        made = ticket[issues.ISSUES]["files"]["hello"]
        row = next(csv.DictReader(io.StringIO(Path(made["path"]).read_text())))
        self.assertEqual(row["plan sha"], old_plan)
        self.assertEqual(row["issue sha"], held["sha"])

    def test_ac4_a_revision_that_changes_a_card_updates_the_issue_and_its_row_to_the_new_plan_sha(self):
        """p147.ticketsync.ac4: AC4: a revision that changes a card still updates its issue, and that issue and its row
        then name the new plan sha."""
        github = FakeIssues()
        self.tickets(github)
        self.revise(card={"change": ["orch-probe/hello.py", "orch-probe/extra.py"]})
        new_plan = self.port.ticket("s1")["plan"]["sha"]
        self.tickets(github)
        ticket = self.port.ticket("s1")
        method, path, fields = github.calls[-1]
        self.assertEqual((method, path), ("PATCH", "repos/o/r/issues/41"))
        block, _ = issues.read_block(fields["body"])
        held = ticket[issues.ISSUES]["children"]["hello"]
        self.assertEqual((held["planSha"], block["planSha"]), (new_plan, new_plan))
        made = ticket[issues.ISSUES]["files"]["hello"]
        row = next(csv.DictReader(io.StringIO(Path(made["path"]).read_text())))
        self.assertEqual(row["plan sha"], new_plan)

    def test_the_ticket_file_has_a_row_per_child_and_its_upload_is_recorded(self):
        """s4.ticket.csv, s4.ticket.uploaded and s2.ticket: harness code writes the CSV; it goes to Drive as ticket.csv
        in the child's folder (never a tickets folder); the hook knows its upload by the file's sha256."""
        root = "1RootFolderId0001"
        with mock.patch.dict("os.environ", {store.ENV: root}):
            text = self.tickets()
        ticket = self.port.ticket("s1")
        made = ticket[issues.ISSUES]["files"]["hello"]
        self.assertEqual(made["title"], f"{ticket['draft']}__hello__{ticket['plan']['sha'][:12]}.csv")
        rows = list(csv.reader(io.StringIO((self.work / ".harness-export" / made["title"]).read_text())))
        self.assertEqual(rows[0], list(issues.COLUMNS))
        held = ticket[issues.ISSUES]["children"]["hello"]
        self.assertEqual(rows[1][:9], ["41_issue_hello", ticket["plan"]["sha"], "hello", "github.com/o/r", "#41",
                                       held["sha"], f"orch/p{self.plan}/hello", "orch-probe/hello.py",
                                       "orch-probe/test_hello_ac.py"])
        self.assertRegex(rows[1][9], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
        self.assertIn("First find the store's folder " + harness_project() + "/P", text)  # no repo URL: the harness project
        self.assertNotIn("tickets folder", text)
        (row,) = self.port.rows("SELECT text FROM pl_notes WHERE kind = 'fill.call' AND target = 'create_file' "
                                "ORDER BY rowid DESC LIMIT 1")
        kept = json.loads(row["text"])  # the upload is a short call: the harness keeps the whole one
        self.assertEqual((kept["title"], kept["base64Content"], kept["contentMimeType"]),
                         ("ticket.csv", f"sha256:{made['sha256']}:{made['path']}", "text/csv"))
        self.assertEqual(store.ticket_held(self.port, made["title"]), "")
        answer = {"id": "1TicketFileId0001", "title": "ticket.csv"}
        given = {"title": "ticket.csv", "base64Content": f"sha256:{made['sha256']}:{made['path']}"}
        notes = store.uploaded(self.port, Event("PostToolUse", "mcp__Google_Drive__create_file", given, "s1", "/w",
                                                answer))
        self.assertEqual(notes, [f"The store holds the ticket file {made['title']} as ticket.csv (Drive file "
                                 "1TicketFileId0001)."])
        self.assertEqual(store.ticket_held(self.port, made["title"]), "1TicketFileId0001")
        other = Event("PostToolUse", "mcp__Google_Drive__create_file", {"title": "x.csv"}, "s1", "/w",
                      {"id": "1OtherFileId00001", "title": "x.csv"})
        self.assertEqual(store.uploaded(self.port, other), [])  # a file the harness did not make is not a ticket

    def test_a_ticket_upload_given_with_its_content_filled_in_is_known_by_its_hash(self):
        """s4.ticket.uploaded: the hook may see base64Content as the content itself, not the sha256: reference; the
        hash of the decoded content still tells the ticket.csv, and other content does not."""
        with mock.patch.dict("os.environ", {store.ENV: "1RootFolderId0001"}):
            self.tickets()
        made = self.port.ticket("s1")[issues.ISSUES]["files"]["hello"]
        body = base64.b64encode(Path(made["path"]).read_bytes()).decode()
        wrong = Event("PostToolUse", "mcp__Google_Drive__create_file",
                      {"title": "ticket.csv", "base64Content": base64.b64encode(b"other").decode()}, "s1", "/w",
                      {"id": "1OtherFileId00001", "title": "ticket.csv"})
        self.assertEqual(store.uploaded(self.port, wrong), [])
        given = {"title": "ticket.csv", "base64Content": body}
        notes = store.uploaded(self.port, Event("PostToolUse", "mcp__Google_Drive__create_file", given, "s1", "/w",
                                                {"id": "1TicketFileId0001", "title": "ticket.csv"}))
        self.assertEqual(notes, [f"The store holds the ticket file {made['title']} as ticket.csv (Drive file "
                                 "1TicketFileId0001)."])
        self.assertEqual(store.ticket_held(self.port, made["title"]), "1TicketFileId0001")

    def test_each_child_ticket_goes_to_its_subtask_folder_and_its_brief_names_its_path(self):
        """s3.tickets.per-child: a plan that names its repo gets store/<project>/P<plan>-<title>/<child>/: the ticket
        file goes there (the folders found or made first), and the brief names that path for the child's stop copy."""
        root = "1RootFolderId0001"
        fresh = self.port.ticket("s1")
        plan = {**fresh["plan"], "title": "Hello module", "repos": {"probe": {"url": "https://github.com/o/r", "base": "work"}}}
        self.port.write(lambda con, rec: plan_tickets.save(con, {**fresh, "plan": plan}))
        path = ["r", f"P{self.plan}-hello-module", "hello"]
        with mock.patch.dict("os.environ", {store.ENV: root}):
            text = self.tickets()
            self.assertIn("First find the store's folder " + "/".join(path), text)
            found = [json.loads(r["text"])["query"] for r in self.port.rows(
                "SELECT text FROM pl_notes WHERE kind = 'fill.call' AND target = 'search_files'")]
            self.assertIn(f"title = 'r' and mimeType = '{store.FOLDER_MIME}' and parentId = '{root}'", found)
            self.assertEqual(json.loads(self.port.rows("SELECT text FROM pl_notes WHERE kind = 'fill.call' AND target "
                                                       "= 'create_file' ORDER BY rowid DESC LIMIT 1")[0]["text"])
                             ["parentId"], {"storePath": path})
            title = self.port.ticket("s1")[issues.ISSUES]["files"]["hello"]["title"]
            store.uploaded(self.port, Event("PostToolUse", "mcp__Google_Drive__create_file", {"title": title}, "s1",
                                            "/w", {"id": "1TicketFileId0001", "title": title}))
            brief = fill.call_in(self.port, Spawn().run(self.ctx(FakeIssues()), {"name": "hello"}))["prompt"]
        self.assertIn('"store": {"path": ' + json.dumps(path) + "}", brief)

    def test_tickets_locks_nothing_and_refuses_no_card_for_unlocked_tests(self):
        """p141.lockparent.ac6: AC6: tickets opens the issues with no lock step and no unlocked-tests refusal."""
        text = self.tickets()
        self.assertNotIn("Locked", text)
        self.assertIn("hello: issue #41", text)
        self.assertNotIn("lock", self.port.ticket("s1"))

    def test_with_no_store_folder_the_ticket_stays_here(self):
        self.assertIn("no store folder is set", self.tickets())

    def test_each_child_gets_one_issue_kept_in_the_ticket(self):
        """s3.issues.open: one per card, kept; a second call opens none."""
        github = FakeIssues()
        text = self.tickets(github)
        self.assertIn("hello: issue #41 (https://github.com/o/r/issues/41) opened", text)
        (method, path, fields), = github.calls
        self.assertEqual((method, path), ("POST", "repos/o/r/issues"))
        self.assertTrue(fields["title"].startswith(f"[p{self.plan}] hello: Add a hello module"))
        held = self.port.ticket("s1")[issues.ISSUES]["children"]["hello"]
        self.assertEqual((held["number"], held["repo"]), (41, "o/r"))
        self.assertIn("opened before", self.tickets(github))
        self.assertEqual(len(github.calls), 1)

    def test_the_machine_block_and_its_sha(self):
        """s3.issues.block: plan, plan sha, child, repo, branch, start, scope and AC tests; the sha of its JSON."""
        github = FakeIssues()
        self.tickets(github)
        body = github.calls[0][2]["body"]
        found = re.search(re.escape(issues.ISSUE_OPEN) + r"\n(\{.*\})\nsha256: ([0-9a-f]{64})\n" +
                          re.escape(issues.ISSUE_CLOSE), body)
        block = json.loads(found.group(1))
        ticket = self.port.ticket("s1")
        self.assertEqual(block, {"format": "harness-issue/1", "plan": ticket["draft"], "planSha": ticket["plan"]["sha"],
                                 "child": "hello", "repo": "https://github.com/o/r", "path": ".",
                                 "branch": f"orch/p{self.plan}/hello", "start": "",
                                 "scope": ["orch-probe/hello.py"], "tests": [],
                                 "acTests": ["orch-probe/test_hello_ac.py"]})
        self.assertEqual(found.group(2), issues.block_sha(block))
        self.assertEqual(ticket[issues.ISSUES]["children"]["hello"]["sha"], found.group(2))
        self.assertEqual(issues.read_block(body), (block, found.group(2)))

    def test_an_issue_is_in_one_format(self):
        """s1.issue.format: the title, the sections in order, the card in words, the branch and the commit format."""
        github = FakeIssues()
        self.tickets(github)
        title, body = github.calls[0][2]["title"], github.calls[0][2]["body"]
        self.assertEqual(title, f"[p{self.plan}] hello: Add a hello module that greets a person by name")
        self.assertEqual(issues.format_problems(body), [])
        lines = body.split("\n")
        self.assertEqual([h for h in lines if h.startswith("## ")], list(issues.SECTIONS))
        for heading, words in (("## Acceptance criteria", "- AC1: hello('Ann') returns 'Hello, Ann'"),
                               ("## Scope", "- orch-probe/hello.py"), ("## Tests", "- none"),
                               ("## Locked acceptance tests", "- orch-probe/test_hello_ac.py"),
                               ("## Branch", f"orch/p{self.plan}/hello. The child pushes only this branch.")):
            self.assertIn(words, lines[lines.index(heading):], heading)
        self.assertIn("`#<this issue> hello: <what>`", body)
        self.assertIn("`#<this issue> hello: start`, made from the base; it changes no file.", body)
        self.assertIn("the child registers with a comment on this issue", body)
        self.assertEqual(issues.format_problems("## Goal\nx"), ["it has no section Acceptance criteria",
                         "it has no section Scope", "it has no section Tests", "it has no section Locked acceptance "
                         "tests", "it has no section Branch", "it has no section Commits", "it holds no machine block"])


    def test_s3_a_new_issue_says_its_start_commit_changes_no_file(self):
        """s3.words.issue (plan 150): a new issue says its start commit changes no file and names no locked test in that
        sentence; its format and sections stay (harness-issue/1)."""
        github = FakeIssues()
        self.tickets(github)
        body = github.calls[0][2]["body"]
        commits = body[body.index("## Commits"):]
        self.assertIn("made from the base; it changes no file.", commits)
        self.assertNotIn("locked", commits)
        self.assertEqual(issues.format_problems(body), [])
    def test_spawn_waits_for_the_issue_and_the_uploaded_ticket(self):
        """s5.spawn.tickets: a child starts by its issue alone (no lock) and, with a store folder,
        the ticket file in the store."""
        ctx = self.ctx(FakeIssues())
        with mock.patch.dict("os.environ", {store.ENV: "1RootFolderId0001"}):
            self.tickets()
            with self.assertRaises(ActionError) as e:
                Spawn().run(ctx, {"name": "hello"})
            self.assertIn("is not in the store yet", str(e.exception))
            title = self.port.ticket("s1")[issues.ISSUES]["files"]["hello"]["title"]
            store.uploaded(self.port, Event("PostToolUse", "mcp__Google_Drive__create_file", {"title": title}, "s1",
                                            "/w", {"id": "1TicketFileId0001", "title": title}))
            text = fill.call_in(self.port, Spawn().run(ctx, {"name": "hello"}))["prompt"]  # the brief, kept
        self.assertIn("issue #41 (https://github.com/o/r/issues/41)", text)
        self.assertIn(title, text)

    def test_ac1_after_a_revision_the_ticket_goes_into_the_plans_number_folder(self):
        """p138.ticketfolder.ac1: AC1: with a revision (rootId 77, plan id 9999) the upload names P77-<title>/hello."""
        ticket = {**self.port.ticket("s1"), "rootId": 77}
        self.port.write(lambda con, rec: plan_tickets.save(con, ticket))
        plan = {**ticket["plan"], "id": 9999}
        files = {"hello": {"title": "d__hello__s.csv", "drive": "ticket.csv", "sha256": "ab" * 32, "path": "/w/t.csv"}}
        text = issues.upload_words(self.port, "s1", plan, files, "1RootFolderId0001")
        self.assertIn(f"P77-{layout.slug(ticket['plan'].get('title', ''))}/hello", text)
        self.assertNotIn("P9999", text)

    def test_ac4_a_plan_with_no_revision_uploads_as_before(self):
        """p138.ticketfolder.ac4: AC4: no rootId, the plan's own id names the folder."""
        ticket = {**self.port.ticket("s1")}
        ticket.pop("rootId", None)
        self.port.write(lambda con, rec: plan_tickets.save(con, ticket))
        plan = {**ticket["plan"]}
        files = {"hello": {"title": "d__hello__s.csv", "drive": "ticket.csv", "sha256": "ab" * 32, "path": "/w/t.csv"}}
        text = issues.upload_words(self.port, "s1", plan, files, "1RootFolderId0001")
        self.assertIn(f"P{plan['id']}-{layout.slug(plan.get('title', ''))}/hello", text)

    def test_no_issue_once_a_child_has_started(self):
        Started().run(self.ctx(FakeIssues()), {"name": "hello", "sid": "session_child0002"})
        with self.assertRaises(ActionError) as e:
            self.tickets()
        self.assertIn("a child has started", str(e.exception))


if __name__ == "__main__":
    unittest.main()
