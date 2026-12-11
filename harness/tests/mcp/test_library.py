"""h3.three-tools: the action table, the skill library, find, guide, run and the JSON-RPC server, each on its own."""
import io
import json
import re
import unittest

from harness.mcp.actions.table import ActionTable
from harness.mcp.server.stdio import StdioServer
from harness.mcp.skills.library import SkillError, Skills
from harness.mcp.tools.find import Find
from harness.mcp.tools.guide import Guide
from harness.mcp.tools.run import Run
from harness.tests import CODE_DIR, tree

SKILL = "---\nname: {name}\ndescription: {about}\n---\n# {name}\nThe body of {name}.\n"


def library(test, **skills):
    return Skills(tree(test, {f"{n}/SKILL.md": SKILL.format(name=n, about=a) for n, a in skills.items()}))


def table():
    t = ActionTable()
    t.add_block("health", "The health of the harness")
    t.add("health", "echo", "Say a word back", {"word": "string", "loud?": "boolean"},
          lambda word, loud=False: word.upper() if loud else word)
    return t


class SkillsTest(unittest.TestCase):
    def test_the_library_reads_name_description_and_text(self):
        skill = library(self, plan="Present the plan before an edit").get("plan")
        self.assertEqual((skill.name, skill.description), ("plan", "Present the plan before an edit"))
        self.assertIn("The body of plan.", skill.text)

    def test_a_skill_without_frontmatter_or_with_an_empty_name_is_refused(self):
        # with \s* the empty name would swallow the next line and read as "foo: bar"
        for text in ("# no frontmatter\n", "---\ndescription: d\nname:\nfoo: bar\n---\n"):
            with self.subTest(text=text), self.assertRaises(SkillError):
                Skills.read(tree(self, {"bad/SKILL.md": text}) / "bad" / "SKILL.md")

    def test_a_bad_skill_hides_no_good_one(self):
        root = tree(self, {"bad/SKILL.md": "# none\n", "plan/SKILL.md": SKILL.format(name="plan", about="x")})
        (root / "latin").mkdir()
        (root / "latin" / "SKILL.md").write_bytes(b"---\nname: latin\ndescription: \xe9\n---\n")
        lib = Skills(root)
        self.assertEqual([s.name for s in lib.all()], ["plan"])
        self.assertIn("latin/SKILL.md", " ".join(lib.problems()))

    def test_the_library_lists_its_problems(self):
        lib = Skills(tree(self, {"bad/SKILL.md": "# none\n", "a/SKILL.md": SKILL.format(name="b", about="x"),
                                 "b/SKILL.md": SKILL.format(name="b", about="y")}))
        found = " ".join(lib.problems())
        self.assertIn("bad/SKILL.md", found)
        self.assertIn("folder a", found)
        self.assertIn("twice", found)
        self.assertEqual(library(self, plan="x").problems(), [])

    def test_a_skill_that_names_what_is_not_there_is_stale(self):
        body = ('run("plan", "step_done", {}) and run(\'plan\', \'gone\', {}); guide("plan", "mcp"), guide("git", "mcp"); '
                'guide("a", "skills"), guide("lost-one", "skills"); run("<block>", "<action>") is a frame, not a call')
        lib = Skills(tree(self, {"a/SKILL.md": SKILL.format(name="a", about="x") + body}))
        self.assertEqual(lib.stale(["plan.step_done", "plan.plan_show"]), [
            "skill a: names the action plan.gone, which is not there",
            "skill a: names the block git, which is not there",
            "skill a: names the skill lost-one, which is not there"])
        self.assertEqual(library(self, plan="x").stale([]), [])

    def test_s1_code_form_a_skill_in_the_code_form_is_checked(self):
        """s1.code-form: a function, a group or a skill that is not there is named in the code form too."""
        body = ('from hx import plan_write; plan_write.step_done(message="x"); plan_write.gone(); code(skill="a"); '
                'code(skill="lost-one"); code(block="plan"); code(block="git"); <block>_read.<action>( is a frame')
        lib = Skills(tree(self, {"a/SKILL.md": SKILL.format(name="a", about="x") + body}))
        self.assertEqual(lib.stale(["plan.step_done", "plan.plan_show"]), [
            "skill a: names the action plan.gone, which is not there",
            "skill a: names the skill lost-one, which is not there",
            "skill a: names the block git, which is not there"])

    def test_s1_effect_a_function_called_through_the_group_of_the_other_effect_is_named(self):
        """s1.effect: a write function in a read group, and a read function in a write group, are named; None skips."""
        body = "plan_read.step_done(); plan_write.plan_show(); plan_write.step_done(); plan_read.plan_show()"
        lib = Skills(tree(self, {"a/SKILL.md": SKILL.format(name="a", about="x") + body}))
        actions, writes = ["plan.step_done", "plan.plan_show"], ["plan.step_done"]
        self.assertEqual(lib.stale(actions, writes), [
            "skill a: calls plan.step_done through plan_read, but it writes",
            "skill a: calls plan.plan_show through plan_write, but it reads"])
        self.assertEqual(lib.stale(actions), [])

    def test_s5_docs_fresh_every_skill_names_only_actions_blocks_and_skills_that_exist(self):
        """s5.docs.fresh: against the real action table, no skill names an action, a block or a skill that is not there; a
        move to one tool leaves no skill stale."""
        from harness.assemble.engine.build import items_of
        from harness.assemble.engine.wire_mcp import action_table
        table = action_table(items_of(CODE_DIR))
        actions = [f"{b}.{a.name}" for b in table.blocks for a in table.actions(b)]
        writes = [f"{b}.{a.name}" for b in table.blocks for a in table.actions(b) if a.effect == "write"]
        self.assertEqual(Skills(CODE_DIR / "harness" / "mcp" / "skill_docs").stale(actions, writes), [])

    def test_s2_core_code_form_the_core_skills_hold_no_call_of_the_old_form(self):
        """s2.core-code-form: work, store, refused and harness-dev write no run, guide or find call; the doctor finds none
        of them stale."""
        lib = Skills(CODE_DIR / "harness" / "mcp" / "skill_docs")
        old = re.compile(r"""\b(?:run|guide|find)\(\s*["']""")
        for name in ("work", "store", "refused", "harness-dev"):
            with self.subTest(skill=name):
                self.assertEqual(old.findall(lib.get(name).text), [])

    def test_s6_find_ranks_the_code_skill_first_for_the_words_of_a_script(self):
        """s6.skill.code: the skill code loads with the library and find puts it first for a request to write a script."""
        lib = Skills(CODE_DIR / "harness" / "mcp" / "skill_docs")
        self.assertEqual(lib.problems(), [])
        found = Find(lib, ActionTable()).call({"query": "script hx groups envelope"}).text
        self.assertTrue(found.startswith("[skills] code"), found)

    def test_the_skills_of_the_harness_are_whole_workflows(self):
        lib = Skills(CODE_DIR / "harness" / "mcp" / "skill_docs")
        self.assertEqual(lib.problems(), [])
        self.assertEqual([s.name for s in lib.all()], ["code", "context", "fullreport", "harness-dev", "lanes", "lookback",
                                                       "orchestrate", "refused", "report", "secret", "store", "work"])
        work, dev = lib.get("work").text, lib.get("harness-dev").text
        for part in ("## 1. Gather context", "## 2. Plan", "## 3. Build each step", "## 4. Ship", "## 5. Close",
                     'code(skill="refused")', 'code(skill="harness-dev")', 'code(skill="store")'):
            self.assertIn(part, work)
        for part in ("## 1. Gather context", "## 2. Plan", "## 3. Build", "## 4. Check", "## 5. Pull request",
                     "## 6. Release", 'code(skill="work")'):
            self.assertIn(part, dev)

    def test_the_skills_name_every_place_code_the_check_after_and_the_verify_door(self):
        """s8.docs.auto: the refused skill names every code of the place rules (the check after among them); work and
        harness-dev name the check after (auto mode) and the verify door for tests."""
        lib = Skills(CODE_DIR / "harness" / "mcp" / "skill_docs")
        rows = json.loads((CODE_DIR / "harness" / "gear" / "rules" / "place.json").read_text(encoding="utf-8"))
        codes = [row.get("code") or row.get("finding") for row in rows["rules"]]
        self.assertEqual([c for c in codes if c not in lib.get("refused").text], [])
        self.assertLessEqual({"shell.after", "plan.outside_after", "plan.none_after", "stop.outside"}, set(codes))
        for name in ("work", "harness-dev"):
            self.assertIn("auto mode", lib.get(name).text)
            self.assertIn("cli verify", lib.get(name).text)

    def test_the_skills_say_actests_is_refused_and_name_no_lock(self):
        """s2.docs.no-old-way (plan 140, was s6.docs.orchestra): the orchestrate and work skills say a card that names
        acTests is refused, and teach no lock call, no parent's own copy and no locked test of a child."""
        lib = Skills(CODE_DIR / "harness" / "mcp" / "skill_docs")
        for name in ("orchestrate", "work"):
            text = " ".join(lib.get(name).text.split())
            self.assertIn("A card that names `acTests` (the old way: tests you wrote and locked) is refused since plan 140",
                          text, name)
            for gone in ('run("orchestra", "lock", {})', "own copy", "Locked acceptance tests, when your card"):
                self.assertNotIn(gone, text, name)

    def test_the_skills_name_the_tickets_and_the_project_tree(self):
        """s6.docs.tickets, s4.docs and docs.no-test-first: orchestrate says the parent writes no test and names
        orchestra.tickets as the next call, and no lock (refused since plan 140); store shows the
        project tree (project, plan, child, ticket.csv, .env) and the short names; no guide sends a file to db/,
        tickets/ or env/."""
        lib = Skills(CODE_DIR / "harness" / "mcp" / "skill_docs")
        orchestrate, store_text, secret = lib.get("orchestrate").text, lib.get("store").text, lib.get("secret").text
        self.assertIn('run("orchestra", "tickets", {})', orchestrate)
        section = orchestrate[orchestrate.index("## 2."):orchestrate.index("## 3.")]
        self.assertIn("You write no test", section)
        self.assertNotIn('run("orchestra", "lock", {})', section)
        for part in ("<project>/", "P<plan>-<title>/", "<child>/", "ticket.csv", ".env", "child-", "parent-",
                     "session-", "<scope>-<why>-<UTC date>-<time>-<number>.db.gz", "take no new file"):
            self.assertIn(part, store_text)
        self.assertIn("<project>/.env", secret)
        for text in (orchestrate, secret):
            for old in ("`db/`", "db folder", "tickets folder", "env/<project>.env", "orch.<plan id>"):
                self.assertNotIn(old, text)

    def test_the_work_skill_says_a_child_registers_at_take(self):
        """s4.docs.register: what a child does at take, and when it is refused."""
        lib = Skills(CODE_DIR / "harness" / "mcp" / "skill_docs")
        work = lib.get("work").text
        for part in ("take registers you before any", "keeps no copy", "Registration failed", "names #N"):
            self.assertIn(part, work)
        self.assertIn("Registration failed", lib.get("orchestrate").text)

    def test_the_skills_name_the_commit_format_the_registration_commit_and_ci(self):
        """s5.docs.ci: a child reads its rules in the work skill; the parent reads the issue format in orchestrate."""
        lib = Skills(CODE_DIR / "harness" / "mcp" / "skill_docs")
        work = " ".join(lib.get("work").text.split())
        for part in ("it starts `#N <name>: `", "registration as a comment on your issue",
                     "Your merge request goes into main"):
            self.assertIn(part, work)
        orchestrate = " ".join(lib.get("orchestrate").text.split())
        for part in ("harness-issue/1", "`[p<plan>] <name>: <goal>`", "CI is the project's own"):
            self.assertIn(part, orchestrate)

    def test_the_orchestrate_skill_says_ci_is_the_projects_own(self):
        """s3.docs.workflow: the harness never adds a CI file; a plan may write one; no CI skips. (The lock step's "pushes
        nothing" left the skill with the old way, plan 140.)"""
        text = " ".join(Skills(CODE_DIR / "harness" / "mcp" / "skill_docs").get("orchestrate").text.split())
        for part in ("The harness never adds a CI file by itself", "a plan may write one",
                     "A repository with no CI skips the CI phase"):
            self.assertIn(part, text)

    def test_the_orchestrate_skill_says_spawn_opens_a_draft_and_the_parent_watches_its_control_pr(self):
        """s4.docs.draft: the start commit, the draft pull request, the control pull request's watch call first (part
        3a: the parent watches no child's draft), orders posted as reviews."""
        text = " ".join(Skills(CODE_DIR / "harness" / "mcp" / "skill_docs").get("orchestrate").text.split())
        for part in ("opens its draft pull request into the base, once",
                     "Tickets' answer begins with the watch call of your control pull request",
                     "`mcp__claude-code-remote__subscribe_pr_activity {owner, repo, pullNumber}`",
                     "The harness posts each order (fix, answer, stop) itself, as a review on the child's draft",
                     "Accept later makes that draft ready"):
            self.assertIn(part, text)

    def test_the_skills_say_a_child_speaks_in_pr_comments_and_the_doorbell_reads_them(self):
        """s4.docs.doorbell: the orchestrate skill names the doorbell and its next steps; the work skill says question
        and handback become comments on the draft, never send_message."""
        lib = Skills(CODE_DIR / "harness" / "mcp" / "skill_docs")
        orchestrate = " ".join(lib.get("orchestrate").text.split())
        for part in ('`run("orchestra", "doorbell", {})`', "A child cannot message you (auto mode refuses it)",
                     "| CI is RED after its handback, the failed checks named | `reject` with those checks |",
                     "| it handed back and CI is green, or there is no CI | `check`, then `accept` |"):
            self.assertIn(part, orchestrate)
        work = " ".join(lib.get("work").text.split())
        for part in ("the harness posts each as a comment on your draft pull request",
                     "Never `send_message` (auto mode refuses it)"):
            self.assertIn(part, work)

    def test_the_store_skill_says_copies_are_gzipped(self):
        """s2.docs.gzip: a person can open a copy."""
        text = Skills(CODE_DIR / "harness" / "mcp" / "skill_docs").get("store").text
        for part in (".db.gz", "application/gzip", "gunzip <name>.db.gz"):
            self.assertIn(part, text)

    def test_a_request_in_plain_words_finds_its_skill_first(self):
        find = Find(Skills(CODE_DIR / "harness" / "mcp" / "skill_docs"), ActionTable())
        for words, name in (("where do I start in this session", "work"),
                            ("write and present a plan for approval", "work"),
                            ("verify the tests and end the step with step_done", "work"),
                            ("push the branch and open a merge request", "work"),
                            ("close the plan", "work"),
                            ("my tool call was refused or denied", "refused"),
                            ("upload the ledger database to google drive", "store"),
                            ("back up the session database when a plan closes", "store"),
                            ("which session and when is a stored copy from", "store"),
                            ("develop the harness itself", "harness-dev"),
                            ("add a rule with a detector", "harness-dev"),
                            ("add an action or a skill to the harness", "harness-dev"),
                            ("publish a release and update sessions", "harness-dev")):
            with self.subTest(words=words):
                first = find.call({"query": words, "mode": "skills"}).text.splitlines()[0]
                self.assertTrue(first.startswith(f"[skills] {name} "), first)

    def test_a_bom_and_a_frontmatter_at_the_end_of_the_file_read(self):
        lib = Skills(tree(self, {"a/SKILL.md": "﻿---\nname: a\ndescription: d\n---"}))
        self.assertEqual(lib.get("a").description, "d")


