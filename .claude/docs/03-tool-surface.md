# 03 - The tool surface: code mode

The model reaches the outside through one tool, `code`: it writes a short Python script that calls many actions in one
call and gets back only what it prints. The actions are not replaced. They keep their own logic and their own refusals;
code mode is a way to compose them. The old tools `find`, `guide` and `run` (one action per call) are not listed any
more; the server still answers them for one release, so a client that fetched an older list is not broken. In the
skills, a call is written as it stands in a script: `plan_write.step_done(message=...)` (the skill `work` says how).

## 1. The idea, as in SQL

A database does not need a function for each question: you write SQL, the engine runs it, and a permission system decides
who may read or write which table. Code mode does the same.

| Database | Code mode |
|---|---|
| a SQL statement | a short Python script |
| the engine | the sandbox (`mcp/tools/code_run.py`, `code_worker.py`) |
| tables | the functions of `hx`, one per action (`mcp/tools/code_hx.py`) |
| GRANT | the rules, decided by gear and only by gear |

## 2. Four things to know

1. **One door.** `code(code, groups)` runs a script; `code(search=words)` finds functions and skills, `code(skill=name)`
   reads a skill, `code(block=name)` lists a block's functions. The model does not carry a list.
2. **Groups by effect.** Each block has `<block>_read` and `<block>_write`, built from the action table, never by hand.
   A script declares the groups it uses; a write function called through a read group is refused.
3. **One judge.** Each call a script makes is judged by the same rules as a `run` call, a read too, with the same event
   the hook sees (`block`, `action`, `args`, `effect`). No rule was written for code mode: the rules that read a `run`
   call read these.
4. **One envelope.** Every outcome comes back as `status`, `output`, `calls`, and for anything but a plain success `why`
   and `fix`, from one table of messages (`mcp/tools/envelope.py`). A secret the caller names is hidden; a long output is
   cut with a hint on how to narrow it.

## 3. The run of one script

```text
code(code, groups)
  1. scan      read the script with ast (nothing runs): no group declared, an unknown group, a group used and not
               declared, an unknown function, a write through a read group -> refused, with why and fix
  2. sandbox   a child process: only hx and a few pure modules import, no open, no exec or eval, no double-underscore
               names, a time limit (20 s), an output limit; no environment but PATH
  3. each call the child writes one line to the server; the server judges it, runs the action through the run tool's own
               road (arguments check, ports, judge, action) and writes the answer back; the child waits
  4. envelope  status, output, calls, why, fix
```

The ports (the ledger, the judge, the session) never enter the child. The script can reach nothing but the lines it
sends.

## 4. Refusals

- A refusal stops the script. The server makes no call after one, even when the script catches the error.
- A question the rules would put to the user (`ask`) is a refusal inside a script: nobody can answer there. The model
  tells the user what is needed. An action that answers with a form for the user (a plan, a merge request, a command the
  rules ask about) prints it as its answer, and the model asks the form outside the script.
- An action's own error is an exception the script may catch, with the action's message alone.
- A lane's script runs for the lane: the hook stamps a `caller` on `code` as it does on `run`, and takes off any `caller`
  the model wrote.

## 5. Every action is a function

No action is kept out of a script. The rules of the child and of a request read the event the server builds for each
call of a script, the same event as for a `run` call. The one thing the hook read from a `run` call itself was the first
`orchestra.take` of a subagent, which binds it to its lane; the hook now reads that from a script too, with the same
reader of scripts the scan uses (`utils/scripts.py`): a take with a literal lane name binds, a computed one does not.

Approval is never an action. Only the user's answer to a form approves, whether the plan is presented by a script or by
the shell door.

## 6. What this is not

- The sandbox keeps a script on the road of the library. It is a process with limits, not a wall against code written to
  break out. A stronger wall (a container) is a later step.
- The scan is not the guard. A script can hide a call from reading (a function kept in a variable), so every call is
  judged again as it is made. The scan only gives a better answer sooner.

## 7. Not built yet

- Raw primitives for systems that have no action (an API call, a shell line, SQL), judged by their nature: GET reads,
  POST writes, a push writes.
- A pass: the user's word on a script's writes before it runs (one question, a pass that covers exactly what the user
  saw, for a limited time). Today a write that asks is refused, as `run` refuses it.
- The status `blocked` (a question put to the user). The envelope has it; no path gives it yet.

## 8. Where it lives

| Part | File |
|---|---|
| the tool | `harness/mcp/tools/code.py` |
| the scan | `harness/mcp/tools/code_scan.py` |
| the library and its search | `harness/mcp/tools/code_hx.py` |
| the reader of scripts (the scan and the hook) | `harness/utils/scripts.py` |
| the sandbox | `harness/mcp/tools/code_run.py` (server side), `code_worker.py` (child) |
| the envelope and its messages | `harness/mcp/tools/envelope.py` |
| the lane's caller | `harness/utils/orchestra/lanes.py` (`CODE`, `stamp`) |
| the skill the model reads | `harness/mcp/skill_docs/code/SKILL.md` |

`code_worker.py` is the one file of `mcp` that runs a text as code; the imports net lets it, by name (`DYNAMIC_OK`).
