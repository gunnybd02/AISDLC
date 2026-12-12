"""h9.commit-gate: a commit goes through only when the plan's verify passed and no staged file changed since, and only
with files the plan names; a commit that went through is kept and delivers the plan."""
import json
import subprocess
import unittest

import harness.gear as gear_block
from harness.utils.plan.verify import verify
from harness.assemble.engine.build import build_runner
from harness.assemble.engine.ports import LedgerPort
from harness.gear.decide.arbiter import Decide
from harness.assemble.engine.pipeline import PipelineBook
from harness.assemble.engine.ports import GitView
from harness.gear.translate.git_rules import GitRuleFacts
from harness.tests import entry_of
from harness.tests.e2e import run
from harness.gear.translate.git import GitCommands
from harness.utils.contracts import Event
from harness.utils.git.facts import staged, top
from harness.utils.git.run import GitError, git
from harness.tests import CODE_DIR, WINDOWS, native, tree
from harness.tests.e2e import copy_tree, git_repo


def declared_vocabulary():
    """The facts of every translator the blocks declare: what the real build checks the when rows against."""
    from harness.assemble.engine.build import items_of, pick
    items = items_of(CODE_DIR)
    return {f for t in pick(items, [n for n, i in items.items() if i.kind == "translator"], "translator")
            for f in getattr(t, "VOCABULARY", ())}


def bash(command, cwd, kind="PreToolUse"):
    return Event(kind, "Bash", {"command": command}, "s1", str(cwd))


def commit_fact(command):
    return GitCommands().translate(bash(command, native("C:/r"))).get("git_commit")