class OrdersDocsTest(unittest.TestCase):
    def test_no_text_tells_a_child_to_send_message_and_the_skills_name_orders_and_close(self):
        """s8.docs.orders: a child that sends a message is refused by auto mode; the parent sends signed orders."""
        import json
        from pathlib import Path
        from harness.tests import CODE_DIR
        harness = Path(CODE_DIR) / "harness"
        for name in ("actions.json", "place.json", "base.json", "git.json"):
            for row in json.loads((harness / "gear" / "rules" / name).read_text(encoding="utf-8"))["rules"]:
                code = row.get("code") or row.get("finding")
                if str(code).startswith("child."):
                    self.assertNotIn("send_message", row["why"], code)
        work = (harness / "mcp" / "skill_docs" / "work" / "SKILL.md").read_text(encoding="utf-8")
        child = work[work.index("**A child session**"):work.index("## 3. Build each step")]
        self.assertEqual(child.count("send_message"), 1)
        self.assertIn("Never `send_message` (auto mode refuses it)", child)
        self.assertIn("signed order", child)
        orchestrate = (harness / "mcp" / "skill_docs" / "orchestrate" / "SKILL.md").read_text(encoding="utf-8")
        for words in ("signed order", "signed stop order", 'run("orchestra", "close", {})'):
            self.assertIn(words, orchestrate)
        self.assertIn("orchestra_write.close()", work)


