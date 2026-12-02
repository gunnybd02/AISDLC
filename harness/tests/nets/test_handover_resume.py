"""The handover tests of plans 212 to 226: the resume mode in the skills, the map and the handover."""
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
                     "**Takeover** (plan 226): when the brief shows an open plan"):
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
        self.assertIn("plan 218 made the upload and folder words plainer (row #401), yet new sessions still refused",
                      " ".join(what_comes_next(text).split()))

    def test_s4_docs_backup_mode(self):
        """s4.docs.backup-mode (plan 219): the store skill names the pace setting, store_every and the harness's own
        upload; the map names the mode; the handover has this plan's row."""
        store = flat(HANDOVER.parent.parent.parent / "harness" / "mcp" / "skill_docs" / "store" / "SKILL.md")
        for part in ("## The backup mode (plan 219)", "`HARNESS_STORE_EVERY` in the environment",
                     '`run("ledger", "store_every", {"turns": 5})` for this machine, from now',
                     "`HARNESS_STORE_UPLOAD_URL` and `HARNESS_STORE_UPLOAD_KEY` in the environment",
                     "the model uploads only when that is not set up or fails",
                     'When the user asks to save, or says they leave: `run("ledger", "export", {"reason": "manual"})`'):
            with self.subTest(part=part):
                self.assertIn(part, store)
        self.assertIn("Plan 219: the backup mode", flat(HANDOVER.parent / "map.md"))
        text = read_handover()
        row = text[text.index("| #402 | Plan 219"):].split("\n")[0]
        for part in ("`pace.py` paces the turn-end backup", "`ledger.store_every`", "`auto.py` is the harness's own upload",
                     "`copies.due` tries it first", "Not proven live: the harness's own upload"):
            with self.subTest(part=part):
                self.assertIn(part, row)
        self.assertIn("plan 219 paces the backup (every N typed turns), tries the harness's own upload first and keeps "
                      "the model as the fallback (row #402);", " ".join(what_comes_next(text).split()))

    def test_s3_docs_load_and_races(self):
        """s3.docs.load-and-races (plan 220): the work skill says to make the calls the harness names after resume; the
        store skill lists the upload races and the limits; the map names it; the handover has this plan's row."""
        skills = HANDOVER.parent.parent.parent / "harness" / "mcp" / "skill_docs"
        work = flat(skills / "work" / "SKILL.md")
        for part in ("Then make only the Drive calls the harness names (plan 220)",
                     "one resume call and four Drive calls at most",
                     "Call resume again only when no next call is named, or the brief's end line is missing",
                     "turns typed after it are not in the store yet"):
            with self.subTest(part=part):
                self.assertIn(part, work)
        store = flat(skills / "store" / "SKILL.md")
        for part in ("## When two sessions upload at once (plan 220)",
                     "each session looks once at the newest index 2 minutes after its own write and adds its rows again",
                     "the other never writes it again, so they do not write in turns",
                     "the join takes a copy once, by its hash",
                     "a turn's end is held for it only when none came for 30 minutes",
                     "a session that ends before its look at the index can stay out of it until it runs again"):
            with self.subTest(part=part):
                self.assertIn(part, store)
        self.assertIn("Plan 220: a load takes one resume call and then only the Drive calls", flat(HANDOVER.parent / "map.md"))
        text = read_handover()
        row = text[text.index("| #403 | Plan 220"):].split("\n")[0]
        for part in ("A load by name took 9 tool calls", "`follow.py` keeps what a session's resume call wants",
                     "a brief over 40,000 characters asks for one resume call", "`index.check` looks once at the newest index",
                     "two sessions of one title never write in turns", "plan 214's risk note said the next copy would"):
            with self.subTest(part=part):
                self.assertIn(part, row)
        self.assertIn("plan 220 loads a session in 5 tool calls, the hook naming each next Drive call, and lets each "
                      "session check the index after its own write (row #403);",
                      " ".join(what_comes_next(text).split()))

    def test_s2_docs_fresh_copy(self):
        """s2.docs.fresh-copy (plan 221): the store skill says the pace counts from the session's own copy and a plan's
        close is followed by one session copy; the handover has this plan's row."""
        store = flat(HANDOVER.parent.parent.parent / "harness" / "mcp" / "skill_docs" / "store" / "SKILL.md")
        for part in ("The pace counts from the newest copy in the session's own folder (plan 221)",
                     "After a plan's close copy the next turn's end asks one session copy at once",
                     "one more upload per finished plan",
                     "a plan's close is followed by a session copy, plan 221"):
            with self.subTest(part=part):
                self.assertIn(part, store)
        text = read_handover()
        row = text[text.index("| #404 | Plan 221"):].split("\n")[0]
        for part in ("its 17,629-character brief whole", "1.5 hours and two plans old", "`pace.home`", "`pace.behind`",
                     "One more upload per finished plan; the load is unchanged"):
            with self.subTest(part=part):
                self.assertIn(part, row)
        self.assertIn("plan 221 keeps the session's own folder current: the pace counts from its own copy and a plan's "
                      "close is followed by one session copy (row #404);", " ".join(what_comes_next(text).split()))

    def test_s2_docs_upload_script(self):
        """s2.docs.upload-script (plan 222): the store skill gives the script's setup steps and where its URL and word
        go; the handover has this plan's row."""
        store = flat(HANDOVER.parent.parent.parent / "harness" / "mcp" / "skill_docs" / "store" / "SKILL.md")
        for part in ("## Set up the harness's own upload (plans 222, 223)", "`harness/ggdrive/loader.gs`",
                     "`STORE_FOLDER` = the store folder's id", "Execute as Me, Who has access Anyone",
                     "In the environment's settings, never in the chat: `HARNESS_STORE_UPLOAD_URL`",
                     "`script.google.com` and `script.googleusercontent.com`",
                     "it never reads, changes or deletes a backup"):
            with self.subTest(part=part):
                self.assertIn(part, store)
        text = read_handover()
        row = text[text.index("| #405 | Plan 222"):].split("\n")[0]
        for part in ("`harness/utils/ledger/upload.gs`", "under one lock", "It only adds files",
                     "JavaScript because Apps Script runs nothing else", "runs the real script in node"):
            with self.subTest(part=part):
                self.assertIn(part, row)
        self.assertIn("plan 222 adds the upload script the harness's own upload sends to, `upload.gs` (row #405);",
                      " ".join(what_comes_next(text).split()))

    def test_s4_docs_loader_and_index(self):
        """s4.docs.loader-and-index (plan 223): the store skill gives the loader's one-time setup and its owner check,
        and says the script keeps one sessions.csv in place, the one exception; the handover has this plan's row."""
        store = flat(HANDOVER.parent.parent.parent / "harness" / "mcp" / "skill_docs" / "store" / "SKILL.md")
        for part in ("All the Google-script code is in `harness/ggdrive/`",
                     "main's newest commit must be a merge authored by `gunnybd02`, committed by GitHub (`web-flow`) and "
                     "verified", "a change merged into main reaches Google by itself",
                     "replaced once by `loader.gs`", "the script keeps one `sessions.csv`",
                     "That one file is the one exception to the store only grows",
                     "the model makes only the `get_session` call that gives the title"):
            with self.subTest(part=part):
                self.assertIn(part, store)
        text = read_handover()
        row = text[text.index("| #406 | Plan 223"):].split("\n")[0]
        for part in ("`harness/ggdrive/`", "`loader.gs`, the one part pasted into Google",
                     "authored by gunnybd02, committed by web-flow and verified", "no JavaScript is written inside Python",
                     "the one exception to the store only grows", "`indexsync.py`"):
            with self.subTest(part=part):
                self.assertIn(part, row)
        self.assertIn("plan 223 moves it to `harness/ggdrive`, loads it only from the owner's merges, and keeps one "
                      "`sessions.csv` (row #406);", " ".join(what_comes_next(text).split()))

    def test_s2_docs_two_ways(self):
        """s2.docs.two-ways (plan 225): the store skill gives both ways to set up the script and says to tick Select
        all; the handover has this plan's row."""
        store = flat(HANDOVER.parent.parent.parent / "harness" / "mcp" / "skill_docs" / "store" / "SKILL.md")
        for part in ("Two ways (plan 225)", "| `upload.gs` itself | not needed | full Drive | pasted again, a new version |",
                     "| `loader.gs` | read from main, the owner's merges only | full Drive and the external service | "
                     "arrives by itself |", "tick Select all", "read-only Drive fails every upload"):
            with self.subTest(part=part):
                self.assertIn(part, store)
        text = read_handover()
        row = text[text.index("| #407 | Plan 225"):].split("\n")[0]
        for part in ("You do not have permission to call UrlFetchApp.fetch", "`loader.gs` named only `getFolderById`",
                     "`permissions_` names each Drive method `upload.gs` calls", "two ways to set up"):
            with self.subTest(part=part):
                self.assertIn(part, row)
        self.assertIn("plan 225 makes the loader ask full Drive access and gives two ways to set up (row #407);",
                      " ".join(what_comes_next(text).split()))

    def test_s4_docs_takeover(self):
        """s4.docs.takeover (plan 226): the work skill, the map and the handover describe the takeover; the store skill
        says a step is backed up at once."""
        skills = HANDOVER.parent.parent.parent / "harness" / "mcp" / "skill_docs"
        work = flat(skills / "work" / "SKILL.md")
        for part in ('run("plan", "takeover", {"sid": "<its session id>"})', "Then it pushes the plan's branch to origin",
                     "the answer gives the old session's `archive_session` call: make it",
                     "A plan with children or lanes is not taken over yet"):
            with self.subTest(part=part):
                self.assertIn(part, work)
        store = flat(skills / "store" / "SKILL.md")
        self.assertIn("A step done or a plan approved since the session's own newest copy is backed up at once", store)
        self.assertIn("plan 226 (each step pushed and backed up at once, `plan.takeover`,", flat(HANDOVER.parent / "map.md"))
        text = read_handover()
        row = text[text.index("| #408 | Plan 226"):].split("\n")[0]
        for part in ("push every step, archive the old session, back up at once, no crew yet", "`utils/plan/stepush.py`",
                     "`pace.moved`", "`plan.takeover {sid}`", "`archive_session` call"):
            with self.subTest(part=part):
                self.assertIn(part, row)
        self.assertIn("plan 226 builds the takeover of an old session's open plan (row #408). Next: its live check with "
                      "the user", " ".join(what_comes_next(text).split()))


if __name__ == "__main__":
    unittest.main()
