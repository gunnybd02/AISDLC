"""s3.lookback.trace (plan 188): lookback.trace leads a commit, or the commit of a file's line, to its plan
(utils/ledger/trace.py), in order: the ledger's commits, the memory's, the merge subject that brought it into the base
(a plan's "of plan P", a child's "Merge <name> (pull request #N)" through its mr.merged note), then the child's "#N name: "
and the title of issue #N on GitHub. A real repository with plan and child merges; a commit no link reaches says so."""
import json
import subprocess
import unittest

from harness.assemble.engine.ports import LedgerPort
from harness.mcp.actions import lookback
from harness.utils.contracts import ActionContext
from harness.utils.git.github import GitHubError
from harness.utils.ledger import trace
from harness.utils.ledger.export import snapshot
from harness.utils.ledger.join import join
from harness.utils.ledger.store import note
from harness.utils.plan import tickets
from harness.tests import tree
from harness.tests.e2e import copy_tree, git_repo
from harness.tests.utils.test_story import StoryBase


def run(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True).stdout.strip()


def commit(repo, path, text, message):
    (repo / path).write_text(text, encoding="utf-8")
    run(repo, "add", "-A")
    run(repo, "commit", "-q", "-m", message)
    return run(repo, "rev-parse", "HEAD")


class Hub:
    """GitHub as trace reads it: issue #9 is titled [p3] kid: ...; any other call is refused."""

    def __call__(self, method, path, fields=None):
        if method == "GET" and path.endswith("/issues/9"):
            return {"number": 9, "title": "[p3] kid: more greetings"}
        raise GitHubError("gh: Not Found (HTTP 404)")


class TraceTest(StoryBase):
    def setUp(self):
        super().setUp()
        self.repo = git_repo(self, {"a.py": "X = 1\n"})
        self.start = run(self.repo, "rev-parse", "HEAD")
        self.own = commit(self.repo, "a.py", "X = 2\n", "Change X")  # plan 1's own step: in the ledger
        self.port.write(lambda con, rec: rec.insert(con, "rec_commits", {
            "plan_id": 2, "service": "", "commit_sha": self.own, "at": 6000, "uid": "c-own"}))
        run(self.repo, "switch", "-q", "-c", "plan/p3")
        self.planned = commit(self.repo, "b.py", "Y = 1\n", "Plan 3 step")  # merged by plan 3's pull request
        run(self.repo, "switch", "-q", "work")
        run(self.repo, "merge", "-q", "--no-ff", "-m", "Merge pull request #5 of plan 3", "plan/p3")
        run(self.repo, "switch", "-q", "-c", "orch/p3/kid")
        self.kid = commit(self.repo, "c.py", "Z = 1\n", "#7 kid: add hello")  # merged by the child's merge
        run(self.repo, "switch", "-q", "work")
        run(self.repo, "merge", "-q", "--no-ff", "-m", "Merge kid (pull request #8)", "orch/p3/kid")
        self.port.write(lambda con, rec: note(con, "mr.merged", "o/r", 8, json.dumps(
            {"number": 8, "title": "[p3] kid: hello", "plan": 3, "desk": self.parent, "child": "kid", "repo": "o/r"}),
            "s1", 7000))
        run(self.repo, "switch", "-q", "-c", "orch/p3/kid2")
        self.loose = commit(self.repo, "d.py", "W = 1\n", "#9 kid: more")  # never merged: only its issue says
        self.joined = commit(self.repo, "e.py", "V = 1\n", "#10 kid2: its own step")  # in the child's own ledger
        run(self.repo, "switch", "-q", "work")
        self.join_child_commit(self.joined)

    def join_child_commit(self, sha):
        """kid2's own ledger, with its card plan and the commit its step made, joined into the parent's memory."""
        kid = LedgerPort(copy_tree(self))
        kid.touch_session("c2")
        desk = self.approve(kid, "c2", "Card plan of kid2")
        kid.write(lambda con, rec: rec.insert(con, "rec_commits", {"plan_id": 1, "service": "", "commit_sha": sha,
                                                                   "at": 8000, "uid": "c-kid2"}))
        out = tree(self, {})
        join(self.port.path, [str(snapshot(kid.path, out / "kid2", {"title": "kid2__x__stop__c2.db",
                                                                    "session": "c2"})["path"])])
        self.kid2_desk = desk

    def told(self, **kw):
        return trace.trace(self.port.path, str(self.repo), base="work", github=Hub(), slug="o/r", **kw)

    def test_each_link_leads_a_commit_to_its_plan(self):
        self.assertIn(f'{self.own[:12]} "Change X": plan 1 "Add the export door" ({self.desk}), found by its commit '
                      "in the ledger", self.told(sha=self.own[:10]))
        self.assertIn(f'{self.planned[:12]} "Plan 3 step": plan 3 "Greet people with children" ({self.parent}), found '
                      "by the merge that brought it in: Merge pull request #5 of plan 3", self.told(sha=self.planned))
        self.assertIn(f"plan 3 \"Greet people with children\" ({self.parent}), found by the merge that brought it in: "
                      "Merge kid (pull request #8), the merge of child kid", self.told(sha=self.kid))
        self.assertIn(f'plan 3 "Greet people with children" ({self.parent}), found by its subject: issue #9 is titled '
                      "[p3] kid: more greetings", self.told(sha=self.loose))
        self.assertIn(f'plan 1 "Card plan of kid2" ({self.kid2_desk}), found by its commit in the memory',
                      self.told(sha=self.joined))
        self.assertIn("no link found", self.told(sha=self.start))

    def test_a_files_line_is_traced_through_its_blame_and_the_action_answers(self):
        self.assertIn(f'{self.own[:12]} "Change X": plan 1', self.told(path="a.py", line=1))
        self.assertIn("cannot be read", self.told(sha="0" * 40))
        said = lookback.Trace().run(ActionContext({"ledger": self.port, "github": Hub()}),
                                    {"sha": self.own, "repo": str(self.repo)})
        self.assertIn('"Change X": plan 1', said)


if __name__ == "__main__":
    unittest.main()
