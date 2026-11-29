"""Tests of the mcp block. call() runs an action as the model does: through the real run tool, with the real ports of a
claude folder (a copy of the tree, so a write action meets the real judge).

The session has read the skills of the table (utils/plan/skills.py) before each call, as a session that followed the
harness does, unless read=False (the tests of the table itself)."""
from harness.assemble.engine.build import items_of
from harness.assemble.engine.wire_mcp import action_table, ports_of
from harness.mcp.tools.run import Run
from harness.tests import CODE_DIR
from harness.utils.ledger import activity
from harness.utils.plan import skills


def caller(claude_dir, read=True):
    """call(block, action, **args) -> Result, run against the ports of claude_dir."""
    items = items_of(CODE_DIR)
    ports = ports_of(items, claude_dir)
    run = Run(action_table(items), ports)

    def read_skills():
        sid, port = ports["session"](), ports["plans"]
        if sid and not set(skills.needed(True, True)) <= skills.loaded(port, sid):
            for name in skills.needed(True, True):
                port.write(lambda con, rec, name=name: activity.skill_load(con, sid, name, "guide"))

    def call(block, action, **args):
        if read:
            read_skills()
        return run.call({"block": block, "action": action, "args": args})
    return call
