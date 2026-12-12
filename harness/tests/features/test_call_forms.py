"""The way the documents write a call: CLAUDE.md, .env.example and the documents of .claude/docs (handover.md is frozen
history and keeps its words) hold no call of the older form: run, guide or find with a block, a name and a mode."""
import re
import unittest

from harness.tests import CODE_DIR

OLD = re.compile(r"""\b(?:run\(\s*["']\w+["']\s*,\s*["']\w+["']|guide\(\s*["'][\w<>-]+["']\s*,\s*["'](?:skills|mcp)["'])""")
FROZEN = "handover.md"


def documents() -> list:
    """The documents that must speak the code form."""
    docs = [CODE_DIR / "CLAUDE.md", CODE_DIR / ".env.example"]
    return docs + [p for p in sorted((CODE_DIR / ".claude" / "docs").glob("*.md")) if p.name != FROZEN]


class DocumentsCodeFormTest(unittest.TestCase):
    def test_s8_docs_code_form_no_document_but_the_frozen_one_holds_a_call_of_the_older_form(self):
        """s8.docs-code-form: CLAUDE.md, .env.example and the documents of .claude/docs hold no run(...) or guide(...)
        call of the older form."""
        found = {p.name: OLD.findall(p.read_text(encoding="utf-8")) for p in documents()}
        self.assertEqual({name: calls for name, calls in found.items() if calls}, {})

    def test_s8_docs_code_form_the_documents_named_are_there(self):
        """s8.docs-code-form: the check reads CLAUDE.md, .env.example and more than ten documents."""
        names = [p.name for p in documents()]
        self.assertTrue("CLAUDE.md" in names and "setup.md" in names)
        self.assertTrue(FROZEN not in names)
        self.assertGreater(len(names), 10)


if __name__ == "__main__":
    unittest.main()