class TalkDocsTest(unittest.TestCase):
    def test_the_skills_say_the_talk_is_in_comments_and_name_no_harness_path(self):
        """s6.docs.comments: the work and orchestrate skills and the cloud spec name no .harness/ file of a child."""
        from pathlib import Path
        from harness.tests import CODE_DIR, HOME_DIR
        root = Path(CODE_DIR)
        skills = root / "harness" / "mcp" / "skill_docs"
        work = (skills / "work" / "SKILL.md").read_text(encoding="utf-8")
        orchestrate = (skills / "orchestrate" / "SKILL.md").read_text(encoding="utf-8")
        for text in (work, orchestrate):
            for path in (".harness/notes", ".harness/register", ".harness/handback"):
                self.assertNotIn(path, text)
        self.assertIn("comments your\nharness posts on your draft", work)
        self.assertIn("handback comment", orchestrate)
        spec = (HOME_DIR / "docs" / "05b-orchestra-cloud.md").read_text(encoding="utf-8")
        for path in (".harness/notes", ".harness/register", ".harness/handback"):
            self.assertNotIn(path, spec)
        self.assertIn("utils/orchestra/talk.py", (HOME_DIR / "docs" / "system.md").read_text(encoding="utf-8"))



class IntoMainDocsTest(unittest.TestCase):
    def test_the_skills_say_a_child_merges_into_main_after_the_parents_tests(self):
        """s8.docs.into-main and docs.no-test-first: the orchestrate and work skills say the child merges into main once
        the check is green (every AC has a green test) and name no plan branch, no harness ci and no form 2."""
        lib = Skills(CODE_DIR / "harness" / "mcp" / "skill_docs")
        orchestrate = " ".join(lib.get("orchestrate").text.split())
        work = " ".join(lib.get("work").text.split())
        self.assertIn("Green (every AC has a green test) is accepted and merged into main by the harness itself",
                      orchestrate)
        self.assertIn("`accept` (it merges the child into main itself)", work)
        for text in (orchestrate, work):
            for old in ("plan branch", "harness ci", "cli ci", "form 2", "Form 2", '"land"'):
                self.assertNotIn(old, text)
        # Part 3a (plan 104) names the parent's control branch plan/p<plan>: only the parent's own files go there; a
        # child still merges into main, never into it.
        self.assertNotIn("plan/p<plan>", work)
        self.assertIn("your control branch `plan/p<plan>`", orchestrate)
        self.assertNotIn("into `plan/p<plan>`", orchestrate)


