"""GitCommands: whether a shell line commits, in which repository, and whether the gate can see the whole commit. The
line is read by the shell reader (utils/shell/), as its shell reads it, wrappers taken off; what it cannot see whole is
unsafe.

A commit is safe only as one plain command alone on its line:
    git [-C <dir>]... commit [-m <msg> | -F <file> | -q | -s | -v | --allow-empty | --message=.. | --file=..]...
Everything else that can make a commit is unsafe ({"unsafe": why}):
- a line holding git (quotes and backslashes taken out, so g""it counts) that the reader cannot see whole: $( ),
  backticks, a group or a subshell, a quote left open...;
- a first word that is git spelled another way (g\\it in PowerShell) or a git-<subcommand> program (git-commit);
- git run by another program: named after find -exec, among the words of xargs, or in the code of a shell or an
  interpreter (python -c); a quoted word that is only an argument (a grep pattern, a JSON argument) is no command;
- a commit run by a wrapper (env, sudo, xargs, bash -c, eval...), with environment variables, or with a word the
  shell makes when it runs ($ { } * ? [ ~);
- git with a subcommand that is not a known builtin (an alias may be a commit) or one that commits by another way
  (cherry-pick, merge, revert, am, rebase, pull, commit-tree, update-ref), except a fast-forward: merge or pull with
  --ff-only and no option outside FF_SAFE moves a branch to a commit that exists and makes none (git 2.34 and later:
  --ff-only wins over pull.rebase);
- a commit joined to another command, with a global option other than -C, or an option of commit outside the list
  above (an abbreviated --amen is outside it too).
A line where git only reads or stages (status, diff, add, push...) is no commit.
git_actions (git_cli.py): every git command of the line, for the git rules (gear/detect/git.py)."""
from __future__ import annotations

import os
import re
from typing import Optional

from harness.gear.translate.git_cli import git_actions, holds_git
from harness.utils.contracts import Event, Translator
from harness.utils.shapes import Facts, GitCommit
from harness.utils.shell.words import program, read as read_shell

GIT = re.compile(r"(?<![\w.-])git(?:\.exe)?(?![\w.-])", re.I)
NO_COMMIT = {"add", "status", "diff", "log", "show", "branch", "checkout", "switch", "restore", "reset", "fetch",
             "push", "remote", "ls-remote", "stash", "tag", "rev-parse", "ls-files", "ls-tree", "blame", "grep", "init", "clone",
             "mv", "rm", "describe", "shortlog", "reflog", "cat-file", "hash-object", "help", "version", "clean",
             "rev-list", "for-each-ref", "symbolic-ref", "name-rev", "diff-tree", "diff-index", "diff-files",
             "count-objects", "check-ignore", "var", "whatchanged", "format-patch", "apply", "fsck", "gc"}
SAFE_SHORT = set("qsv")
VALUE_SHORT = set("mF")
SAFE_LONG = {"--quiet", "--signoff", "--verbose", "--allow-empty"}
FF_SAFE = {"--ff-only", "-q", "--quiet", "-v", "--verbose", "--no-rebase"}  # the options of a fast-forward merge or pull
VALUE_LONG = {"--message", "--file"}
SHELL_TOOLS = {"Bash": "bash", "PowerShell": "powershell", "HarnessGit": "bash"}  # HarnessGit: the git block's own
EXEC_FLAGS = {"-exec", "-execdir", "-ok", "-okdir"}  # find: the words after one of these run as a command
CODE_FLAGS = {"-c", "-e", "-command", "/c", "/k"}  # the flag before the code a shell or an interpreter runs
CODE_RUNNERS = {"python", "python3", "node", "perl", "ruby", "bash", "sh", "zsh", "dash", "cmd", "powershell", "pwsh"}
KEYWORDS = {"if", "then", "else", "elif", "do", "while", "until", "!", "{", "("}  # a shell word: the next word is a command


def commit_flags(args: list[str]) -> str:
    """Why the options of a commit are unsafe, or "".

    Args:
        args: the words after git commit.

    Returns:
        "" when every option is on the safe list (-m, -F, -q, -s, -v, --message, --file, --quiet, --signoff,
        --verbose, --allow-empty); else why not: an option outside it or a path named.
    """
    j = 0
    while j < len(args):
        arg = args[j]
        if arg.startswith("--"):
            name = arg.split("=", 1)[0]
            if name in VALUE_LONG:
                j += 1 if "=" in arg else 2
                continue
            if name not in SAFE_LONG or "=" in arg:
                return f"{name} is not an option the gate allows on a commit"
        elif arg.startswith("-") and len(arg) > 1:
            letters = arg[1:]
            for k, letter in enumerate(letters):
                if letter in VALUE_SHORT:
                    j += 1 if k == len(letters) - 1 else 0
                    break
                if letter not in SAFE_SHORT:
                    return f"-{letter} is not an option the gate allows on a commit"
        else:
            return f"the commit names paths ({arg})"
        j += 1
    return ""


def fast_forward(args: list[str]) -> bool:
    """Whether a merge or a pull only fast-forwards: --ff-only is given and every other option is in FF_SAFE (no
    --rebase, --no-ff, --squash, --strategy...); the other words are the remote and the refs.

    Args:
        args: the words after git merge or git pull.

    Returns:
        True when the command can make no commit.
    """
    options = [a for a in args if a.startswith("-")]
    return "--ff-only" in options and all(a in FF_SAFE for a in options)


