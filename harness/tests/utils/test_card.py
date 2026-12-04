"""The gate flag of a card (plan 133, issue #291): gate is true or false, false when not named. A card that names
acTests, the old locked-test way, is refused (plan 140)."""
import unittest

from pathlib import Path
from unittest import mock

from harness.assemble.engine.ports import GitView, LedgerPort
from harness.tests import tree
from harness.tests.e2e import copy_tree, git_repo
from harness.tests.gear.test_agent import detect
from harness.tests.utils.test_work import ALLOW, PR, git
from harness.tests.utils.watching import bound
from harness.utils.contracts import Event
from harness.utils.orchestra import brief, card, work
from harness.utils.plan import home as homes

GOOD = {"name": "echo", "unit": "home", "goal": "Add echo(text, times)",
        "ac": ["echo('ab', 3) returns 'ababab'"], "change": ["play/echo.py"]}
DOCS = {**GOOD, "name": "docs", "goal": "Write a docs entry", "ac": ["the entry names the change"],
        "change": ["harness/a.py"]}


def faults(**over):
    return card.card_problems([{**DOCS, **over}])


class FeaturesTest(unittest.TestCase):
    def test_s2_orchestra_card_features_a_card_names_at_most_eight_features_of_the_map(self):
        """s2.orchestra.card-features: features is kept as a list of names, each once and on one line; more than 8, a
        value that is no text, an empty name or a long one is refused; no features is fine."""
        cleaned = card.clean_card({**GOOD, "features": ["plan.steps", " plan.steps ", "where\nnow"]})
        self.assertEqual(cleaned["features"], ["plan.steps", "where now"])
        self.assertEqual(card.card_problems([cleaned]), [])
        self.assertEqual(faults(), [])
        for bad in ([f"f{n}" for n in range(9)], [3], [""], ["x" * 121], "plan.steps"):
            found = faults(features=bad)
            self.assertEqual(len(found), 1, bad)
            self.assertIn("docs: features is at most 8 names of the map", found[0])


class GateTest(unittest.TestCase):
    def test_ac1_gate_is_true_or_false_and_nothing_else(self):
        """p133.gatecard.ac1: AC1: a card may hold gate: true or false (false when not named), any other value is
        refused when the plan is presented."""
        for ok in ({}, {"gate": True}, {"gate": False}):
            with self.subTest(ok=ok):
                self.assertEqual(card.card_problems([{**GOOD, **ok}]), [])
        self.assertFalse(card.gate_of(GOOD))
        self.assertFalse(card.gate_of({**GOOD, "gate": False}))
        self.assertTrue(card.gate_of({**GOOD, "gate": True}))
        for bad in ("true", 1, None, []):
            with self.subTest(bad=bad):
                self.assertEqual(card.card_problems([{**GOOD, "gate": bad}]),
                                 ["echo: gate is true or false (false when not named)"])


class NoAcTestsTest(unittest.TestCase):
    def test_a_card_that_names_actests_is_refused_with_the_way_now(self):
        """s1.card.no-actests (plan 140): a card that names acTests (the old locked-test way) is refused, and the reason
        says the way now; a card with no acTests, or an empty list, passes."""
        for none in ({}, {"acTests": []}):
            with self.subTest(none=none):
                self.assertEqual(card.card_problems([{**GOOD, **none}]), [])
        for named in (["play/test_echo_ac.py"], ["play/test_echo.py", "play/test_more_ac.py"]):
            with self.subTest(named=named):
                (why,) = card.card_problems([{**GOOD, "acTests": named}])
                self.assertTrue(why.startswith("echo: acTests (tests the parent writes and locks) is the old way"))
                for part in ("is refused", "the child writes its tests and names one for each AC", "drop acTests"):
                    self.assertIn(part, why)


