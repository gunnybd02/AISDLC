"""Toolstats (plan 227, utils/report/toolstats.py): the tool calls per session, tool and day, with refused and asked
counts, from the ledger and the memory, each row once."""
import shutil
import sqlite3
import unittest

from harness.assemble.engine.ports import LedgerPort
from harness.tests import tree
from harness.utils.ledger import store
from harness.utils.ledger.join import memory_of
from harness.utils.report import toolstats
from harness.utils.sessions import names

DAY1, DAY2 = 1764633600000, 1764720000000  # 2025-12-02 and 2025-12-03, UTC midnight
STOPPED, HELD, PASSED = '{"decision": "deny", "rules": ["plan.none"]}', '{"decision": "ask"}', '{"decision": "allow"}'


class ToolStatsTest(unittest.TestCase):
    def setUp(self):
        self.port = LedgerPort(tree(self, {}))

    def calls(self, *rows):
        """Tool calls (uid, sid, tool, at) and their gate spans (uid, sid, attrs) kept in the ledger."""
        def change(con, rec):
            for uid, sid, tool, at, attrs in rows:
                con.execute("INSERT INTO act_tool_calls (sid, agent, tool, service, at, plan_id, uid) VALUES "
                            "(?, '', ?, '', ?, NULL, ?)", (sid, tool, at, uid))
                if attrs:
                    con.execute("INSERT INTO pl_spans (uid, sid, turn, parent, kind, status, name, ms, done, attrs, at) "
                                "VALUES (?, ?, 1, '', 'gate', 'ok', ?, 1, 1, ?, ?)", (uid, sid, tool, attrs, at))
        self.port.write(change)

    def test_s1_report_tool_stats_per_session_tool_and_day_once_each(self):
        """s1.report.tool-stats: calls per session, tool and day, refused and asked counted from the gate spans, the
        session's title from its note; a row in both the ledger and the memory counts once."""
        self.calls(("u1", "s1", "Bash", DAY1, STOPPED), ("u2", "s1", "Bash", DAY1, HELD), ("u3", "s1", "Bash", DAY2, PASSED),
                   ("u4", "s1", "Edit", DAY2, ""), ("u5", "s2", "Read", DAY2, PASSED))
        self.port.write(lambda con, rec: store.note(con, names.TITLE, "session", "session_01X", "Report", "s1", 1))
        shutil.copy(self.port.path, memory_of(self.port.path))  # a copy of this ledger, joined: its rows again
        mem = sqlite3.connect(memory_of(self.port.path))
        mem.execute("INSERT INTO act_tool_calls (sid, agent, tool, service, at, plan_id, uid) VALUES "
                    "('s3', '', 'Grep', '', ?, NULL, 'm1')", (DAY1,))
        mem.commit()
        mem.close()
        found = toolstats.analyze(self.port)
        self.assertEqual((found["calls"], found["all_sessions"], found["refused"], found["asked"]), (6, 3, 1, 1))
        first = found["sessions"][0]
        self.assertEqual((first["sid"], first["title"], first["calls"], first["refused"], first["asked"]),
                         ("s1", "Report", 4, 1, 1))
        self.assertEqual((first["first"], first["last"], first["tools"]), ("2025-12-02", "2025-12-03", ["Bash", "Edit"]))
        self.assertEqual(found["tools"], {"Bash": 3, "Edit": 1, "Read": 1, "Grep": 1})
        self.assertEqual(found["days"], {"2025-12-02": 3, "2025-12-03": 3})
        lines = "\n".join(toolstats.text(found))
        self.assertIn("| Report | 4 | 1 | 1 | 2025-12-02 to 2025-12-03 | Bash, Edit |", lines)
        self.assertIn("Tool calls: 6 in 3 sessions; refused 1, asked 1.", lines)
        self.assertEqual(toolstats.analyze(self.port, top=1)["sessions"][0]["sid"], "s1")
        self.assertEqual(len(toolstats.analyze(self.port, top=1)["sessions"]), 1)

    def test_s1_report_tool_stats_with_no_memory_and_no_rows(self):
        """s1.report.tool-stats: an empty ledger with no memory gives zeros, not an error."""
        found = toolstats.analyze(self.port)
        self.assertEqual((found["calls"], found["all_sessions"], found["sessions"], found["days"]), (0, 0, [], {}))


if __name__ == "__main__":
    unittest.main()