def runs_git(program: str, args: list[str]) -> bool:
    """Whether a program that is not git runs git: find -exec runs the words after its -exec, xargs runs its words, a
    shell keyword (then, do...) runs the word after it, a shell or an interpreter runs the code after its -c (or /c,
    -Command). A word that is only an argument (a grep pattern, the JSON of a harness CLI call) is no command, so it
    is not judged.

    Args:
        program: the program's name (the first word, without its folder).
        args: the words after it, quotes taken off.

    Returns:
        True when git is among the words the program runs.
    """
    lower = [a.lower() for a in args]
    if program in KEYWORDS:  # if, then, do...: the word after it is the command, so git there is run
        return bool(lower) and lower[0] in ("git", "git.exe")
    if program == "xargs":
        return any(GIT.search(a) for a in args)
    if program == "find":
        cut = next((i for i, a in enumerate(lower) if a in EXEC_FLAGS), None)
        return cut is not None and any(GIT.search(a) for a in args[cut + 1:])
    if program in CODE_RUNNERS:
        return any(GIT.search(args[i + 1]) for i, flag in enumerate(lower[:-1]) if flag in CODE_FLAGS)
    return False


def git_command(words: list[str], cwd: str) -> Optional[tuple[str, str]]:
    """For a command whose program is git: None when it makes no commit, else (repository, why it is unsafe or "").

    Args:
        words: the command's words, git first.
        cwd: the folder it runs in.

    Returns:
        None for a subcommand that makes no commit; else (the repository, -C followed and normalized with forward
        slashes; why the commit is unsafe, or "").
    """
    repo, unsafe, i = cwd, "", 1
    while i < len(words) and words[i].startswith("-"):
        if words[i] == "-C" and i + 1 < len(words):
            repo = os.path.join(repo, words[i + 1])
            i += 2
            continue
        unsafe = unsafe or f"git {words[i].split('=', 1)[0]} is not an option the gate allows"
        i += 2 if words[i] in ("-c", "--git-dir", "--work-tree", "--namespace", "--config-env", "--exec-path") else 1
    sub = words[i] if i < len(words) else ""
    if sub in NO_COMMIT or (sub in ("merge", "pull") and not unsafe and fast_forward(words[i + 1:])):
        return None
    if sub != "commit":
        unsafe = f"git {sub or '(nothing)'} may commit (an alias, or another way to commit): the gate allows git commit only"
    else:
        unsafe = unsafe or commit_flags(words[i + 1:])
    return os.path.normpath(repo).replace("\\", "/"), unsafe


def read(text: str, cwd: str, dialect: str = "bash") -> Optional[GitCommit]:
    """{"repo", "unsafe"} when the line may commit, else None.

    Args:
        text: the shell line.
        cwd: the folder it runs in (forward slashes).
        dialect: the shell that reads it: "bash" or "powershell".

    Returns:
        None when the line makes no commit; else a GitCommit: the repository and why the commit is unsafe ("" for
        one plain safe commit alone on its line).
    """
    if not holds_git(text):
        return None
    unsafe = {"repo": cwd, "unsafe": ""}
    line = read_shell(text, dialect)
    if line.unread:
        return {**unsafe, "unsafe": f"a line with git that the reader cannot see whole ({line.unread[0]})"}
    found = None
    for command in line.commands:
        if not command.words:
            continue
        first = command.words[0]
        name, bare = program(first.text), program(first.text.replace("\\", ""))
        if first.dynamic or (bare == "git" and name != "git") or bare.startswith("git-"):
            return {**unsafe, "unsafe": f"{first.text} is not git: run git itself"}
        if name != "git":
            if runs_git(name, [w.text for w in command.args]):
                return {**unsafe, "unsafe": "git run by another program"}
            continue
        commit = git_command([w.text for w in command.words], cwd)
        if commit:
            repo, why = commit
            if command.via:
                why = why or f"git run by another program ({', '.join(command.via)}): run git itself"
            why = why or ("environment variables before git" if command.env else "")
            if any(w.dynamic for w in command.words):
                why = why or "a commit with a word the shell makes when it runs ($ { } * ? [ ~)"
            found = {"repo": repo, "unsafe": why}
    if found and len(line.commands) > 1:
        found["unsafe"] = found["unsafe"] or "the commit is joined to another command: run it alone"
    return found


class GitCommands(Translator):
    """Whether a shell line commits, and its git commands, for the commit gate and the git rules."""

    def translate(self, event: Event) -> Facts:
        """Give git_commit (a GitCommit) when the line may commit and git_actions (a list of GitAction) when it runs
        git, for a Bash, PowerShell or HarnessGit call; else {}."""
        if event.tool not in SHELL_TOOLS or not isinstance(event.input.get("command"), str):
            return {}
        cwd = (event.cwd or os.getcwd()).replace("\\", "/")
        found = read(event.input["command"], cwd, SHELL_TOOLS[event.tool])
        actions = git_actions(event.input["command"], cwd, SHELL_TOOLS[event.tool])
        return {**({"git_commit": found} if found else {}), **({"git_actions": actions} if actions else {})}