class CiInSessionDocsTest(unittest.TestCase):
    def test_the_skills_say_plan_merge_merges_with_no_ci_and_the_control_branch_takes_no_merge(self):
        """s1.docs.ci-repo: the harness repository has CI, so the work skill says plan.merge waits for its check, and a
        repository with no CI still merges when no CI ran, for every plan; the orchestrate skill commits the parent's files on the control branch as it is, with no merge
        of the base (the commit gate refuses git merge), and says the child watches its draft before it works."""
        lib = Skills(CODE_DIR / "harness" / "mcp" / "skill_docs")
        orchestrate = " ".join(lib.get("orchestrate").text.split())
        work = " ".join(lib.get("work").text.split())
        for part in ("**The harness's own repository has CI**", "`plan.merge` waits for that check",
                     "`plan.merge` merges when no CI ran", "every plan, and says so",
                     "take's first answer is only the call that watches it"):
            self.assertIn(part, work)
        for part in ("commit them as the branch is, with no merge of the base", "or at once with no CI",
                     "holds the child until its hook saw that watch", "the child's record keeps it"):
            self.assertIn(part, orchestrate)
        self.assertNotIn("merge the newest base in", orchestrate)


class StopFirstDocsTest(unittest.TestCase):
    def test_the_orchestrate_skill_says_accept_posts_the_stop_order_before_it_merges(self):
        """s1.docs.stop-first (plan 108): accept posts the stop order once its checks pass and before the merge (the
        merge ends the child's watch, so a later stop never arrived), and a child with no CI and no handback yet gets
        no check-in."""
        orchestrate = " ".join(Skills(CODE_DIR / "harness" / "mcp" / "skill_docs").get("orchestrate").text.split())
        for part in ("posts the signed stop order as a review on the child's draft **before it merges**",
                     "GitHub then ends the child's watch", "a merge GitHub refuses after the stop says the child was "
                     "told to stop", "A child with no CI and no handback yet gets no check-in"):
            self.assertIn(part, orchestrate)