class GitCommandsTest(unittest.TestCase):
    def test_a_plain_commit_is_found_with_its_repository(self):
        # several -C resolve like git does; the gate then compares that repository with the plan's
        cases = {"git commit -m x": native("C:/r"), "git -C sub commit -m 'a && b'": native("C:/r/sub"), "git commit -q -m x": native("C:/r"),
                 "git -C . -C .. commit -m x": native("C:/"), 'g""it commit -m x': native("C:/r"),  # the shell runs git itself
                 "g\\it commit -m x": native("C:/r"),  # bash reads g\it as git: it is a plain commit, judged as one
                 "git -C %X% commit -m x": native("C:/r/%X%"),  # % is no expansion in bash: a folder of that name
                 "git commit -F - <<EOF\nmessage\nEOF": native("C:/r"),  # the message from a heredoc the reader sees whole
                 "git commit --message=x": native("C:/r"), "git commit -F msg.txt": native("C:/r"), native("git -C C:/other commit"): native("C:/other")}
        for command, repo in cases.items():
            with self.subTest(command=command):
                self.assertEqual((commit_fact(command)["repo"], commit_fact(command)["unsafe"]), (repo, ""))

    def test_ac1_a_program_fed_a_heredoc_that_runs_git_is_refused(self):
        """AC1: python3 - <<'EOF' whose body runs git commit is refused as git run by another program, so are node, perl, ruby, php"""
        for program in ("python3 -", "node", "perl", "ruby", "php"):
            with self.subTest(program=program):
                fact = commit_fact(f"{program} <<'EOF'\nsystem('git commit -m x')\nEOF")
                self.assertIn("git run by another program", fact["unsafe"])

    def test_ac1_a_program_fed_a_here_string_that_runs_git_is_refused(self):
        """AC1: python3, node and perl fed a here-string that runs git commit are refused; cat <<< 'git status' alone stays allowed"""
        for program in ("python3", "node", "perl"):
            with self.subTest(program=program):
                fact = commit_fact(f"{program} <<< \"system('git commit -qam x')\"")
                self.assertIn("git run by another program", fact["unsafe"])
        self.assertIsNone(commit_fact("cat <<< 'git status'"))

    def test_ac2_text_written_by_cat_or_tee_alone_stays_allowed(self):
        """AC2: cat > notes.md <<'EOF' or tee notes.md <<'EOF' alone on its line, its body naming git status, stays allowed"""
        for command in ("cat > notes.md <<'EOF'\ngit status\nEOF", "tee notes.md <<'EOF'\nrun git status\nEOF"):
            with self.subTest(command=command):
                self.assertIsNone(commit_fact(command))

    def test_ac3_a_text_heredoc_joined_to_another_command_is_refused(self):
        """AC3: a text heredoc naming git, piped or joined to another command (cat <<'EOF', python3 -), is refused"""
        for command in ("cat <<'EOF' | sh\ngit commit -m x\nEOF", "cat <<'EOF' | python3 -\ngit status\nEOF",
                        "cat <<'EOF'\ngit status\nEOF\nls"):
            with self.subTest(command=command):
                self.assertTrue(commit_fact(command)["unsafe"])

    def test_ac4_a_heredoc_of_git_itself_reads_as_before(self):
        """AC4: a heredoc of git itself reads as before: git commit -F - <<'EOF' with git in its message is one plain commit"""
        fact = commit_fact("git commit -F - <<'EOF'\nfix git handling\nEOF")
        self.assertEqual((fact["repo"], fact["unsafe"]), (native("C:/r"), ""))

    def test_ac5_an_unquoted_heredoc_that_runs_code_says_to_quote_the_end_word(self):
        """AC5: an unquoted heredoc whose body runs $( ) or a backtick: its unread reason says to quote the end word (<<'EOF')"""
        for body in ("$(git status)", "`git status`"):
            with self.subTest(body=body):
                self.assertIn("<<'EOF'", commit_fact(f"cat <<EOF\n{body}\nEOF")["unsafe"])

    def test_the_line_is_read_in_the_dialect_of_its_tool(self):
        for command in ("g\\it commit -m x", "git commit -m $msg", "& git commit -m x", "git commit -m (Get-Date)"):
            with self.subTest(command=command):
                fact = GitCommands().translate(Event("PreToolUse", "PowerShell", {"command": command}, "s1", native("C:/r")))
                self.assertTrue(fact["git_commit"]["unsafe"], command)
        self.assertTrue(commit_fact("cmd /c \"git -C %X% commit -m x\"")["unsafe"])

    def test_a_wrapped_commit_is_seen_and_named_by_its_wrapper(self):
        for command, wrapper in (("bash -c 'git commit -m x'", "bash -c"), ("sudo git commit -m x", "sudo"),
                                 ("env -i git commit -m x", "env"), ("eval git commit -m x", "eval")):
            with self.subTest(command=command):
                self.assertIn(wrapper, commit_fact(command)["unsafe"])

    def test_a_commit_the_gate_cannot_see_whole_is_unsafe(self):
        for command in ("git add x && git commit -m y", "echo a; git commit -m x", "cd other && git commit -m x",
                        "git commit -a -m x", "git commit -am x", "git commit --all -m x", "git commit a.py -m x",
                        "git commit -m x -- a.py", "git commit -i a.py -m x", "git commit -o a.py -m x",
                        "git commit --amend -m x", "FOO=1 git commit -m x", "git --git-dir=x commit -m y",
                        "git --work-tree x commit -m y", "git -c core.hooksPath=h commit -m y",
                        "bash -c 'git commit -m x'", "sh -c \"git commit -m x\"", "cmd /c git commit -m x",
                        "powershell -Command git commit -m x",
                        # what the second review found
                        "echo hi\ngit commit -a -m x", "(git commit -a)", "{ git commit -a; }",
                        "if true; then git commit -a; fi", "echo $(git commit -a)", "echo `git commit -a`",
                        "time git commit -a", "env git commit -a", "command git commit -a", "sudo git commit -a",
                        "xargs git commit -a", "eval \"git commit -a\"", "python -c \"import os; os.system('git commit -a')\"",
                        "git -c alias.ci=commit ci -a", "git ci -a -m x", "git --config-env core.hookspath=H commit",
                        "git --config-env=core.hookspath=H commit", "git commit -m \"$(git commit -a -m z)\"",
                        "git commit -m \"`git add -A`\"", "git commit --amen -m x", "git commit --no-ver -m x",
                        "git commit --al -m x", "git commit --pathspec-from-f=f", "git cherry-pick abc",
                        "git merge other", "git revert abc", "git am p.patch", "git rebase main", "git pull",
                        "git commit-tree abc -m x", "git update-ref HEAD abc",
                        # what the third review found
                        "git${IFS}commit${IFS}-m${IFS}x", "$'git' commit -m x", "{git,commit} -m x",
                        "git -C $X commit -m x", "git -C ~/o commit -m x",
                        "git-commit -m x"):
            with self.subTest(command=command):
                fact = commit_fact(command)
                self.assertTrue(fact and fact["unsafe"], command)

    def test_a_fast_forward_merge_or_pull_is_no_commit(self):
        """s3.gate.fast-forward: merge or pull with --ff-only (and only -q, -v, --no-rebase) moves a branch and makes
        no commit, so a local main can be brought up to date (live run P76); a real merge, --no-ff, --squash, a
        rebase, another strategy or a global -c still go through the commit gate."""
        for command in ("git merge --ff-only origin/main", "git -C sub merge -q --ff-only origin/main",
                        "git pull --ff-only origin main", "git pull --ff-only --no-rebase origin main",
                        "git pull -v --ff-only"):
            with self.subTest(command=command):
                self.assertIsNone(commit_fact(command))
        for command in ("git merge origin/main", "git merge --no-ff origin/main", "git merge --ff-only --no-ff x",
                        "git merge --squash --ff-only x", "git merge --ff-only -s ours x", "git pull --rebase --ff-only",
                        "git pull -r --ff-only", "git pull origin main", "git -c pull.rebase=true pull --ff-only",
                        "git merge --ff-only x && git commit -m y"):
            with self.subTest(command=command):
                fact = commit_fact(command)
                self.assertTrue(fact and fact["unsafe"], command)

    def test_other_commands_are_no_commit(self):
        for command in ("git status", "gitk commit", "git log --grep commit", "bash -c 'ls'", "git add a.py",
                        "git diff --cached", "git push", "ls; git status", "pip install gitpython",
                        "git log --format=%H -1", "git show HEAD~1"):
            with self.subTest(command=command):
                self.assertIsNone(commit_fact(command))

    def test_ac3_a_quoted_word_that_names_git_is_no_git_command(self):
        """p119.doorguard.ac3: AC3: a quoted argument holding the word git (a grep pattern, a harness CLI's JSON) is not
        judged as a git command: such a line makes no commit and gives no unsafe fact."""
        for command in ('grep "git commit" notes.txt', "grep -c 'git commit -a' log.txt", "grep -rn 'git push --force' .",
                        "egrep -e 'git commit' log.txt", 'cat notes.txt | grep "git commit"',
                        "python3 anchor.py cli tool run orchestra answer '{\"name\": \"api\", \"text\": \"run git commit -a\"}'",
                        "python3 anchor.py cli tool run ledger db_query '{\"sql\": \"SELECT text FROM pl_notes WHERE text LIKE '\"'\"'%git commit%'\"'\"'\"}'"):
            with self.subTest(command=command):
                self.assertIsNone(commit_fact(command))

    def test_ac4_a_real_git_commit_in_a_shell_line_is_still_refused(self):
        """p119.doorguard.ac4: AC4: a real git commit in a shell line is still refused, as before: alone, joined to another
        command, run by find -exec, xargs, the code of python -c or sh -c, or named in the words of awk, flock, setsid,
        script, su, tmux or ssh; a quoted word beside it does not hide it."""
        for command in ("git commit -a -m x", 'grep "git commit" n.txt && git commit -a -m x',
                        "find . -exec git commit -a {} +", "xargs git commit -a",
                        "python3 -c \"import os; os.system('git commit -a')\"", "sh -c 'git commit -a'",
                        'echo "git add x" ; git commit -a -m x',
                        "awk 'BEGIN{system(\"git commit -a -m x\")}'", "flock lock.file git commit -a -m x",
                        "setsid git commit -a -m x", "script -c 'git commit -a -m x' /dev/null",
                        "su -c \"git commit -a -m x\"", "tmux new -d git commit -a -m x",
                        "ssh localhost git commit -a -m x", 'rg --pre "git commit -a -m x" pattern file.txt',
                        "rg --pre=git pattern file.txt"):
            with self.subTest(command=command):
                fact = commit_fact(command)
                self.assertTrue(fact and fact["unsafe"], command)

    def test_a_commit_through_powershell_is_read_too(self):
        event = Event("PreToolUse", "PowerShell", {"command": "git add a.py; git commit -m x"}, "s1", native("C:/r"))
        self.assertTrue(GitCommands().translate(event)["git_commit"]["unsafe"])


