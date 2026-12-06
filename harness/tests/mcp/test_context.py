"""The context block (harness/mcp/actions/context.py): it reads a repository's map from a context folder given by path,
for the repository named (a clone's folder or a URL), else the plan's root."""
import json
import subprocess
import unittest
from unittest import mock

from harness.mcp.actions.context import Feature, Impact, Map, Note, Now, Sync, Where
from harness.tests import tree
from harness.utils.context import situation
from harness.utils.git.github import GitHubError
from harness.utils.contracts import ActionContext, ActionError

REPOS = "shop:\n  url: https://github.com/acme/shop\n"
MAP = """\
repo: https://github.com/acme/shop
modules:
  plan:
    path: src/plan/
    does: the one way work is approved
    features:
      step_done:
        does: ends a step and commits it
        code: [src/plan/steps.py]
        tests: [tests/test_steps.py]
        call: run("plan", "step_done", {"message": "..."})
      verify:
        does: runs the tests
        code: src/plan/verify.py
"""


LAYERED = """\
repo: https://github.com/acme/shop
modules:
  plan:
    features:
      step_done:
        does: ends a step and commits it
        why: every step is proven before it is kept
        ac:
          - a step with no test is refused
        code: [src/plan/steps.py]
        tests: [tests/test_steps.py]
        call: run("plan", "step_done")
      verify:
        code: [src/plan/verify.py]
"""
CODE = {"src/plan/__init__.py": "", "src/plan/steps.py": "X = 1\n", "src/plan/verify.py": "Y = 1\n",
        "src/plan/ship.py": "from plan import steps\n", "tests/test_steps.py": "from plan import ship\n",
        "tests/test_other.py": "import json\n"}


def git(folder, *words):
    subprocess.run(["git", "-C", str(folder), "-c", "user.name=t", "-c", "user.email=t@example.com", *words],
                   check=True, capture_output=True)


class Plans:
    """The plans port: the session's ticket, with its plan's root."""

    def __init__(self, root=""):
        self.root = root

    def ticket(self, sid):
        return {"plan": {"root": self.root}} if self.root else None