class ControlStepDocsTest(unittest.TestCase):
    def test_the_orchestrate_skill_says_a_bare_step_done_commits_on_the_control_branch(self):
        """s1.docs.control-step (plan 109): on the control branch a bare step_done commits, its empty start commit
        counting as where the branch may stand; git.commit first is no longer needed; plan.merge waits for GitHub."""
        orchestrate = " ".join(Skills(CODE_DIR / "harness" / "mcp" / "skill_docs").get("orchestrate").text.split())
        for part in ("a bare `step_done` commits there", "its empty start commit on the plan's base counting as where "
                     "the branch may stand", "it waits a few seconds for GitHub to show the pushed head"):
            self.assertIn(part, orchestrate)
        self.assertNotIn("so a bare `step_done` is refused", orchestrate)


class ByReferenceDocsTest(unittest.TestCase):
    def test_the_store_skill_says_the_upload_keeps_the_file_reference_and_checks_the_size(self):
        """s1.docs.by-reference (plan 110): the hook fills the upload call with the file by its reference, never its
        bytes, and a copy counts only when Drive's fileSize matches the local file's."""
        store = " ".join(Skills(CODE_DIR / "harness" / "mcp" / "skill_docs").get("store").text.split())
        for part in ("the file **by its reference**", "the call never carries the file's bytes",
                     "A copy counts only when Drive holds it whole", "the note names both sizes and nothing is "
                     "recorded"):
            self.assertIn(part, store)
        self.assertNotIn("the folder's recorded Drive id and the file's content", store)


    def test_the_orchestrate_skill_says_a_revision_reaches_started_children_and_a_question_keeps_work(self):
        """s1.docs.skills (plan 116): the orchestrate skill says a revision reaches started children (tickets, the
        signed order), how an order's words are written, and that a question keeps a child's work."""
        orchestrate = " ".join(Skills(CODE_DIR / "harness" / "mcp" / "skill_docs").get("orchestrate").text.split())
        for part in ("**A revision reaches started children**", "updates that child's issue and ticket row",
                     "carries the new card, signed with the order", "no angle brackets or braces",
                     "**A question keeps the child's work**"):
            self.assertIn(part, orchestrate)

    def test_the_skills_name_the_cost_report_the_order_rounds_and_that_a_fill_tag_needs_no_hash(self):
        """s1.docs.skills (plan 119): the work skill names report.mr_cost and its publish calls behind the password gate;
        the orchestrate skill says an order's words travel encoded and a child takes any round above its last; the
        store skill says a fill tag needs no hash and copies go to the session's working folder."""
        skills = Skills(CODE_DIR / "harness" / "mcp" / "skill_docs")
        work = " ".join(skills.get("work").text.split())
        for part in ("report_write.mr_cost(", "with no plan",
                     "`get_artifact`, then `publish_files` of `index.html` only", "its password gate",
                     '"97/copyfill"'):
            self.assertIn(part, work)
        orchestrate = " ".join(skills.get("orchestrate").text.split())
        for part in ("its words travel encoded in its signed line", "any round above the last one it took",
                     "an old or repeated round is still refused"):
            self.assertIn(part, orchestrate)
        store = " ".join(skills.get("store").text.split())
        for part in ("A fill tag needs nothing else", "Never hash, read or name the file yourself",
                     "the session's working folder", "the harness project's `sessions/`"):
            self.assertIn(part, store)

    def test_the_skills_name_the_card_limit_the_doorbell_command_and_where_a_child_cost_comes_from(self):
        """s1.docs.skills (plan 120): the orchestrate skill says check names a file outside the card, the doorbell's
        shell command, reading a gate-touching child before accepting it, and that an archive answer keeps a child's
        cost; the work skill says the cost report takes that record first and names the published price rules."""
        skills = Skills(CODE_DIR / "harness" / "mcp" / "skill_docs")
        orchestrate = " ".join(skills.get("orchestrate").text.split())
        for part in ("`outside its card: <path>`", "a test file of its unit", "the card the user approved",
                     "cli tool run orchestra doorbell", "run its `check` alone, read its changed code",
                     "the answer of `archive_session` (or of `get_session`)"):
            self.assertIn(part, orchestrate)
        work = " ".join(skills.get("work").text.split())
        for part in ('`{"repo": "owner/name"}`', "the platform's own figure", "call `get_session` with its session id",
                     "a cache write of 1 hour costs 2 times the input price", "priced on its long card"):
            self.assertIn(part, work)

