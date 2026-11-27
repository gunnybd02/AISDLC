"""GitCommands: whether a shell line commits, in which repository, and whether the gate can see the whole commit. The
line is read by the shell reader (utils/shell/), as its shell reads it, wrappers taken off; what it cannot see whole is
unsafe.

A commit is safe only as one plain command alone on its line:
    git [-C <dir>]... commit [-m <msg> | -F <file> | -q | -s | -v | --allow-empty | --message=.. | --file=..]...
Everything else that can make a commit is unsafe ({"unsafe": why}):
- a line holding git (quotes and backslashes taken out, so g""it counts) that the reader cannot see whole: $( ),
  backticks, a group or a subshell, a quote left open...;
- a first word that is git spelled another way (g\\it in PowerShell) or a git-<subcommand> program (git-commit);
- git named in the words of another program (awk, setsid, script, su, ssh...): refused, except the pattern words of
  grep, egrep, fgrep and rg, and the JSON argument of a harness CLI call (python3 anchor.py cli tool), which cannot run;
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
GREP_PROGRAMS = {"grep", "egrep", "fgrep", "rg"}  # their pattern words cannot run: only a pattern is exempt
TEXT_WRITERS = {"cat", "tee"}  # a heredoc fed to these alone, on a line, is only text: git in it runs nothing
PYTHONS = {"python", "python3"}  # the harness CLI runs as python3 anchor.py cli tool ...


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


def grep_patterns(args: list[str]) -> set[int]:
    """The positions of the pattern words of a grep call: the -e or --regexp values, else the first word that is no
    option (the pattern). Every other word is a file or an option, so it is judged as before.

    Args:
        args: the words after grep, quotes taken off.

    Returns:
        The positions of the pattern words.
    """
    out, next_is_pattern, has_pattern = set(), False, False
    for i, a in enumerate(args):
        if next_is_pattern:
            out.add(i)
            next_is_pattern = has_pattern = False
            continue
        if a in ("-e", "--regexp"):
            next_is_pattern = True
        elif not a.startswith("-") and not has_pattern:
            out.add(i)
            has_pattern = True
    return out


def harness_cli(args: list[str]) -> bool:
    """Whether the words are a call of the harness's CLI: anchor.py, then cli tool.

    Args:
        args: the words after python3, quotes taken off.

    Returns:
        True when anchor.py is followed by cli and tool.
    """
    lower = [a.lower() for a in args]
    return any(a.endswith("anchor.py") and lower[i + 1:i + 3] == ["cli", "tool"] for i, a in enumerate(lower))


def runs_git(program: str, args: list[str]) -> bool:
    """Whether a program that is not git may run git: git anywhere in its words is refused, except the words that
    cannot run: the pattern words of grep, egrep, fgrep and rg, and the JSON argument of a harness CLI call (python3
    anchor.py cli tool ...). An rg call with --pre runs the program it names, so nothing in it is exempt.

    Args:
        program: the program's name (the first word, without its folder).
        args: the words after it, quotes taken off.

    Returns:
        True when a word that may run is git (or holds git).
    """
    if program == "rg" and any(a == "--pre" or a.startswith("--pre=") for a in args):
        exempt = set()  # rg --pre runs the program it names on each file: no word of that call is exempt
    elif program in GREP_PROGRAMS:
        exempt = grep_patterns(args)
    elif program in PYTHONS and harness_cli(args):
        exempt = {i for i, a in enumerate(args) if a.startswith("{")}  # the JSON argument of the call
    else:
        exempt = set()
    return any(GIT.search(a) for i, a in enumerate(args) if i not in exempt)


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
            fed = [command.heredoc or ""] + [w.text for op, w in command.redirects if op == "<<<"]  # heredoc, here-strings
            if any(GIT.search(t) for t in fed) and not (name in TEXT_WRITERS and len(line.commands) == 1):
                return {**unsafe, "unsafe": "git run by another program (its heredoc or here-string names git): run git itself"}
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