class CardPathsTest(unittest.TestCase):
    """Agent paths in a card's change list (plan 157, issue #350)."""

    def test_ac1_only_claude_docs_is_allowed_under_claude(self):
        """p157.harnesskids.ac1: AC1: a card's change may name .claude/ paths only under .claude/docs/, any other is
        refused at plan_present with why."""
        self.assertEqual(faults(change=[".claude/docs/x.md"], gate=True), [])
        for bad in (".claude/rules/x.md", ".claude/settings.json", ".claude/harness/a.py", ".claude/hooks/h.py"):
            with self.subTest(bad=bad):
                (why,) = faults(change=[bad], gate=True)
                self.assertIn(f"change {bad} is an agent file", why)
                self.assertIn(".claude/docs/", why)

    def test_ac2_the_users_own_files_are_refused(self):
        """p157.harnesskids.ac2: AC2: also refused in change: CLAUDE.md, CLAUDE.local.md, .mcp.json, AGENTS.md and
        anchor.py, which stay the user's word."""
        for bad in ("CLAUDE.md", "CLAUDE.local.md", ".mcp.json", "AGENTS.md", "anchor.py", "sub/CLAUDE.md"):
            with self.subTest(bad=bad):
                (why,) = faults(change=[bad], gate=True)
                self.assertIn("stays the user's word", why)

    def test_ac3_a_docs_change_needs_a_gate_card(self):
        """p157.harnesskids.ac3: AC3: a card that changes a .claude/docs/ path must be a gate card: without gate true it
        is refused, so the parent reads it."""
        for gate in ({}, {"gate": False}):
            with self.subTest(gate=gate):
                (why,) = faults(change=[".claude/docs/x.md"], **gate)
                self.assertIn("must be a gate card (gate: true)", why)
        self.assertEqual(faults(change=[".claude/docs/x.md", "harness/a.py"], gate=True), [])

    def test_ac4_a_docs_child_works_in_the_home_clone_and_its_commit_passes(self):
        """p157.harnesskids.ac4: AC4: a test shows such a child moved to its home's clone by take, its commit of a
        .claude/docs/ file passing the commit gate."""
        port = LedgerPort(copy_tree(self))
        bare = tree(self, {}) / "o" / "harness.git"
        bare.mkdir(parents=True)
        git(bare, "init", "-q", "--bare")
        home, checkout = (git_repo(self, {".claude/docs/a.md": "x\n"}) for _ in range(2))
        for clone in (home, checkout):
            git(clone, "remote", "add", "origin", str(bare))
        docs = {**DOCS, "change": [".claude/docs/a.md"], "gate": True}
        self.assertEqual(card.card_problems([docs]), [])
        bound(port, Event("UserPromptSubmit", "", {"prompt": brief.brief(7, "pd-x", docs, "session_p1", rounds=3,
                                                                         pr=PR)}, "d1", str(checkout)), {}, ALLOW)
        with mock.patch.dict("os.environ", {homes.HOME_ENV: str(home / ".claude")}):
            work.take(port, "d1", str(checkout))
        plan = port.approved("d1")
        self.assertEqual(Path(plan["root"]).resolve(), home.resolve())
        facts = {"commit_repo": plan["root"], "commit_files": [".claude/docs/a.md"],
                 "git_view": GitView(home / ".claude", ("main",))}
        self.assertEqual(detect(Event("PreToolUse"), facts), [])
        refused = detect(Event("PreToolUse"), {**facts, "commit_repo": str(checkout)})
        self.assertEqual([f.kind for f in refused], ["commit.agent_files"])

    def test_ac5_the_skill_and_05b_say_it(self):
        """p157.harnesskids.ac5: AC5: the orchestrate skill says what a harness card may name, 05b gets a dated entry,
        written and committed by this child."""
        root = Path(__file__).parents[3]
        skill = (root / "harness/mcp/skill_docs/orchestrate/SKILL.md").read_text(encoding="utf-8")
        for word in (".claude/docs/", "gate: true", "CLAUDE.md"):
            self.assertIn(word, skill)
        doc = (root / ".claude/docs/05b-orchestra-cloud.md").read_text(encoding="utf-8")
        self.assertIn("2026-11-28 (plan 157", doc)

    def test_ac6_read_and_tests_are_not_narrowed_and_harness_cards_work(self):
        """p157.harnesskids.ac6: AC6: read and tests paths are not narrowed, a card of harness/ files only works as
        before, each file at most 400 lines."""
        self.assertEqual(faults(read=[".claude/rules/x.md", "CLAUDE.md"], tests=["harness/tests/test_a.py"]), [])
        self.assertEqual(faults(change=["harness/a.py", "harness/b.py"]), [])
        for path in ("harness/utils/orchestra/card.py", "harness/tests/utils/test_card.py"):
            with self.subTest(path=path):
                lines = (Path(__file__).parents[3] / path).read_text(encoding="utf-8").count("\n")
                self.assertLessEqual(lines, 400)


if __name__ == "__main__":
    unittest.main()