class LookbackNewSessionTest(unittest.TestCase):
    def test_ac1_the_lookback_skill_has_the_new_session_section_in_order(self):
        """AC1: the section A new session names its four steps in order (behaviour p190.newsession.ac1)."""
        text = Skills(CODE_DIR / "harness" / "mcp" / "skill_docs").get("lookback").text
        self.assertIn("## A new session: reading an old plan from the store", text)
        section = text[text.index("## A new session"):text.index("## trace: why this code is here")]
        positions = [section.index(s) for s in ("Plan folder search.", "Copy search.", "**Download.**", "**Then lookback")]
        self.assertEqual(positions, sorted(positions))
        self.assertIn('run("lookback", "plan", {"plan": <n>})', section)

    def test_s4_skill_copy_ending_the_new_session_section_names_xz_and_the_answers_search(self):
        """s4.skill.copy-ending (plan 191): the section newsession wrote named .db.gz copies; copies end in .db.xz."""
        text = Skills(CODE_DIR / "harness" / "mcp" / "skill_docs").get("lookback").text
        section = text[text.index("## A new session"):text.index("## trace: why this code is here")]
        for part in (".db.xz", "modifiedTime desc", "the search the answer names"):
            self.assertIn(part, section)
        self.assertNotIn("title contains '.db.gz'", section)

    def test_s5_docs_branch_turn_the_skills_say_who_makes_the_branch_and_when_main_is_taken(self):
        """s5.docs.branch-turn (plan 192): who makes the branch, when merged main is taken, other sessions' plans."""
        lib = Skills(CODE_DIR / "harness" / "mcp" / "skill_docs")
        work, dev, look = (" ".join(lib.get(n).text.split()) for n in ("work", "harness-dev", "lookback"))
        for text, part in ((work, "the harness makes its branch `plan/p<N>-<6 hex of its desk id>` at HEAD"),
                           (dev, "At a turn's start the harness does the same by itself, at most once in 10 minutes"),
                           (look, "Another session's plan 191 is in the store"), (look, "Until that newest-first search")):
            self.assertIn(part, text)

    def test_ac2_the_skill_library_loads_every_skill_with_no_problem(self):
        """AC2: the skill library still loads every skill with no problem: Skills(...).problems() is an empty list
        (behaviour p190.newsession.ac2)."""
        lib = Skills(CODE_DIR / "harness" / "mcp" / "skill_docs")
        self.assertEqual(lib.problems(), [])
        self.assertIn("lookback", [s.name for s in lib.all()])


if __name__ == "__main__":
    unittest.main()