class GitRulesTest(unittest.TestCase):
    """The git rules P1-P8 on real repositories: one remote, a free branch (work) and a protected main. They hold only
    where a protected branch is touched, and each one asks."""

    def setUp(self):
        self.repo = git_repo(self, {"a.py": "X = 1\n"})  # on branch work
        self.remote = tree(self, {})
        git(self.remote, "init", "-q", "--bare")
        git(self.repo, "remote", "add", "origin", str(self.remote))
        git(self.repo, "push", "-q", "origin", "work")
        self.view = GitView(tree(self, {}) / ".claude", ("main", "release/*"))

    JUDGE = None

    def judged(self, command, view=None, kind="PreToolUse"):
        """The findings the real when rows give for a command: GitCommands, then GitRuleFacts, then the matcher."""
        if GitRulesTest.JUDGE is None:
            GitRulesTest.JUDGE = Decide.load(CODE_DIR, vocabulary=declared_vocabulary())
        event = Event(kind, "Bash", {"command": command}, "s1", str(self.repo))
        facts = {**GitCommands().translate(event), "git_view": view or self.view}
        return self.JUDGE.matched(GitRuleFacts().translate(event, facts).get("rule_actions", []))

    def found(self, command, view=None):
        return sorted({f.kind for f in self.judged(command, view)})

    def on_main(self):
        git(self.repo, "checkout", "-q", "-b", "main")

    def test_a_free_branch_is_free(self):
        for command in ("git add -A", "git commit -nm x", "git reset --hard HEAD~1", "git push --force origin work",
                        "git push -f", "git -c core.hooksPath=/x push origin work", "git add CLAUDE.md", "git merge x"):
            with self.subTest(command=command):
                self.assertEqual(self.found(command), [])

    def test_p1_adding_everything_is_asked(self):
        self.on_main()
        for command in ("git add -A", "git add .", "git add --all", "git add :/", "git -C . add -A"):
            with self.subTest(command=command):
                self.assertEqual(self.found(command), ["git.add_all"])
        self.assertEqual(self.found("git add a.py b.py"), [])

    def test_p2_skipping_the_hooks_is_asked(self):
        self.assertIn("git.no_verify", self.found("git push --no-verify origin main"))
        self.on_main()
        self.assertIn("git.no_verify", self.found("git merge --no-verify x"))
        self.assertNotIn("git.no_verify", self.found("git push -n origin main"))  # push -n is a dry run

    def test_p3_reset_hard_is_asked(self):
        self.on_main()
        self.assertIn("git.reset_hard", self.found("git reset --hard HEAD~1"))

    def test_p4_a_force_push_is_asked(self):
        for command in ("git push --force origin main", "git push -fu origin work:main", "git push origin +main",
                        "git push --force-with-lease=main origin main", "git push --mirror origin"):
            with self.subTest(command=command):
                self.assertIn("git.force_push", self.found(command))

    def test_p5_a_write_on_a_protected_branch_is_asked(self):
        for command in ("git push origin main", "git push origin work:main", "git push origin HEAD:refs/heads/main",
                        "git push origin release/2.1", "git push --all origin", "git push --delete origin main",
                        "git branch -D main"):
            with self.subTest(command=command):
                self.assertIn("git.protected_write", self.found(command))
        self.on_main()
        for command in ("git push", "git merge work", "git rebase work", "git pull", "git reset HEAD~1"):
            with self.subTest(on="main", command=command):
                self.assertIn("git.protected_write", self.found(command))

    def test_a_fast_forward_of_main_passes_the_commit_gate_and_is_asked(self):
        """s3.gate.fast-forward: on a protected main the fast-forward is no commit for the commit gate, and the
        protected-branch rule still asks the user (it never refuses)."""
        self.on_main()
        self.assertIsNone(GitCommands().translate(bash("git merge --ff-only origin/main", self.repo)).get("git_commit"))
        self.assertEqual(self.found("git merge --ff-only origin/main"), ["git.protected_write"])
        self.assertEqual(self.found("git pull --ff-only origin main"), ["git.protected_write"])

    def test_p6_the_home_asks_before_it_pushes_to_a_protected_branch(self):
        home = GitView(self.repo / ".claude", ("main",))
        self.assertIn("push.never_repo", self.found("git push origin work:main", home))
        self.assertEqual(self.found("git push origin work", home), [])

    def test_p7_agent_files_to_a_protected_branch_are_asked(self):
        (self.repo / ".claude").mkdir()
        (self.repo / ".claude" / "notes.md").write_text("x", encoding="utf-8")
        git(self.repo, "add", ".claude/notes.md")
        git(self.repo, "commit", "-q", "-m", "agent file")
        self.assertIn("push.agent_files", self.found("git push origin work:main"))
        self.assertEqual(self.found("git push origin work"), [])
        sent = [f for f in self.judged("git push origin work:main") if f.kind == "push.agent_files"]
        self.assertEqual(sent[0].detail, "the push would send .claude/notes.md")  # the message keeps its words
        self.on_main()
        self.assertEqual(self.found("git add CLAUDE.md"), ["push.agent_files"])

    def test_p8_a_global_option_the_gate_does_not_follow_is_asked(self):
        self.on_main()
        for command in ("git -c core.hooksPath=/dev/null push", "git --work-tree=/x add a.py"):
            with self.subTest(command=command):
                self.assertIn("git.unread", self.found(command))
        self.assertEqual(self.found("git -C . status"), [])

    def test_the_rules_ask_and_never_refuse(self):
        codes = Decide.load(CODE_DIR, vocabulary=declared_vocabulary()).codes
        for kind in ("git.add_all", "git.no_verify", "git.reset_hard", "git.force_push", "git.protected_write",
                     "push.never_repo", "push.agent_files", "git.unread"):
            with self.subTest(kind=kind):
                self.assertEqual(codes[kind]["verdict"], "ask")
                self.assertTrue(codes[kind]["when"]["protected"])  # every git rule holds only on a protected branch
                self.assertEqual(codes[kind]["when"]["kind"], "git")  # a git rule never matches another kind
                self.assertIn("git_write.run(repo=..., args=...)", codes[kind]["why"])
        base = PipelineBook(CODE_DIR / "harness" / "assemble" / "pipelines").resolve("base")
        self.assertIn("git_rules", base.translators)
        self.assertNotIn("git_rules", base.detectors)

    def test_only_a_call_before_it_runs_is_judged(self):
        self.assertEqual(self.judged("git push --force origin main", kind="PostToolUse"), [])

    def test_a_when_row_added_to_the_rules_tightens_a_git_rule_without_python(self):
        home = copy_tree(self)
        rules = home / "harness" / "gear" / "rules" / "git.json"
        data = json.loads(rules.read_text(encoding="utf-8"))
        data["rules"].append({"code": "git.force_anywhere", "verdict": "refuse", "why": "No force push, on any branch.",
                              "when": {"sub": "push", "force": True},
                              "test": "harness/tests/gear/test_git.py#test_a_when_row_added_to_the_rules_tightens_a_git_rule_without_python"})
        rules.write_text(json.dumps(data), encoding="utf-8")
        payload = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": "git push -f origin work"},
                   "session_id": "s", "cwd": str(self.repo)}
        code, out, err = run(entry_of(home, "hook"), json.dumps(payload))
        self.assertEqual(code, 0, err)
        answer = json.loads(out)["hookSpecificOutput"]
        self.assertEqual(answer["permissionDecision"], "deny")  # work is no protected branch: before, it was free
        self.assertIn("No force push, on any branch. (git push -f origin work)", answer["permissionDecisionReason"])


if __name__ == "__main__":
    unittest.main()
