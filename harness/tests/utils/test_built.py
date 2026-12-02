"""Built (plan 230, utils/git/built.py): what was built, PR by PR, from GitHub's merged pull requests, newest first, each
with its day, plan, title and the What changed part of its description."""
import unittest

from harness.utils.git import built

BODY = ("Plan 229: a project report in one skill.\n\n## What changed\n| Part | Files |\n|---|---|\n| load | `load.py` |\n\n"
        "## Tests\nAll green.\n")


def pr(number, merged="2026-12-02T05:34:00Z", ref="plan/p229-8846ed", title="Project report", body=BODY):
    return {"number": number, "merged_at": merged, "head": {"ref": ref}, "title": title, "body": body}


class FakeGitHub:
    """Closed pull requests in pages of 100, as GitHub answers repos/<repo>/pulls."""

    def __init__(self, prs):
        self.prs, self.calls = prs, []

    def __call__(self, method, path, fields):
        self.calls.append((method, path, dict(fields)))
        page = int(fields["page"])
        return self.prs[(page - 1) * 100:page * 100]


class BuiltTest(unittest.TestCase):
    def test_s2_lookback_built_merged_prs_newest_first_with_day_plan_title_and_what_changed(self):
        """s2.lookback.built: merged PRs only, newest first, from since on, at most last; each with its number, day,
        plan (from its branch, else its title) and title, then the What changed part; a body with no such heading
        shows its first lines; a long part is cut."""
        github = FakeGitHub([pr(411), pr(410, merged=None, title="closed, not merged"),
                             pr(409, ref="fix-it", title="Plan 227: report numbers", body="One line.\nTwo lines."),
                             pr(300, ref="plan/p150-aaa", title="Old")])
        lines = built.built(github, "o/r", since=400)
        self.assertEqual(lines[0], "What was built in o/r, newest first: 2 of 2 merged pull request(s) from #400. "
                                   "Before #412 it is also told in .claude/docs/handover.md.")
        text = "\n".join(lines)
        self.assertIn("### #411 (2026-12-02, plan 229): Project report\n| Part | Files |\n|---|---|\n| load | `load.py` |",
                      text)
        self.assertNotIn("All green", text)  # the next heading ends the part
        self.assertIn("### #409 (2026-12-02, plan 227): Plan 227: report numbers\nOne line.\nTwo lines.", text)
        self.assertNotIn("#410", text)
        self.assertNotIn("#300", text)
        self.assertEqual(github.calls[0], ("GET", "repos/o/r/pulls", {"state": "closed", "per_page": 100, "page": 1}))
        self.assertEqual(len([x for x in built.built(github, "o/r", last=1) if x.startswith("### ")]), 1)
        long = built.changed("## What changed\n" + "x" * 3000)
        self.assertTrue(long.endswith(" ...") and len(long) == built.PART + 4)
        self.assertEqual(built.changed(""), "")

    def test_s2_lookback_built_reads_further_pages_until_older_than_since(self):
        """s2.lookback.built: a full page of 100 leads to the next one, until a page holds only PRs older than since."""
        github = FakeGitHub([pr(n) for n in range(450, 200, -1)])
        prs = built.merged(github, "o/r", since=380)
        self.assertEqual([p["number"] for p in prs][:2], [450, 449])
        self.assertEqual(prs[-1]["number"], 380)
        self.assertEqual(len(github.calls), 2)  # page 2 reaches below 380: no page 3


if __name__ == "__main__":
    unittest.main()
