"""Test helpers of a child's watch of its own draft pull request (p106.childwake): the hook call of the watch, and a
brief bound as the first prompt with that watch recorded after it, as the child's harness does."""
from harness.assemble.engine.runner import Act
from harness.utils.contracts import Event, Verdict
from harness.utils.orchestra import child


def watch_event(sid, repo, response="Subscribed to activity on o/r#5."):
    """The hook call of the child's watch of its draft #5 of o/r."""
    return Event("PostToolUse", "mcp__claude-code-remote__subscribe_pr_activity",
                 {"owner": "o", "repo": "r", "pullNumber": 5}, sid, str(repo), response)


def bound(port, event, *_):
    """The brief as the first prompt, then (when it names a draft) the child's watch of it, as its harness records it."""
    Act(port).run(event, {}, Verdict("allow"))
    if ((child.role_of(port.ticket(event.session)) or {}).get("record") or {}).get("pr"):
        Act(port).run(watch_event(event.session, event.cwd), {}, Verdict("allow"))
