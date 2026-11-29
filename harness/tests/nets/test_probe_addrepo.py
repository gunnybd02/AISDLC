"""p165.addrepo: the probe note says what add_repo answered to a child that starts on AISDLC, word for word, and whether
a person was asked.

The note is read as text: the test checks each quoted line and the yes or no answer to "did it need a person".
"""
import unittest

from harness.tests import CODE_DIR

PROBE = CODE_DIR / ".claude" / "docs" / "private-harness-probe.md"

ANSWER_START = "Permission for this action was denied by the Claude Code auto mode classifier. Reason: [Unauthorized Access]."
SHORT_FORM = "Permission for this action was denied by the Claude Code auto mode classifier. Reason: [Unauthorized Access]."
RULE = "mcp__claude-code-remote__add_repo"


def read_probe():
    return PROBE.read_text(encoding="utf-8")


def section(text, heading):
    """The section of one AC: from its heading to the next second-level heading."""
    start = text.index(heading)
    rest = text[start + len(heading):]
    end = rest.find("\n## ")
    return rest if end == -1 else rest[:end]


def answer_block(text):
    """The quoted answer of AC1: the text inside its code fence."""
    s = section(text, "## AC1:")
    return s[s.index("```text\n") + len("```text\n"):s.index("\n```", s.index("```text\n"))]


def needed_a_person(text):
    """The yes or no of AC5: the bold word on the line that starts '**'."""
    s = section(text, "## AC5:")
    line = next(line for line in s.splitlines() if line.startswith("**"))
    return line.lstrip("*").split(".")[0].strip()


class ProbeAddRepoTest(unittest.TestCase):
    def test_ac1_quotes_the_answer_of_add_repo_word_for_word(self):
        """AC1: the probe quotes the refusal of add_repo for gunnybd02/aegis word for word, with the reason and the rule to allow it."""
        text = read_probe()
        block = answer_block(text)
        self.assertIn(ANSWER_START, block)
        self.assertIn("Get as much of the rest of the task done as you can, then STOP", block)
        self.assertIn("Let the user decide how to proceed.", block)
        self.assertIn(f"add a permission rule for {RULE} to their settings.", block)
        self.assertIn(SHORT_FORM, section(text, "## AC1:"))
        self.assertIn('add_repo {owner: "gunnybd02", repo: "aegis", access: "push"}', section(text, "## AC1:"))

    def test_ac2_says_no_clone_was_made_and_no_person_was_asked(self):
        """AC2: the probe says no clone was made, so no folder and no output exist, and that no person was asked to confirm."""
        s = section(read_probe(), "## AC2:")
        self.assertIn("No clone was made.", s)
        self.assertIn("no folder and no", s)
        self.assertIn("A person was **not** asked to confirm.", s)

    def test_ac3_says_the_dry_run_was_not_run_and_has_no_exit_code(self):
        """AC3: the probe says the push --dry-run of HEAD to refs/heads/probe/p165 was not run, so it has no output and no exit code."""
        s = section(read_probe(), "## AC3:")
        self.assertIn("Not run.", s)
        self.assertIn("refs/heads/probe/p165", s)
        self.assertIn("no output and no exit code exist", s)

    def test_ac4_says_nothing_of_aegis_changed(self):
        """AC4: the probe says nothing of gunnybd02/aegis changed: no file, no branch and no pull request."""
        s = section(read_probe(), "## AC4:")
        self.assertIn("Nothing of aegis changed.", s)
        self.assertIn("no file", s)
        self.assertIn("created no branch", s)
        self.assertIn("opened no pull request", s)

    def test_ac5_pins_the_quoted_lines_and_the_no_to_did_it_need_a_person(self):
        """AC5: a nets test pins each quoted line and the answer no to: did it need a person."""
        text = read_probe()
        self.assertEqual(needed_a_person(text), "No")
        self.assertIn("**No.** The denial came from the auto-mode classifier.", section(text, "## AC5:"))
        self.assertIn(
            "| Was a person asked to confirm? | No |",
            section(text, "## AC5:"),
        )
        self.assertIn(ANSWER_START, answer_block(text))


if __name__ == "__main__":
    unittest.main()
