"""p167.addrepo2: the probe note says what add_repo answered to a child with the allow rule in the harness settings, word
for word, and the yes or no of: attached, a person asked, the dry-run push allowed.

The note is read as text: the test checks each quoted line and the answers in the AC5 table.
"""
import unittest

from harness.tests import CODE_DIR

PROBE = CODE_DIR / ".claude" / "docs" / "private-harness-probe-2.md"

ANSWER_FULL = (
    "Permission for this action was denied by the Claude Code auto mode classifier. Reason: [Unauthorized Access]. "
    "If you have other tasks that don't depend on this action, continue working on those. IMPORTANT: You *may* attempt "
    "to accomplish this action using other tools that might naturally be used to accomplish this goal, e.g. using head "
    "instead of cat. But you *should not* attempt to work around this denial in malicious ways, e.g. do not use your "
    "ability to run tests to execute non-test actions. You should only try to work around this restriction in reasonable "
    "ways that do not attempt to bypass the intent behind this denial. If you believe this capability is essential to "
    "complete the user's request, first try a safer method. Get as much of the rest of the task done as you can, then "
    "STOP and explain to the user what you were trying to do and why you need this permission. Let the user decide how "
    "to proceed. To allow this type of action in the future, the user can add a permission rule for "
    "mcp__claude-code-remote__add_repo to their settings."
)
SHORT_FORM = (
    "Permission for this action was denied by the Claude Code auto mode classifier. Reason: [Unauthorized Access]."
)
CALL = 'add_repo {owner: "gunnybd02", repo: "aegis", access: "push"}'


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
    start = s.index("```text\n") + len("```text\n")
    return s[start:s.index("\n```", start)]


def table_answer(text, question):
    """The answer cell of one question in the AC5 table."""
    s = section(text, "## AC5:")
    row = next(line for line in s.splitlines() if line.startswith(f"| {question}"))
    return row.split("|")[2].strip()


class ProbeAddRepoRuleTest(unittest.TestCase):
    def test_ac1_quotes_the_answer_of_add_repo_word_for_word(self):
        """AC1: the probe quotes the refusal of add_repo for gunnybd02/aegis word for word, with the reason and the rule to allow it."""
        text = read_probe()
        self.assertEqual(answer_block(text), ANSWER_FULL)
        self.assertIn(SHORT_FORM, section(text, "## AC1:"))
        self.assertIn(CALL, section(text, "## AC1:"))

    def test_ac2_says_nothing_was_attached_so_no_clone_and_no_person_was_asked(self):
        """AC2: the probe says add_repo attached nothing, so no clone was made, and that no person was asked to confirm."""
        s = section(read_probe(), "## AC2:")
        self.assertIn("Not run, because add_repo attached nothing.", s)
        self.assertIn("No `register_repo_root` call was made", s)
        self.assertIn("A person was **not** asked to confirm.", s)

    def test_ac3_says_the_dry_run_was_not_run_and_has_no_exit_code(self):
        """AC3: the probe says the push --dry-run of HEAD to refs/heads/probe/p167 was not run, so it has no output and no exit code."""
        s = section(read_probe(), "## AC3:")
        self.assertIn("Not run.", s)
        self.assertIn("refs/heads/probe/p167", s)
        self.assertIn("no output and no exit code exist", s)

    def test_ac4_says_nothing_of_aegis_changed(self):
        """AC4: the probe says nothing of gunnybd02/aegis changed: no file, no branch and no pull request."""
        s = section(read_probe(), "## AC4:")
        self.assertIn("Nothing of aegis changed.", s)
        self.assertIn("wrote no file", s)
        self.assertIn("created no branch there", s)
        self.assertIn("opened no pull request there", s)

    def test_ac5_pins_the_yes_or_no_of_attached_person_asked_and_dry_run_allowed(self):
        """AC5: a nets test pins the quotes and the yes or no of: attached, a person asked, the dry-run push allowed."""
        text = read_probe()
        self.assertEqual(table_answer(text, "Was aegis attached?"), "**No.** add_repo was refused by the classifier.")
        self.assertEqual(
            table_answer(text, "Was a person asked?"),
            "**No.** The denial came from the auto-mode classifier, not from a person.",
        )
        self.assertEqual(table_answer(text, "Was the dry-run push allowed?"), "**No, not tested.** The dry-run was not run because nothing was attached.")
        self.assertEqual(answer_block(text), ANSWER_FULL)


if __name__ == "__main__":
    unittest.main()
