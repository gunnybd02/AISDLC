---
name: code
description: Code mode - write a short Python script that calls the harness's functions in one call (loops, filters, joins) and get one envelope back; the groups of hx, search, what a script may not do, and the actions that stay with run.
---
# Code
`run` does one action per call. `code` takes a short Python script: it calls many functions, loops, filters and joins,
and only what it prints comes back, as one envelope. Use it when a job needs more than one call, or when you would copy
data from one answer into the next call.

The functions are the harness's own actions, nothing new: the same arguments, the same rules, the same refusals.

## The call
`code` takes `code` (the script) and `groups` (every group the script imports), or `search` (words).
```
code(code="from hx import health_read\nprint(health_read.items())", groups=["health_read"])
code(search="plan status")
```
- A group is `<block>_read` or `<block>_write`: a function of a `_write` group changes something. Declare only what the
  script uses; a script that calls a write function through a read group is refused.
- A function takes keyword arguments only, as its signature shows, and answers text. Use `json` or `re` to read it.
- `search` lists the functions that fit your words, each with its group, signature, `[read]` or `[write]`, and a call to
  copy. Search first when you do not know a function's group.

## Writing the script
- Import: `from hx import <group>` (or `import hx`, then `hx.<group>.<function>(...)`).
- Also importable: json, re, math, itertools, collections, datetime, functools, string, textwrap, statistics, operator.
- Not there: files (`open`), the shell, the network, `exec` and `eval`, and any name that starts with two underscores.
  Everything outside goes through a function of hx.
- Print only what you need. Filter, count or slice before you print: an answer past its limit is cut.
- One script runs at most 20 seconds.

```python
from hx import health_read
text = health_read.items()
rows = [line for line in text.splitlines() if "tool" in line]
print(len(rows), "tool items")
```

## The answer
Every outcome has the same lines, in this order; a line with nothing in it is left out.

| Line | Holds |
|---|---|
| `status` | ok, cut (output past the limit), refused, error |
| `output` | what the script printed |
| `calls` | how many calls each group got |
| `why`, `fix` | for anything but ok: what stopped it and what to do next |

The same cause always reads the same way. Read `fix`, then correct the script and send it again.

## When it is refused
- The scan reads the script before it runs: no group declared, a group that does not exist, a group used and not
  declared, a function that does not exist, or a write through a read group. Nothing ran.
- The rules judge each call as it is made, a read too, as they judge a `run` call. A refusal stops the script, and no
  call is made after it, even if the script catches the error. A question the rules would put to the user is a refusal
  here: nobody can answer inside a script. Make that call on its own with `run`.
- An action's own error is an exception your script may catch; its message is the action's.

## What stays with run
These actions are not in any group, because the harness reads their answer on the `run` call itself. Search names them
as `[run only]`.

| Actions | Why |
|---|---|
| every action of `orchestra`, `sessions` and `secret` | a watcher binds, opens or follows sessions from the answer, or keeps keys out of it |
| `plan.plan_present`, `plan.plan_revise`, `plan.plan_close`, `plan.takeover`, `git.mr_open` | the answer ends with a form you must ask the user |
| `plan.merge` | a watcher uses the pass of a merge on the `run` call |

Approving a plan is never an action: only the user's answer to the form approves, in a script or out of it.

## Limits
A script is run apart from the server, in a process with a time limit, an output limit and a short list of imports. That
keeps a script on the road of the library. It is not a wall against code written to break out.
