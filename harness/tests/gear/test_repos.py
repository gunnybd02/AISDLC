"""s1.repo.attach-asks (plan 169): a session attaches another repository only with the user's Allow. add_repo, by any
server name, is the rule action repo attach naming the repository and its access, and the rule repo.attach asks the
user; listing repositories and every other tool stay free."""
import unittest

from harness.gear.decide.arbiter import Decide
from harness.gear.translate.repos import RepoCalls
from harness.utils.contracts import Event
from harness.tests import CODE_DIR


JUDGE = Decide.load(CODE_DIR)


def found(tool, given=None, kind="PreToolUse"):
    """The findings of the real when rows for a call: RepoCalls, then the matcher."""
    actions = RepoCalls().translate(Event(kind, tool, given or {}, "s1")).get("rule_actions", [])
    return [(f.kind, f.detail) for f in JUDGE.matched(actions)]


class RepoCallsTest(unittest.TestCase):
    def test_add_repo_asks_the_user_naming_the_repository_and_its_access(self):
        for tool in ("mcp__claude-code-remote__add_repo", "mcp__caaed075-fab9-4852-ba97-a638e8eac9e4__add_repo"):
            with self.subTest(tool=tool):
                self.assertEqual(found(tool, {"owner": "gunnybd02", "repo": "aegis", "access": "push"}),
                                 [("repo.attach", "gunnybd02/aegis (push)")])
        self.assertEqual(found("mcp__claude-code-remote__add_repo", {"owner": "acme", "repo": "shop"}),
                         [("repo.attach", "acme/shop (read)")])  # read is the tool's default access
        rule = JUDGE.codes["repo.attach"]
        self.assertEqual(rule["verdict"], "ask")
        self.assertIn("approve", rule["why"])

    def test_other_tools_and_the_answer_after_the_call_are_free(self):
        self.assertEqual(found("mcp__claude-code-remote__list_repos", {"query": "aegis"}), [])
        self.assertEqual(found("mcp__claude-code-remote__register_repo_root", {"owner": "a", "repo": "b"}), [])
        self.assertEqual(found("Bash", {"command": "ls"}), [])
        self.assertEqual(found("Read", {"file_path": "/home/user/aegis/README.md"}), [])
        self.assertEqual(found("mcp__claude-code-remote__add_repo", {"owner": "a", "repo": "b"}, kind="PostToolUse"), [])
        self.assertEqual(found("add_repo", {"owner": "a", "repo": "b"}), [])  # not an MCP tool


if __name__ == "__main__":
    unittest.main()
