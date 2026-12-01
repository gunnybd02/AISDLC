"""The handover tests of plans 212 to 214: the resume mode in the skills, the map and the handover."""
import unittest

from harness.tests.nets.test_handover import HANDOVER, read_handover, what_comes_next


def flat(path):
    return " ".join(path.read_text(encoding="utf-8").split())


class HandoverResumeTest(unittest.TestCase):
    def test_s5_docs_resume_mode(self):
        """s5.docs.resume-mode: the work and store skills name sessions.resume and sessions.rule, and the handover has
        this plan's row."""
        skills = HANDOVER.parent.parent.parent / "harness" / "mcp" / "skill_docs"
        work = flat(skills / "work" / "SKILL.md")
        for part in ('run("sessions", "resume", {})', 'run("sessions", "rule", {"text": "..."})',
                     "Only when the user asks to load, resume or continue an old session",
                     "Takeover of the old session's open plan is not built yet"):
            with self.subTest(part=part):
                self.assertIn(part, work)
        store = flat(skills / "store" / "SKILL.md")
        self.assertIn("each such turn ends with one copy, which holds that turn's final reply", store)
        self.assertIn("the newest copy alone is enough for `sessions.resume`", store)
        map_ = flat(HANDOVER.parent / "map.md")
        self.assertIn("Resume mode (plan 212)", map_)
        self.assertIn("then takeover of an old session's open plan", map_)
        text = read_handover()
        row = text[text.index("| #395 | Plan 212"):].split("\n")[0]
        for part in ("final replies only, only when asked, takeover after their Approve", "`pl_replies`",
                     "`export.RESUME_SET`", "`sessions.rule`", "`sessions.resume`", "Takeover is the next plan"):
            with self.subTest(part=part):
                self.assertIn(part, row)
        self.assertIn("the resume mode (plan 212, row #395)", " ".join(what_comes_next(text).split()))

    def test_s3_docs_resume_fixes(self):
        """s3.docs.resume-fixes (plan 213): the handover has this plan's row with both fixes."""
        text = read_handover()
        row = text[text.index("| #396 | Plan 213"):].split("\n")[0]
        for part in ("`activity.from_others` now marks both", "the brief skips the old rows by their text",
                     "`replies.read_session` reads only the newest-modified transcript"):
            with self.subTest(part=part):
                self.assertIn(part, row)
        self.assertIn("plan 213 fixed the two faults its live checks found (row #396);",
                      " ".join(what_comes_next(text).split()))

    def test_s7_docs_session_index(self):
        """s7.docs.session-index (plan 214): the skills name sessions.csv and resume by name, the map names it, and the
        handover has this plan's row."""
        skills = HANDOVER.parent.parent.parent / "harness" / "mcp" / "skill_docs"
        work = flat(skills / "work" / "SKILL.md")
        for part in ('`run("sessions", "resume", {"name": "<its name>"})`', "never the platform's session list",
                     "four Drive calls at most", "ask the user which one, never guess"):
            with self.subTest(part=part):
                self.assertIn(part, work)
        store = flat(skills / "store" / "SKILL.md")
        for part in ("## The sessions index (sessions.csv, plan 214)", "children are `<title>_child1..N`",
                     "each change adds a new `sessions.csv`; the newest counts", "session_<id>/",
                     "the harness's clone in `~/.harness` is `AISDLC`"):
            with self.subTest(part=part):
                self.assertIn(part, store)
        self.assertIn("`sessions.resume {name}` loads a named session", flat(HANDOVER.parent / "map.md"))
        text = read_handover()
        row = text[text.index("| #397 | Plan 214"):].split("\n")[0]
        for part in ("`sessions.csv`", "`sessions.resume {name}`", "`<project>/sessions/<platform id>/`",
                     "Sonnet 5 refused the turn-end upload as data theft", "with no store-wide search"):
            with self.subTest(part=part):
                self.assertIn(part, row)
        self.assertIn("plan 214 loads a session by name from the sessions index `sessions.csv` (row #397);",
                      " ".join(what_comes_next(text).split()))

    def test_s3_docs_index_fixes(self):
        """s3.docs.index-fixes (plan 215): the handover has this plan's row with both fixes."""
        text = read_handover()
        row = text[text.index("| #398 | Plan 215"):].split("\n")[0]
        for part in ("`index.written` now also keeps the new file as the newest index shown", "`USER_STORE`",
                     "a guard in `test_store` checks no file", "The repository's history still holds the old ids"):
            with self.subTest(part=part):
                self.assertIn(part, row)
        self.assertIn("plan 215 lets a session find the index it just wrote and took the real Drive ids out of the "
                      "tests (row #398);", " ".join(what_comes_next(text).split()))

    def test_s3_docs_folder_fix(self):
        """s3.docs.folder-fix (plan 216): the handover has this plan's row; the store skill says the oldest same-name
        folder counts."""
        store = flat(HANDOVER.parent.parent.parent / "harness" / "mcp" / "skill_docs" / "store" / "SKILL.md")
        self.assertIn("the oldest counts (plan 216)", store)
        text = read_handover()
        row = text[text.index("| #399 | Plan 216"):].split("\n")[0]
        for part in ("Drive's `title =` matches words", "keeps, of same-name folders, the oldest (createdTime)",
                     "`text/csv` files only, up to 10", "The second folder stays"):
            with self.subTest(part=part):
                self.assertIn(part, row)
        self.assertIn("plan 216 made the store's folder and index searches exact, after a second sessions folder was "
                      "made (row #399);", " ".join(what_comes_next(text).split()))

    def test_s2_docs_sorted_find(self):
        """s2.docs.sorted-find (plan 217): the handover has this plan's row; the store skill says the folder search is
        sorted oldest first."""
        store = flat(HANDOVER.parent.parent.parent / "harness" / "mcp" / "skill_docs" / "store" / "SKILL.md")
        self.assertIn("the folder search is sorted oldest first (`modifiedTime asc`, plan 217)", store)
        text = read_handover()
        row = text[text.index("| #400 | Plan 217"):].split("\n")[0]
        for part in ("at most 5 results a page", "sorted `modifiedTime asc` shows only folders of exactly that name",
                     "No paging was needed"):
            with self.subTest(part=part):
                self.assertIn(part, row)
        self.assertIn("plan 217 sorts that folder search oldest first, so every session takes the old folder (row "
                      "#400);", " ".join(what_comes_next(text).split()))

    def test_s3_docs_upload_words(self):
        """s3.docs.upload-words (plan 218): the handover has this plan's row with the Haiku test and the new words."""
        text = read_handover()
        row = text[text.index("| #401 | Plan 218"):].split("\n")[0]
        for part in ("it read `title: harness-fill:...` as an empty file named by the tag",
                     "the upload words say the tag is not the name and the call is complete",
                     "to choose none among same-name folders"):
            with self.subTest(part=part):
                self.assertIn(part, row)
        self.assertIn("plan 218 made the upload and folder words plain enough for Haiku (row #401). Next: takeover.",
                      " ".join(what_comes_next(text).split()))


if __name__ == "__main__":
    unittest.main()
