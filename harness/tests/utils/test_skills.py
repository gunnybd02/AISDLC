"""Skills (utils/plan/skills.py): one table of the skills each kind of work needs. plan_present and a child's take are
refused until each skill of the table is loaded in the session's current epoch, naming each guide call; every load
route counts, a new epoch asks again, and no other action is refused by the table."""
import re
import unittest
from pathlib import Path
from unittest import mock

from harness.assemble.engine.ports import LedgerPort
from harness.assemble.engine.runner import Act
from harness.mcp.actions import orchestra
from harness.utils.contracts import Event, Verdict
from harness.utils.ledger import activity
from harness.utils.orchestra import brief
from harness.utils.plan import desk, home, skills
from harness.tests import tree
from harness.tests.e2e import copy_tree
from harness.tests.mcp import caller
from harness.tests.utils.test_work import ALLOW, CARD, PR

PLAN = {"title": "Add a greeting", "what": ["say hello"], "files": ["hello.py"], "tests": ["test_hello.py"]}
OVERVIEW = {"problem": ["p"], "need": ["n"], "how": ["h"], "accept": ["a"]}


def load(port, sid, skill, via="guide"):
    """Keep a load of a skill by the session, as the recorder does."""
    port.write(lambda con, rec: activity.skill_load(con, sid, skill, via))