class ContextActionTest(unittest.TestCase):
    def setUp(self):
        self.context = tree(self, {"repos.yaml": REPOS, "shop/semantic.yaml": MAP})
        self.clone = tree(self, {"src/plan/steps.py": "x = 1\n", "src/plan/verify.py": "y = 1\n"})
        subprocess.run(["git", "init", "-q", str(self.clone)], check=True)
        subprocess.run(["git", "-C", str(self.clone), "remote", "add", "origin", "https://github.com/acme/shop.git"],
                       check=True)

    def where(self, args, root=""):
        ctx = ActionContext({"plans": Plans(root), "session": lambda: "s1"})
        return Where().run(ctx, {"path": str(self.context), **args})

    def test_s2_context_where_answers_the_matching_features_and_marks_gone_files(self):
        """s2.context.where: the best match first with its does line, path, code, tests and call; a file the clone
        no longer holds is marked gone; the repository is the clone named, or the plan's root; nothing matching says
        so."""
        text = self.where({"words": "step done", "repo": str(self.clone)})
        lines = text.splitlines()
        self.assertTrue(lines[0].startswith("shop (https://github.com/acme/shop.git), map "))
        self.assertEqual(lines[1:5], ["plan.step_done: ends a step and commits it", "  code: src/plan/steps.py",
                                      "  tests: tests/test_steps.py (gone)",
                                      '  call: run("plan", "step_done", {"message": "..."})'])
        self.assertNotIn("plan.verify", text)
        self.assertIn("plan.verify: runs the tests", self.where({"words": "tests"}, root=str(self.clone)))
        self.assertIn("Nothing in the map of shop matches: billing", self.where({"words": "billing",
                                                                               "repo": str(self.clone)}))
        with self.assertRaises(ActionError) as caught:
            self.where({"words": "x", "repo": "https://github.com/acme/other"})
        self.assertIn("has no row for acme/other", str(caught.exception))

    def test_s3_context_now_answers_with_or_without_a_context_folder(self):
        """s3.context.now: from a clone with its map it names the repository, the map's modules and no plan; with no
        context folder it still answers and says how to get one."""
        ctx = ActionContext({"plans": Plans(), "session": lambda: "s1"})
        with mock.patch.object(situation, "call", side_effect=GitHubError("no gh")):
            lines = Now().run(ctx, {"path": str(self.context), "repo": str(self.clone)}).splitlines()
            self.assertTrue(lines[0].startswith("shop: https://github.com/acme/shop.git, branch "))
            self.assertEqual(lines[1], f"Map: {self.context / 'shop' / 'semantic.yaml'}, 1 modules: plan")
            self.assertIn("Plan: none in force in this session.", lines)
            with mock.patch.dict("os.environ", {"HARNESS_CONTEXT": ""}):
                bare = Now().run(ctx, {"repo": str(self.clone)})
        self.assertIn("Map: none (no context folder: give path", bare)
        self.assertIn('run("context", "map"', bare)

    def test_p256_nowpr_ac3_now_says_in_one_line_that_github_was_not_asked_and_answers_the_rest(self):
        """AC3: with no GitHub access or a repository not on GitHub, now says so in one line and answers the rest."""
        ctx = ActionContext({"plans": Plans(), "session": lambda: "s1"})
        args = {"path": str(self.context), "repo": str(self.clone)}
        with mock.patch.object(situation, "call", side_effect=GitHubError("no gh")):
            lines = Now().run(ctx, args).splitlines()
        self.assertEqual([x for x in lines if x.startswith("GitHub not asked")],
                         ["GitHub not asked: no GitHub access from here"])
        self.assertFalse([x for x in lines if x.startswith(("Pull request", "CI at"))])
        self.assertTrue(lines[0].startswith("shop: ") and lines[-1].startswith("Next: "))
        subprocess.run(["git", "-C", str(self.clone), "remote", "set-url", "origin", "git@example.org:acme/shop.git"],
                       check=True)
        with mock.patch.object(situation, "call") as called:
            again = Now().run(ctx, {"repo": str(self.clone), "path": str(self.context)})
        called.assert_not_called()
        self.assertIn("GitHub not asked: the repository is not on GitHub", again)

    def layered(self):
        """A context folder with a layered map, and a clone committed on main with an origin."""
        context = tree(self, {"repos.yaml": REPOS, "shop/semantic.yaml": LAYERED})
        clone = tree(self, CODE)
        git(clone, "init", "-q", "-b", "main")
        git(clone, "remote", "add", "origin", "https://github.com/acme/shop.git")
        git(clone, "add", "-A")
        git(clone, "commit", "-q", "-m", "base")
        return ActionContext({"plans": Plans(), "session": lambda: "s1"}), context, clone

    def test_s3_context_feature_answers_the_meaning_then_the_code_layer(self):
        """s3.context.feature: does, why, ac and call from the map; code and tests; the importers and the tests a
        change reaches, computed from the clone, with the verify line for them; an unknown name says so."""
        ctx, context, clone = self.layered()
        lines = Feature().run(ctx, {"name": "step_done", "path": str(context), "repo": str(clone)}).splitlines()
        self.assertEqual(lines, ["plan.step_done: ends a step and commits it",
                                 "  why: every step is proven before it is kept",
                                 "  ac: a step with no test is refused",
                                 '  call: run("plan", "step_done")',
                                 "  code: src/plan/steps.py",
                                 "  tests: tests/test_steps.py",
                                 "Imported by (1): src/plan/ship.py",
                                 "Tests a change reaches (1 of 2 test modules): tests/test_steps.py",
                                 "Run only these: python3 <core>/anchor.py cli verify -- python3 -m unittest "
                                 "tests.test_steps"])
        bare = Feature().run(ctx, {"name": "verify", "path": str(context), "repo": str(clone)})
        self.assertIn("why: (not written yet: add why to the map)", bare)
        with self.assertRaises(ActionError) as caught:
            Feature().run(ctx, {"name": "billing", "path": str(context), "repo": str(clone)})
        self.assertIn("has no one feature billing", str(caught.exception))

    def test_s3_context_impact_answers_what_a_change_reaches_and_the_rules_it_may_break(self):
        """s3.context.impact: for the files given, or else those changed on the branch against main, the importers,
        the tests a change reaches with their verify line, and the features touched with their ac; with no map the
        code layer still answers."""
        ctx, context, clone = self.layered()
        given = Impact().run(ctx, {"files": ["src/plan/steps.py"], "path": str(context), "repo": str(clone)})
        lines = given.splitlines()
        self.assertEqual(lines[0], f"Impact of 1 file(s) in {clone}: src/plan/steps.py")
        self.assertEqual(lines[1:3], ["Imported by (1): src/plan/ship.py",
                                      "Tests a change reaches (1 of 2 test modules): tests/test_steps.py"])
        self.assertIn("Features touched (1):", lines)
        self.assertIn("  ac: a step with no test is refused", lines)

        (clone / "src" / "plan" / "verify.py").write_text("Y = 2\n")
        changed = Impact().run(ctx, {"path": str(context), "repo": str(clone)})
        self.assertIn(f"Impact of 1 file(s) in {clone}: src/plan/verify.py", changed)
        self.assertIn("plan.verify: (no does line)", changed)
        with mock.patch.dict("os.environ", {"HARNESS_CONTEXT": ""}):
            nomap = Impact().run(ctx, {"files": ["src/plan/steps.py"], "repo": str(clone)})
        self.assertIn("Tests a change reaches (1 of 2 test modules)", nomap)
        self.assertIn("Features touched: no map (no context folder", nomap)

    def test_s4_context_map_drafts_from_the_clone_and_never_writes_over(self):
        """s4.context.map: from a clone it drafts the map and its row into an empty context folder; a second call is
        refused; a repository with no clone here is refused."""
        ctx = ActionContext({"plans": Plans(), "session": lambda: "s1"})
        empty = tree(self, {})
        said = Map().run(ctx, {"path": str(empty), "repo": str(self.clone)})
        self.assertEqual(said, f"Drafted {empty / 'shop' / 'semantic.yaml'} and its row in repos.yaml: 1 modules, 2 "
                               "features. Correct its does lines (they come from docstrings only); then context where "
                               "and context now answer from it.")
        for args, message in (({"repo": str(self.clone)}, "exists: map never writes over a map"),
                              ({"repo": "https://github.com/acme/nowhere"}, "map needs the repository's clone")):
            with self.assertRaises(ActionError) as caught:
                Map().run(ctx, {"path": str(empty), **args})
            self.assertIn(message, str(caught.exception))

    def test_p246_mapsync_context_sync_and_note_answer_what_moved_and_the_old_notes(self):
        """sync answers the files read, the drafts and the touched features with no ac and their note call; note
        answers the old why and ac, and an unknown name is refused."""
        ctx, context, clone = self.layered()
        sync_args = {"path": str(context), "repo": str(clone)}
        first = Sync().run(ctx, sync_args)
        self.assertIn("6 file(s) read, 0 renamed, 1 feature(s) drafted", first)
        self.assertIn('no ac yet: plan.verify: run("context", "note", {"name": "plan.verify"', first)
        (clone / "src" / "plan" / "extra.py").write_text("Z = 2\n")
        git(clone, "add", "-A")
        git(clone, "commit", "-q", "-m", "more")
        second = Sync().run(ctx, sync_args)
        self.assertIn("1 file(s) read, 0 renamed, 1 feature(s) drafted", second)
        self.assertIn("  drafted: src/plan.extra", second)
        said = Note().run(ctx, {"name": "verify", "why": "it runs", "ac": ["a red run stops"], **sync_args})
        self.assertIn("  old why: (none)", said)
        again = Note().run(ctx, {"name": "plan.verify", "why": "it proves", **sync_args})
        self.assertIn("  old ac: a red run stops", again)
        with self.assertRaises(ActionError):
            Note().run(ctx, {"name": "billing", **sync_args})

    def _noted(self):
        ctx, context, clone = self.layered()
        args = {"path": str(context), "repo": str(clone), "name": "plan.step_done"}
        return ctx, args

    def test_p278_noteclear_ac1_clear_why_empties_why_and_keeps_ac(self):
        """AC1: clear [why] empties the why and keeps the ac."""
        ctx, args = self._noted()
        Note().run(ctx, {**args, "clear": ["why"]})
        said = Note().run(ctx, args)
        self.assertIn("  old why: (none)", said)
        self.assertIn("  old ac: a step with no test is refused", said)

    def test_p278_noteclear_ac2_clear_ac_empties_or_is_replaced_by_given_ac(self):
        """AC2: clear [ac] alone empties the rules; with ac given the new list replaces the old."""
        ctx, args = self._noted()
        Note().run(ctx, {**args, "clear": ["ac"]})
        self.assertIn("  old ac: (none)", Note().run(ctx, args))
        Note().run(ctx, {**args, "ac": ["one", "two"], "clear": ["ac"]})
        self.assertIn("  old ac: one; two", Note().run(ctx, args))

    def test_p278_noteclear_ac3_no_clear_keeps_the_old_ones(self):
        """AC3: with no clear an empty why or ac changes nothing."""
        ctx, args = self._noted()
        Note().run(ctx, {**args, "why": "", "ac": []})
        said = Note().run(ctx, args)
        self.assertIn("  old why: every step is proven before it is kept", said)
        self.assertIn("  old ac: a step with no test is refused", said)

    def test_p278_noteclear_ac4_clear_of_anything_else_is_refused(self):
        """AC4: a clear naming anything but why or ac is refused, naming the two."""
        ctx, args = self._noted()
        with self.assertRaises(ActionError) as caught:
            Note().run(ctx, {**args, "clear": ["does"]})
        self.assertIn("why or ac", str(caught.exception))

    def test_p256_backfill_sync_answer_lists_at_most_twenty_names_of_each_kind_and_reports_the_registry(self):
        """AC4: sync names at most 20 drafted features, then '(+N more)'; with registry true and none in the clone
        it says so."""
        ctx, context, clone = self.layered()
        for i in range(25):
            (clone / "src" / "plan" / f"mod{i:02d}.py").write_text("Z = 2\n")
        git(clone, "add", "-A")
        git(clone, "commit", "-q", "-m", "many")
        said = Sync().run(ctx, {"path": str(context), "repo": str(clone), "registry": True}).splitlines()
        self.assertEqual(len([x for x in said if x.startswith("  drafted: ")]), 20)
        self.assertIn("  (+6 more)", said)  # the 25 new files and ship.py, drafted by the first sync
        self.assertTrue(any(x.startswith("  registry: no registry .claude/project/behaviors.json at") for x in said))

    def test_p262_ledgerfill_ac4_sync_says_how_many_behaviours_came_from_the_file_and_the_ledger(self):
        """AC4: with registry true sync says the behaviours from the registry file and from the ledger (rows of the
        plans port, replayed: the latest entry per id)."""
        ctx, context, clone = self.layered()
        rows = [{"op": "add", "id": "p1.steps", "entry": json.dumps({"what": "old", "tests": ["tests/test_steps.py"]})},
                {"op": "add", "id": "p1.steps", "entry": json.dumps({"what": "a step ends", "tests": ["tests/test_steps.py"]})}]
        ctx.ports["plans"].rows = lambda sql, args=(): rows
        said = Sync().run(ctx, {"path": str(context), "repo": str(clone), "registry": True})
        self.assertIn("  behaviours: 0 from the registry file, 1 from the ledger", said)


if __name__ == "__main__":
    unittest.main()
