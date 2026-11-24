"""h19.commit-guards: agent files never go into a unit's commit (the home's are its own code); a rule, a memory file or
the behaviour registry is never written by a tool, each refused with its door."""
import unittest

from harness.assemble.engine.ports import GitView
from harness.gear.decide.arbiter import Decide
from harness.gear.translate.agent import AgentPlaces
from harness.gear.translate.place import Places
from harness.utils.contracts import Event
from harness.tests import CODE_DIR, tree
from harness.tests.e2e import git_repo



JUDGE = Decide.load(CODE_DIR)


def detect(event, facts):
    """The findings of the real when rows: AgentPlaces, then the matcher."""
    return JUDGE.matched(AgentPlaces().translate(event, facts).get("rule_actions", []))

class AgentTest(unittest.TestCase):
    def test_agent_files_never_go_into_a_unit_commit(self):
        unit = git_repo(self, {"a.py": ""})
        view = GitView(git_repo(self, {"x": ""}) / ".claude", ("main",))
        facts = {"commit_repo": str(unit), "commit_files": ["a.py", ".claude/settings.json", "CLAUDE.md"], "git_view": view}
        self.assertEqual([(f.kind, f.detail) for f in detect(Event("PreToolUse"), facts)],
                         [("commit.agent_files", ".claude/settings.json, CLAUDE.md")])
        home = {**facts, "git_view": GitView(unit / ".claude", ("main",))}
        self.assertEqual(detect(Event("PreToolUse"), home), [])  # the home commits its own harness
        self.assertEqual(JUDGE.codes["commit.agent_files"]["verdict"], "refuse")

    def test_rules_memory_and_registry_files_name_their_door(self):
        rules = JUDGE.codes
        for path, kind, door in (("/r/.claude/rules/style.md", "agent.rules", "skill"),
                                 ("/home/u/.claude/projects/p/memory/notes.md", "agent.memory", "note"),
                                 ("/r/.claude/project/behaviors.json", "agent.registry", "add test")):
            with self.subTest(kind=kind):
                event = Event("PreToolUse", "Write", {"file_path": path}, "s1", "/r")
                self.assertEqual([f.kind for f in detect(event, Places().translate(event))], [kind])
                self.assertEqual(rules[kind]["verdict"], "refuse")
                self.assertIn(door, rules[kind]["why"])
        event = Event("PreToolUse", "Write", {"file_path": "/r/.claude/harness/x.py"}, "s1", "/r")
        self.assertEqual(detect(event, Places().translate(event)), [])

    def test_the_anchors_of_the_release_are_written_only_with_the_users_word(self):
        rules = JUDGE.codes
        for path in ("/r/.claude/entry/boot.py", "/r/.claude/settings.json", "/r/.mcp.json"):
            with self.subTest(path=path):
                event = Event("PreToolUse", "Write", {"file_path": path}, "s1", "/r")
                found = detect(event, Places().translate(event))
                self.assertEqual([f.kind for f in found], ["agent.anchor"])
                self.assertEqual(JUDGE.decide(found).decision, "ask")  # s1.anchor.ask: the user is asked, not refused
        self.assertEqual(rules["agent.anchor"]["verdict"], "ask")
        self.assertIn("asks you", rules["agent.anchor"]["why"])
        self.assertIn("live publish", rules["agent.anchor"]["why"])
        event = Event("PreToolUse", "Write", {"file_path": "/r/.claude/entry/hook.py"}, "s1", "/r")
        self.assertEqual(detect(event, Places().translate(event)), [])  # the gates judge it; publish ships it
        core = tree(self, {".claude/harness/__init__.py": "", "src/anchor.py": ""})
        rooted = tree(self, {"harness/__init__.py": "", ".claude/project/x.json": "{}", "src/harness/a.py": ""})
        for path, kinds in ((core / "anchor.py", ["agent.anchor"]), (core / "src" / "anchor.py", []),
                            (rooted / "anchor.py", ["agent.anchor"]), (rooted / "src" / "anchor.py", [])):
            with self.subTest(path=path):  # s3.rules.both: only the anchor beside a harness, in either layout
                event = Event("PreToolUse", "Write", {"file_path": str(path)}, "s1", str(core))
                self.assertEqual([f.kind for f in detect(event, Places().translate(event))], kinds)

    def test_a_session_never_runs_the_session_start_itself(self):
        rules = JUDGE.codes
        boot = "/root/.harness/.claude/entry/boot.py"
        for line in (f"python3 {boot} session_start", f'echo {{}} | python3 "{boot}" session_start',
                     "python3 /root/.harness/anchor.py session_start",
                     "python3 /root/.harness/.claude/harness/entry/session_start.py",
                     "python3 /root/.harness/harness/entry/session_start.py",
                     "python3 /root/.harness/.claude/entry/session_start.py"):
            with self.subTest(line=line):
                event = Event("PreToolUse", "Bash", {"command": line}, "s1", "/r")
                self.assertEqual([f.kind for f in detect(event, Places().translate(event))],
                                 ["agent.session_start"])
        for line in (f"python3 {boot} cli live update", "python3 /root/.harness/anchor.py cli live update",
                     "python3 session_start.py", "echo session_start"):
            with self.subTest(line=line):
                event = Event("PreToolUse", "Bash", {"command": line}, "s1", "/r")
                self.assertEqual(detect(event, Places().translate(event)), [])
        self.assertEqual(rules["agent.session_start"]["verdict"], "refuse")
        self.assertIn("live update", rules["agent.session_start"]["why"])


if __name__ == "__main__":
    unittest.main()