class TableTest(unittest.TestCase):
    def test_the_table_names_the_skills_of_each_kind_of_work(self):
        """p161.skilltable.ac1: every plan work, the harness's own repository harness-dev, children orchestrate."""
        self.assertEqual(skills.needed(), ["work"])
        self.assertEqual(skills.needed(harness=True), ["work", "harness-dev"])
        self.assertEqual(skills.needed(children=True), ["work", "orchestrate"])
        self.assertEqual(skills.needed(True, True), ["work", "harness-dev", "orchestrate"])
        self.assertEqual(skills.TABLE, {"plan": ("work",), "harness": ("harness-dev",), "children": ("orchestrate",)})

    def test_the_harness_is_known_by_its_skill_library(self):
        self.assertTrue(home.is_harness(str(copy_tree(self))))
        self.assertFalse(home.is_harness(str(tree(self, {"a.py": "X = 1\n"}))))
        self.assertFalse(home.is_harness(None))

    def test_the_docstring_of_clone_of_names_its_order(self):
        """p161.skilltable.ac6: the current folder's clone first, then the home's, then the subfolders."""
        doc = " ".join((home.clone_of.__doc__ or "").split())
        self.assertLess(doc.index("current folder's clone first"), doc.index("harness home's clone"))
        self.assertLess(doc.index("harness home's clone"), doc.index("direct subfolders"))


    def test_the_refused_skill_names_the_refusal_and_each_changed_file_is_short(self):
        """p161.skilltable.ac6: the refused skill names the new refusal; each changed file stays at most 400 lines."""
        top = Path(__file__).resolve().parents[3]
        refused = (top / "harness" / "mcp" / "skill_docs" / "refused" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("read the skills of this work before you", refused)
        for name in ("utils/plan/skills.py", "mcp/actions/plan.py", "mcp/actions/orchestra.py", "utils/plan/home.py",
                     "mcp/skill_docs/refused/SKILL.md", "tests/utils/test_skills.py"):
            lines = (top / "harness" / name).read_text(encoding="utf-8").count("\n")
            self.assertLessEqual(lines, 400, name)


class PresentTest(unittest.TestCase):
    def setUp(self):
        self.root = copy_tree(self)
        self.port = LedgerPort(self.root)
        self.port.touch_session("s1")
        self.run = caller(self.root, read=False)
        patch = mock.patch.object(skills, "docs_of", return_value=[])  # the table alone: no documents asked
        patch.start()
        self.addCleanup(patch.stop)

    def present(self, **more):
        return self.run("plan", "plan_present", plan={**PLAN, "overview": OVERVIEW, **more})

    def test_plan_present_is_refused_until_the_skills_are_loaded_in_this_epoch(self):
        """p161.skilltable.ac2, p161.skilltable.ac4: the refusal names each guide call; any route counts; a new epoch
        asks again."""
        with mock.patch.object(home, "is_harness", return_value=True):
            out = self.present()
            self.assertTrue(out.is_error)
            self.assertIn('guide("work", "skills")', out.text)
            self.assertIn('guide("harness-dev", "skills")', out.text)
            load(self.port, "s1", "work", "tool")  # the Skill tool
            out = self.present()
            self.assertIn('guide("harness-dev", "skills")', out.text)
            self.assertNotIn('guide("work"', out.text)
            load(self.port, "s1", "harness-dev", "read")  # a Read of its SKILL.md
            self.assertFalse(self.present().is_error)
            self.port.write(lambda con, rec: activity.epoch_up(con, "s1"))  # a compaction
            again = self.present()
            self.assertTrue(again.is_error)
            self.assertIn('guide("work", "skills")', again.text)

    def test_children_need_orchestrate_and_a_plain_plan_only_work(self):
        """p161.skilltable.ac1: a plan in another repository needs work; with children, orchestrate too."""
        card = {"name": "a", "unit": "home", "goal": "A goal to reach", "ac": ["a visible case"], "change": ["a.py"]}
        load(self.port, "s1", "work")
        with mock.patch.object(home, "is_harness", return_value=False):
            self.assertFalse(self.present().is_error)
            with mock.patch.object(desk, "check", return_value=[]):  # the full plan's other items are not the point
                out = self.present(children=[card])
            self.assertTrue(out.is_error)
            self.assertIn('guide("orchestrate", "skills")', out.text)
            self.assertNotIn('guide("work"', out.text)

    def test_other_actions_are_not_refused_by_the_table(self):
        """p161.skilltable.ac5: plan_status, plan_show and plan_drop of a plan answer with no skill loaded; so does
        plan_revise (it reads no table)."""
        for name in skills.needed(True):  # this tree is the harness's own
            load(self.port, "s1", name)
        text = self.present().text
        plan_id = re.search(r"plan (pd-[0-9a-z]+-[0-9a-f]{6}) rev", text).group(1)
        self.port.write(lambda con, rec: activity.epoch_up(con, "s1"))  # nothing is loaded now
        for name, args in (("plan_status", {}), ("plan_show", {}), ("plan_revise", {
                "plan": plan_id, "changes": {"what": ["say hi"]}}), ("plan_drop", {})):
            with self.subTest(name=name):
                self.assertFalse(self.run("plan", name, **args).is_error, name)


class TakeTest(unittest.TestCase):
    def setUp(self):
        self.port = LedgerPort(copy_tree(self))
        self.repo = tree(self, {"a.py": "X = 1\n"})
        prompt = brief.brief(7, "pd-x", CARD, "session_p1", rounds=3, pr=PR)
        Act(self.port).run(Event("UserPromptSubmit", "", {"prompt": prompt}, "c1", str(self.repo)), {}, Verdict("allow"))

    def refusal(self, harness):
        with mock.patch.object(home, "is_harness", return_value=harness), \
                mock.patch.object(orchestra, "top", return_value=str(self.repo)):  # a folder with no documents
            return orchestra.unread_skills(self.port, "c1")

    def test_a_childs_take_is_refused_the_same_way(self):
        """p161.skilltable.ac3: work, and harness-dev when its card works in the harness's own repository; a session
        that is no child is not asked."""
        self.assertIn('guide("work", "skills")', self.refusal(False))
        self.assertNotIn("harness-dev", self.refusal(False))
        self.assertIn('guide("harness-dev", "skills")', self.refusal(True))
        load(self.port, "c1", "work")
        self.assertEqual(self.refusal(False), "")
        self.assertIn('guide("harness-dev", "skills")', self.refusal(True))
        load(self.port, "c1", "harness-dev", "slash")
        self.assertEqual(self.refusal(True), "")
        self.assertEqual(orchestra.unread_skills(self.port, "nobody"), "")
        self.port.write(lambda con, rec: activity.epoch_up(con, "c1"))
        self.assertIn('guide("work", "skills")', self.refusal(False))


def doc_event(path, sid="s1", tool="Read"):
    """The hook call after a Read of a file."""
    return Event("PostToolUse", tool, {"file_path": str(path)}, sid, "")


def docs_root(test, **files):
    """A repository root holding the given documents."""
    return tree(test, {name: f"# {name}\n" for name in files})


class DocsTest(unittest.TestCase):
    def setUp(self):
        self.base = copy_tree(self)
        self.port = LedgerPort(self.base)
        self.port.touch_session("s1")

    def read(self, path, sid="s1"):
        """Keep a Read of a path as the recorder does."""
        found = activity.skill_seen(doc_event(path, sid), [])
        self.assertIsNotNone(found)
        self.port.write(lambda con, rec: activity.skill_load(con, sid, *found))

    def test_a_read_of_claude_md_or_agents_md_is_kept_in_the_current_epoch(self):
        """p162.repodocs.ac1: a Read of a CLAUDE.md or AGENTS.md is a load of that file in the epoch."""
        root = docs_root(self, **{"CLAUDE.md": 1, "AGENTS.md": 1})
        self.assertIsNone(activity.skill_seen(doc_event(root / "README.md"), []))
        self.assertIsNone(activity.skill_seen(doc_event(root / "CLAUDE.md", tool="Edit"), []))
        self.read(root / "CLAUDE.md")
        self.assertIn(activity.DOC + str((root / "CLAUDE.md").resolve()), skills.loaded(self.port, "s1"))
        self.assertNotIn(activity.DOC + str((root / "AGENTS.md").resolve()), skills.loaded(self.port, "s1"))
        self.port.write(lambda con, rec: activity.epoch_up(con, "s1"))
        self.assertEqual(skills.loaded(self.port, "s1"), set())

    def test_plan_present_is_refused_until_the_root_documents_are_read(self):
        """p162.repodocs.ac2: each of CLAUDE.md and AGENTS.md at the plan's root, when present, is read first."""
        root = docs_root(self, **{"CLAUDE.md": 1, "AGENTS.md": 1})
        load(self.port, "s1", "work")
        with mock.patch.object(home, "is_harness", return_value=False), \
                mock.patch("harness.mcp.actions.plan.root_of", return_value=str(root)):
            run = caller(self.base, read=False)
            out = run("plan", "plan_present", plan={**PLAN, "overview": OVERVIEW})
            self.assertTrue(out.is_error)
            self.assertIn(str((root / "CLAUDE.md").resolve()), out.text)
            self.read(root / "CLAUDE.md")
            out = run("plan", "plan_present", plan={**PLAN, "overview": OVERVIEW})
            self.assertIn(str((root / "AGENTS.md").resolve()), out.text)
            self.assertNotIn(str((root / "CLAUDE.md").resolve()), out.text)
            self.read(root / "AGENTS.md")
            self.assertFalse(run("plan", "plan_present", plan={**PLAN, "overview": OVERVIEW}).is_error)

    def test_a_childs_take_is_refused_for_the_documents_naming_a_read_of_each(self):
        """p162.repodocs.ac3: a child's take is refused the same way at its repository's root."""
        root = docs_root(self, **{"CLAUDE.md": 1, "AGENTS.md": 1})
        prompt = brief.brief(7, "pd-x", CARD, "session_p1", rounds=3, pr=PR)
        Act(self.port).run(Event("UserPromptSubmit", "", {"prompt": prompt}, "c1", str(root)), {}, Verdict("allow"))
        load(self.port, "c1", "work")
        with mock.patch.object(home, "is_harness", return_value=False), mock.patch.object(orchestra, "top",
                                                                                          return_value=str(root)):
            out = orchestra.unread_skills(self.port, "c1")
            self.assertIn("Read " + str((root / "CLAUDE.md").resolve()), out)
            self.assertIn("Read " + str((root / "AGENTS.md").resolve()), out)
            self.read(root / "CLAUDE.md", "c1")
            self.read(root / "AGENTS.md", "c1")
            self.assertEqual(orchestra.unread_skills(self.port, "c1"), "")

    def test_no_documents_ask_nothing_and_an_old_epoch_or_another_clone_does_not_count(self):
        """p162.repodocs.ac4: a root with neither file asks nothing; an earlier epoch or another clone's file fails."""
        bare, mine, other = docs_root(self), docs_root(self, **{"CLAUDE.md": 1}), docs_root(self, **{"CLAUDE.md": 1})
        load(self.port, "s1", "work")
        self.assertEqual(skills.refusal(self.port, "s1", ["work"], "x", str(bare)), "")
        self.read(other / "CLAUDE.md")  # another clone's file
        self.assertIn("Read", skills.refusal(self.port, "s1", ["work"], "x", str(mine)))
        self.read(mine / "CLAUDE.md")
        self.assertEqual(skills.refusal(self.port, "s1", ["work"], "x", str(mine)), "")
        self.port.write(lambda con, rec: activity.epoch_up(con, "s1"))  # an earlier epoch
        load(self.port, "s1", "work")
        self.assertIn("Read", skills.refusal(self.port, "s1", ["work"], "x", str(mine)))

    def test_one_refusal_names_the_skills_and_the_documents_and_the_skills_say_it(self):
        """p162.repodocs.ac5: one message names both; the refused and work skills describe it."""
        root = docs_root(self, **{"AGENTS.md": 1})
        out = skills.refusal(self.port, "s1", ["work"], "present a plan", str(root))
        self.assertIn('guide("work", "skills")', out)
        self.assertIn("Read " + str((root / "AGENTS.md").resolve()), out)
        self.assertIn("skills and documents", out)
        top = Path(__file__).resolve().parents[3] / "harness" / "mcp" / "skill_docs"
        for name in ("refused", "work"):
            text = (top / name / "SKILL.md").read_text(encoding="utf-8")
            self.assertIn("AGENTS.md", text, name)

    def test_each_changed_file_stays_short(self):
        """p162.repodocs.ac6: each changed file stays at most 400 lines (the plan 161 table tests still run above)."""
        top = Path(__file__).resolve().parents[3] / "harness"
        for name in ("utils/ledger/activity.py", "utils/plan/skills.py", "mcp/actions/plan.py",
                     "mcp/actions/orchestra.py", "mcp/skill_docs/refused/SKILL.md", "mcp/skill_docs/work/SKILL.md",
                     "tests/utils/test_skills.py"):
            self.assertLessEqual((top / name).read_text(encoding="utf-8").count("\n"), 400, name)
